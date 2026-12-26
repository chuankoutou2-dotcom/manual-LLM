"""資料管理用コンテナの単発処理。標準入力以外に操作窓口を持たない。"""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import tempfile
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile

ARCHIVE = "資料履歴"
LIMITS = {".docx": 64 << 20, ".pdf": 50 << 20, ".pptx": 50 << 20}
VERSION = r"[0-9]{14}-[a-f0-9]{32}"
CONFLICT = "確認後に資料が変わりました。一覧を更新してやり直してください。"


def suffix(name):
    if (not isinstance(name, str) or not name or name.startswith((".", "~$", " "))
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or PureWindowsPath(name).is_reserved()
            or Path(name).suffix.lower() not in LIMITS):
        raise ValueError("通常の Word、PDF、PowerPoint のファイル名を指定してください。")
    return Path(name).suffix.lower()


def directory(path):
    if path.is_symlink() or path.is_junction() or not path.is_dir():
        raise ValueError("通常の専用フォルダーを確認してください。")
    return path


def describe(path, digest=False):
    limit = LIMITS[suffix(path.name)]
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > limit:
        raise ValueError("リンクや上限を超えたファイルは変更できません。")
    info = {"name": path.name, "size": st.st_size, "modified": st.st_mtime_ns // 1000000}
    if digest:
        with path.open("rb") as stream:
            info["digest"] = sha256(stream.read(limit + 1)).hexdigest()
    return info


def validate(name, raw):
    ext = suffix(name)
    if not 0 < len(raw) <= LIMITS[ext]:
        raise ValueError("空の資料または容量の上限を超えた資料です。")
    if ext == ".pdf":
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-2048:]:
            raise ValueError("PDF の形式を確認してください。")
        return
    main = "word/document.xml" if ext == ".docx" else "ppt/presentation.xml"
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if (main not in archive.namelist() or "[Content_Types].xml" not in archive.namelist()
                    or sum(i.file_size for i in archive.infolist()) > 200 << 20
                    or any(i.flag_bits & 1 or i.filename.lower().endswith("vbaproject.bin")
                           for i in archive.infolist()) or archive.testzip()):
                raise ValueError("Office 文書の種類・容量・破損・マクロの有無を確認してください。")
    except (BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValueError("Office 文書を開けません。") from exc


def catalog(home, admin):
    items, versions = [], []
    for path in sorted(home.iterdir()):
        if path.suffix.lower() in LIMITS and not path.name.startswith((".", "~$")):
            try:
                items.append(describe(path))
            except ValueError:
                continue
    archive = home / ARCHIVE
    if admin and archive.exists():
        for folder in sorted(directory(archive).iterdir(), reverse=True):
            if re.fullmatch(VERSION, folder.name):
                for path in directory(folder).iterdir():
                    versions.append(dict(describe(path), version=folder.name))
    return {"items": items, "versions": versions}


def execute(home, role, op, name="", version="", raw=b"", modified=0, expected=None):
    directory(home)
    if role not in ("admin", "saved", "temporary"):
        raise PermissionError
    if op == "list":
        return catalog(home, role == "admin")
    if role != "admin" and (role != "saved" or op not in ("add", "update")):
        raise PermissionError
    suffix(name)
    target = home / name
    # Windows で同名として扱われる別表記も、暗黙には上書きしない。
    matches = [p.name for p in home.iterdir() if p.name.casefold() == name.casefold()]
    if matches and matches != [name]:
        raise ValueError("大文字・小文字を含めて既存の名前と照合してください。")
    old = describe(target, True) if matches else None
    new = None
    if op in ("add", "update"):
        if (op == "add") == bool(old):
            raise ValueError("追加と更新の指定が一致しません。一覧を更新してください。")
        validate(name, raw)
        new = dict(name=name, size=len(raw), modified=modified, digest=sha256(raw).hexdigest())
    elif op == "restore" and re.fullmatch(VERSION, version):
        source = directory(directory(home / ARCHIVE) / version) / name
        new = describe(source, True)
        raw = source.read_bytes()
        validate(name, raw)
        if sha256(raw).hexdigest() != new["digest"]:
            raise ValueError(CONFLICT)
    elif op != "remove" or not old:
        raise ValueError("対象を選び直してください。")
    plan = dict(op=op, name=name, version=version, old=old, new=new)
    if expected is None:
        return plan
    if plan != expected:
        raise ValueError(CONFLICT)

    # 旧版と同じボリュームで準備し、保存が完了するまで原本に触れない。
    with tempfile.TemporaryDirectory(dir=home, prefix=".prepare-") as tmp:
        staged = Path(tmp) / name
        if new:
            with staged.open("xb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
        if old:
            archive = home / ARCHIVE
            archive.mkdir(mode=0o700, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            backup = directory(archive) / (stamp + "-" + uuid4().hex)
            backup.mkdir(mode=0o700)
            if describe(target, True) != old:
                raise ValueError(CONFLICT)
            if op == "remove":
                target.rename(backup / name)
                return {"done": True}
            copy = Path(tmp) / ".previous"
            with target.open("rb") as src, copy.open("xb") as dest:
                dest.write(src.read(LIMITS[suffix(name)] + 1))
                dest.flush()
                os.fsync(dest.fileno())
            if sha256(copy.read_bytes()).hexdigest() != old["digest"]:
                raise ValueError(CONFLICT)
            copy.rename(backup / name)
            if describe(target, True) != old:
                raise ValueError(CONFLICT)
            staged.replace(target)
        else:
            # 競合時に既存ファイルを置換しない。リンク非対応の環境では安全側で停止。
            os.link(staged, target)
    return {"done": True}


def main():
    message = json.loads(sys.stdin.buffer.readline(32768))
    owner = message.pop("owner")
    proof = message.pop("proof")
    if str(UUID(owner)) != owner or not re.fullmatch(r"\.mount-[a-f0-9]{32}", proof):
        raise ValueError("対象を確認できません。")
    home = directory(Path("/library") / owner)
    if not (home / proof).is_file():
        raise ValueError("Docker とアプリで同じ資料の親フォルダーを指定してください。")
    return execute(home, raw=sys.stdin.buffer.read(max(LIMITS.values()) + 1), **message)


if __name__ == "__main__":
    try:
        result = main()
    except ValueError as error:
        result = {"error": str(error)}
    except (OSError, RuntimeError):
        result = {"error": "資料の場所、使用中のファイル、書き込み権限と空き容量を確認してください。"}
    print(json.dumps(result, ensure_ascii=False))
