"""指定した Word と画像フォルダーを照合する。通常の画像は退避だけを許可する。"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import secrets
import stat
import sys
from threading import Event
from zipfile import ZipFile

from PIL import Image

from operations import History, STATE
from word_document import _document, _local, _read, _xml
from word_images import _part_key, _target, encoded, pixels, png
from word_review import local_page

BACKUP = "未使用画像バックアップ"
SUFFIXES = (".png", ".jpg", ".jpeg")
STALE = "文書または画像が変わりました。再照合して選び直してください。"


def features(data):
    image = pixels(data)
    # Word の表示枠に合わせた透明余白と EXIF の向きを正規化する。
    box = image.getbbox()
    if not box:
        raise ValueError("透明な画像は判定できません。")
    if box != (0, 0, *image.size):
        image = image.crop(box)
    digest = sha256(str(image.size).encode() + image.tobytes()).digest()
    preview = image.copy()
    preview.thumbnail((128, 88))
    small = image.resize((16, 16), Image.Resampling.LANCZOS)
    return digest, small.tobytes(), encoded(png(preview))


def similar(a, b):
    # 縮小・再圧縮で画素が変わった可能性があるものは整理対象にしない。
    limit = 16 * len(a)
    for x, y in zip(a, b):
        limit -= abs(x - y)
        if limit < 0:
            return False
    return True


def reference_index(documents):
    stamps, index, names, warnings = [], {}, set(), []
    for path in documents:
        raw = _read(path)
        root = _document(raw)
        stamps.append(sha256(raw).digest())
        for node in root.iter():
            if isinstance(node.tag, str) and node.tag.endswith(("}docPr", "}cNvPr")):
                names.add(node.get("name", "").casefold())
        with ZipFile(BytesIO(raw)) as archive:
            # 本文のほか、ヘッダー・フッターや一覧対象外の画像も保護する。
            media = {n for n in archive.namelist() if n.casefold().startswith("word/media/") and not n.endswith("/")}
            parts = {_part_key(n): n for n in archive.namelist()}
            for name in archive.namelist():
                if not name.lower().endswith(".rels"):
                    continue
                for rel in _xml(archive.read(name)):
                    if not rel.get("Type", "").endswith("/image"):
                        continue
                    target = _target(name, rel)
                    if target is None or target not in parts:
                        warnings.append(f"{path.name} に外部参照または参照先不明の画像があります。")
                    else:
                        media.add(parts[target])
            for name in sorted(media):
                try:
                    digest, small, thumb = features(archive.read(name))
                except (ValueError, OSError):
                    warnings.append(f"{path.name} に照合できない画像があります。")
                    continue
                if digest not in index:
                    index[digest] = (small, set(), thumb)
                index[digest][1].add(f"{path.name} ／ {Path(name).name}")
    if not index:
        warnings.append("照合できる Word 画像がありません。")
    return tuple(stamps), index, names, sorted(set(warnings))


def file_data(path):
    _local(path)
    start = path.lstat()
    if not stat.S_ISREG(start.st_mode) or start.st_nlink != 1:
        raise ValueError("通常ファイル以外または共有リンクは対象外です。")
    data = _read(path)
    end = path.lstat()
    if not os.path.samestat(start, end) or start.st_mtime_ns != end.st_mtime_ns:
        raise ValueError(STALE)
    return data, (start.st_dev, start.st_ino, start.st_mtime_ns, sha256(data).digest())


@dataclass(frozen=True)
class Item:
    path: Path
    stamp: tuple
    backup: bool
    status: str
    reason: str
    thumbnail: str

    def public(self, key):
        return dict(id=key, name=self.path.name, backup=self.backup, status=self.status,
                    reason=self.reason, thumbnail=self.thumbnail, readable=bool(self.stamp))


def inspect(path, backup, index, names):
    try:
        data, stamp = file_data(path)
        digest, small, thumb = features(data)
    except (ValueError, OSError):
        return Item(path, (), backup, "unknown", "リンク・破損・形式・容量などを確認できません。", "")
    if digest in index:
        status = "used"
        reason = "画素が一致　" + "、".join(sorted(index[digest][1]))
    elif path.name.casefold() in names or any(similar(small, other) for other, _, _ in index.values()):
        status, reason = "unknown", "画像名または縮小した画像が似ています。"
    else:
        status, reason = "candidate", "指定した Word の画像に一致しません。"
    return Item(path, stamp, backup, status, reason, thumb)


def move_new(source, dest):
    # Windows の rename は既存の宛先を上書きしない。Unix も同じ条件で移す。
    if os.name == "nt":
        os.rename(source, dest)
    else:
        os.link(source, dest, follow_symlinks=False)
        source.unlink()


class ImageFolder:
    def __init__(self, documents, folder):
        self.documents = tuple(Path(p).absolute() for p in documents)
        if not self.documents or any(p.suffix.lower() != ".docx" or p.name.startswith("~$") for p in self.documents):
            raise ValueError("照合する Word 文書を指定してください。")
        self.folder = Path(folder).absolute()
        self.backup = self.folder / BACKUP
        self.pending = None
        self.entries = {}
        self.check_dirs()

    def check_dirs(self):
        _local(self.folder)
        _local(self.backup)
        if not self.folder.is_dir() or self.folder.parent == self.folder:
            raise ValueError("専用の画像フォルダーを指定してください。")
        if self.backup.exists() and not self.backup.is_dir():
            raise ValueError("画像バックアップの保存先を確認してください。")

    def scan(self):
        self.pending = None
        self.entries.clear()
        self.check_dirs()
        self.stamps, index, names, self.warnings = reference_index(self.documents)
        for folder in (self.folder, self.backup):
            if not folder.exists():
                continue
            for path in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
                if path.suffix.lower() in SUFFIXES and not path.name.startswith("."):
                    item = inspect(path, folder == self.backup, index, names)
                    self.entries[secrets.token_urlsafe(16)] = item
        return {"documents": [str(p) for p in self.documents], "folder": str(self.folder),
                "backup": str(self.backup), "unique": len(index), "warnings": self.warnings,
                "references": [{"sources": sorted(sources), "thumbnail": thumb}
                               for _, sources, thumb in index.values()],
                "items": [v.public(k) for k, v in self.entries.items()]}

    def validate(self, action, selected):
        self.check_dirs()
        stamps, index, names, warnings = reference_index(self.documents)
        if stamps != self.stamps:
            raise ValueError(STALE)
        if action != "restore" and warnings:
            raise ValueError("照合できない画像があるため、退避と完全削除を停止しました。")
        for row in selected:
            if row.backup != (action in ("restore", "delete")) or not row.stamp:
                raise ValueError("対象のフォルダーまたは画像が不正です。")
            actual = inspect(row.path, row.backup, index, names)
            if actual.stamp != row.stamp:
                raise ValueError(STALE)
            if action != "restore" and (actual.status != "candidate" or row.status != "candidate"):
                raise ValueError("使用中または判定できない画像は操作できません。")
            if action != "delete":
                dest = (self.folder if row.backup else self.backup) / row.path.name
                _local(dest)
                if dest.exists():
                    raise ValueError(f"{dest.name} と同名のファイルがあります。上書きしません。")

    def preview(self, action, ids):
        self.pending = None
        if (action not in ("move", "restore", "delete") or not isinstance(ids, list) or not ids
                or any(not isinstance(k, str) or k not in self.entries for k in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("一覧から画像と操作を選び直してください。")
        selected = tuple(self.entries[k] for k in ids)
        self.validate(action, selected)
        token = secrets.token_urlsafe(32)
        self.pending = (token, action, selected)
        return {"token": token, "action": action, "items": [self.entries[k].public(k) for k in ids]}

    def finish(self, token, approve, phrase):
        if not self.pending or self.pending[0] != token:
            raise ValueError("確認画面が無効です。再照合してください。")
        _, action, selected = self.pending
        self.pending = None
        if approve is not True:
            return {"done": False}
        if action == "delete" and phrase != "完全削除":
            raise ValueError("完全削除の確認が必要です。")
        self.validate(action, selected)
        self.entries.clear()
        if action == "move":
            self.backup.mkdir(mode=0o700, exist_ok=True)
        done = []
        for row in selected:
            try:
                self.check_dirs()
                if file_data(row.path)[1] != row.stamp:
                    raise ValueError(STALE)
                if action == "delete":
                    row.path.unlink()
                else:
                    dest = (self.folder if row.backup else self.backup) / row.path.name
                    _local(dest)
                    move_new(row.path, dest)
                done.append(row.path.name)
            except (OSError, ValueError) as exc:
                raise ValueError(f"{len(done)} 件を処理後に停止しました。フォルダーを再照合してください。") from exc
        return {"done": True, "action": action, "names": done}

    def request(self, route, body):
        if isinstance(body, dict):
            if route == "/scan" and not body:
                return self.scan()
            if route == "/plan" and set(body) == {"action", "ids"}:
                return self.preview(body["action"], body["ids"])
            if route == "/cancel" and set(body) == {"token"}:
                return self.finish(body["token"], False, "")
            if route == "/commit" and set(body) == {"token", "approve", "phrase"}:
                return self.finish(body["token"], body["approve"], body["phrase"])
        raise ValueError("画像整理の要求が不正です。")


def folder_server(documents, folder, history=None):
    state = ImageFolder(documents, folder)
    assets = {
        "/": ("folder.html", "text/html"),
        "/review.css": ("review.css", "text/css"),
        "/folder.css": ("folder.css", "text/css"),
        "/folder.js": ("folder.js", "text/javascript"),
    }
    history = history or History()

    def execute(route, data):
        event = {"/scan": "scan", "/plan": "plan", "/cancel": "discard", "/commit": "commit"}.get(route)
        if route == "/commit" and state.pending and isinstance(data, dict):
            event = state.pending[1] if data.get("approve") is True else "discard"
        with history.track(event):
            return state.request(route, data)

    return local_page(state, assets, execute)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", type=Path, nargs="+", help="照合する .docx を1件以上指定")
    parser.add_argument("--image-folder", type=Path, required=True, help="整理する画像フォルダー（直下のみ）")
    args = parser.parse_args()
    try:
        with folder_server(args.documents, args.image_folder, History(STATE)) as url:
            print("Word と画像フォルダーの照合（アドレスは共有しないでください）", url, flush=True)
            Event().wait()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        pass
