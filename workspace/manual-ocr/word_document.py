"""一度に1つの DOCX を扱う。差分はメモリに保持し、承認後だけ書き込む。"""
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path
import secrets
from zipfile import BadZipFile, ZipFile

from lxml import etree

import word_images as pictures
from reader import MAX_WORD_BYTES, WORD, byte_limit

PART = "word/document.xml"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
TEXT_LIMIT = 2000


def _xml(data):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.fromstring(data, parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError("DTD を含む文書は対象外です。")
    return root


def _document(raw):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names = archive.namelist()
            if (len(set(names)) != len(names) or PART not in names
                    or sum(i.file_size for i in archive.infolist()) > 200 * 1024**2):
                raise ValueError("Word 文書の構造または展開サイズが対象外です。")
            if any(n.lower().startswith("_xmlsignatures/") or n.lower().endswith("vbaproject.bin")
                   for n in names):
                raise ValueError("署名やマクロを含む文書は対象外です。")
            if "word/settings.xml" in names:
                settings = _xml(archive.read("word/settings.xml"))
                if any(settings.find(WORD + tag) is not None for tag in
                       ("documentProtection", "writeProtection", "trackRevisions")):
                    raise ValueError("保護または変更履歴の設定がある文書は対象外です。")
            root = _xml(archive.read(PART))
            if root.tag != WORD + "document" or root.find(WORD + "body") is None:
                raise ValueError("通常の .docx を指定してください。")
            if any(next(root.iter(WORD + tag), None) is not None for tag in
                   ("ins", "del", "moveFrom", "moveTo", "rPrChange", "pPrChange")):
                raise ValueError("変更履歴が残っている文書は対象外です。")
            return root
    except (BadZipFile, etree.XMLSyntaxError, RuntimeError) as error:
        raise ValueError("Word 文書を読み取れません。暗号化や破損を確認してください。") from error


def _editable(root):
    # reader.py の検索結果と同じ段落番号。制御要素をまたぐ編集は行わない。
    paragraphs = {}
    ancestors = {WORD + tag for tag in ("document", "body", "tbl", "tr", "tc")}
    field_depth = 0
    for number, p in enumerate(root.iter(WORD + "p"), 1):
        fields = list(p.iter(WORD + "fldChar"))
        if fields or field_depth:
            for field in fields:
                kind = field.get(WORD + "fldCharType")
                if kind == "begin":
                    field_depth += 1
                elif kind == "end":
                    field_depth = max(0, field_depth - 1)
            continue
        if p.getparent().tag not in (WORD + "body", WORD + "tc"):
            continue
        if any(a.tag not in ancestors
               for a in p.iterancestors()):
            continue
        if any(c.tag not in (WORD + "pPr", WORD + "r", WORD + "proofErr") for c in p):
            continue
        runs = p.findall(WORD + "r")
        if any(c.tag not in (WORD + "rPr", WORD + "t") for r in runs for c in r):
            continue
        if any(p.find(f".//{WORD}{tag}") is not None for tag in ("vanish", "webHidden")):
            continue
        nodes = p.findall(f"{WORD}r/{WORD}t")
        text = "".join(n.text or "" for n in nodes)
        if text.strip() and len(text) <= TEXT_LIMIT and not any(c in text for c in "\r\n\t"):
            paragraphs[number] = (nodes, text, p.getparent().tag == WORD + "tc")
    return paragraphs


def validate_text(text, n):
    if (not isinstance(text, str) or not text.strip() or len(text) > TEXT_LIMIT
            or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF or c in "\ufffe\uffff" for c in text)):
        raise ValueError(f"段落{n} は改行・タブを含まない1〜{TEXT_LIMIT}文字にしてください。")


def _diff(before, after):
    return SequenceMatcher(None, before, after, autojunk=False).get_opcodes()


def _replace(nodes, before, after):
    # 一致部分の書式は元の w:t ごとに保持。追加分は置換開始位置の書式を使う。
    owners = [i for i, node in enumerate(nodes) for _ in (node.text or "")]
    fragments = [[] for _ in nodes]
    for op, a, b, c, d in _diff(before, after):
        if op == "equal":
            for i in range(a, b):
                fragments[owners[i]].append(before[i])
        elif op in ("insert", "replace"):
            fragments[owners[min(a, len(owners) - 1)]].append(after[c:d])
    for node, chars in zip(nodes, fragments):
        node.text = "".join(chars)
        if node.text != node.text.strip():
            node.set(SPACE, "preserve")


def _render(raw, edits, images, cleanup):
    root = _document(raw)
    paragraphs = _editable(root)
    for number, after in edits.items():
        nodes, before, _ = paragraphs[number]
        _replace(nodes, before, after)
    output = BytesIO()
    with ZipFile(BytesIO(raw)) as original:
        changed = pictures.parts(root, original, images, _xml, cleanup)
        changed[PART] = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
        with ZipFile(output, "w") as edited:
            for entry in original.infolist():
                name = entry.filename
                if name in cleanup.removed:
                    continue
                payload = changed[name] if name in changed else original.read(entry)
                edited.writestr(name, payload, compress_type=entry.compress_type)
            for name in changed.keys() - set(original.namelist()):
                edited.writestr(name, changed[name])
        data = output.getvalue()
        if len(data) > MAX_WORD_BYTES:
            raise ValueError("編集後の文書が64 MiB（約67.11 MB）を超えます。差し替え画像を小さくしてください。")
        with ZipFile(BytesIO(data)) as copy:
            expected = (set(original.namelist()) - cleanup.removed) | changed.keys()
            if set(copy.namelist()) != expected or any(
                copy.read(name) != (changed[name] if name in changed else original.read(name))
                for name in copy.namelist()
            ):
                raise ValueError("画像や関連ファイルの照合に失敗しました。")
            if images:
                pictures.verify_cleanup(copy, cleanup, _xml)
    actual = _editable(_document(data))
    if actual.keys() != paragraphs.keys() or any(
        actual[n][1] != edits.get(n, item[1]) for n, item in paragraphs.items()
    ):
        raise ValueError("編集結果と承認内容が一致しません。")
    return data


def _local(path):
    if path.drive.startswith("\\\\") or any(
        part.is_symlink() or part.is_junction() for part in (path, *path.parents)
    ):
        raise ValueError("リンクや共有パスは使用できません。")


def _read(path):
    _local(path)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("指定した原本がありません。")
    limit = byte_limit(path.suffix)
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"原本は{limit // 1024**2} MiB 以下にしてください。")
    return data


def _write_new(path, data):
    _local(path)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    # 既存ファイルとの競合時は open で停止。自分で新規作成した場合だけ失敗時に片付ける。
    output = path.open("xb")
    try:
        with output:
            output.write(data)
        if path.read_bytes() != data:
            raise ValueError("保存したファイルの照合に失敗しました。")
    except Exception:
        path.unlink(missing_ok=True)
        raise


@dataclass(frozen=True)
class Proposal:
    token: str
    edits: tuple[tuple[int, str], ...]
    images: tuple[tuple[int, bytes], ...]
    cleanup: pictures.Cleanup
    backup: Path
    output: Path
    layout: bytes | None = None


class Review:
    def __init__(self, path):
        self.path = Path(path).absolute()
        self.destination = self.path.parent
        if self.path.suffix.lower() != ".docx" or self.path.name.startswith("~$"):
            raise ValueError("編集対象の .docx ファイルを指定してください。")
        self.raw = _read(self.path)
        root = _document(self.raw)
        self.items = {n: {"number": n, "text": content, "table": table}
                      for n, (_, content, table) in _editable(root).items()}
        with ZipFile(BytesIO(self.raw)) as archive:
            self.images = {n: item for n, _, item in pictures.placements(root, archive, _xml)}
        from word_pages import sections
        self.sections = sections(self.raw, root)
        if not self.items and not self.images and not self.sections:
            raise ValueError("編集可能な段落がありません。")
        self.pending = None

    def _check_original(self):
        if _read(self.path) != self.raw:
            raise ValueError("確認中に原本が変更されました。保存せず終了し、原本を開き直してください。")

    def preview(self, changes, images=None):
        self.pending = None
        self._check_original()
        if images is None:
            images = {}
        if not isinstance(images, dict) or not isinstance(changes, dict) or not (changes or images):
            raise ValueError("変更箇所を指定してください。")
        differences = []
        edits = {}
        for key, text in changes.items():
            if not isinstance(key, str) or not key.isdecimal() or len(key) > 10:
                raise ValueError("段落番号が不正です。")
            n = int(key)
            if n not in self.items or str(n) != key:
                raise ValueError("編集できない段落です。")
            validate_text(text, n)
            before = self.items[n]["text"]
            if text == before:
                continue
            edits[n] = text
            differences.append({"number": n, "parts": [
                [before[a:b], text[c:d]] for _, a, b, c, d in _diff(before, text)
            ]})
        replacements = {}
        comparisons = []
        for key, value in images.items():
            if not isinstance(key, str) or not key.isdecimal() or len(key) > 9 or str(int(key)) != key:
                raise ValueError("画像番号が不正です。")
            n = int(key)
            before = pictures.original(self, n)
            before.thumbnail((1400, 1400))
            replacement = pictures.fit(self.images[n], value)
            if sum(map(len, replacements.values())) + len(replacement) > 24 * 1024**2:
                raise ValueError("画像の合計が大きすぎます。")
            replacements[n] = replacement
            comparisons.append(dict(number=n, paragraph=self.images[n]["paragraph"],
                                    before=pictures.encoded(pictures.png(before)),
                                    after=pictures.encoded(replacement)))
        if not edits and not replacements:
            raise ValueError("変更がありません。")
        backup, output = self._targets()
        cleanup = pictures.Cleanup()
        if replacements:
            with ZipFile(BytesIO(self.raw)) as archive:
                cleanup = pictures.cleanup_plan(_document(self.raw), archive, replacements, _xml)
            for comparison in comparisons:
                path = self.images[comparison["number"]]["path"]
                comparison["removeOriginal"] = path in cleanup.removed
        self.pending = Proposal(secrets.token_urlsafe(32), tuple(edits.items()), tuple(replacements.items()),
                                cleanup, backup, output)
        return {"token": self.pending.token, "changes": differences, "images": comparisons,
                "cleanup": cleanup.counts(), "original": str(self.path), "backup": str(backup), "output": str(output)}

    def _targets(self):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        name = f"{self.path.stem}_{stamp}"
        backup = self.destination / "backups" / f"{name}_原本.docx"
        output = self.destination / "outputs" / f"{name}_編集済み.docx"
        for target in (backup, output):
            _local(target)
        return backup, output

    def pages(self, number, *, target=None):
        from word_pages import ENGINE, meter, tune

        self.pending = None
        self._check_original()
        if type(number) is not int or number not in self.sections:
            raise ValueError("目次の項目を選び直してください。")
        section = self.sections[number]
        if target is None:
            with meter(self.raw, section) as measure:
                return {"engine": ENGINE, "before": measure(self.raw)}
        data, layout = tune(self.raw, section, {s.start for s in self.sections.values()}, target)
        self._check_original()
        backup, output = self._targets()
        self.pending = Proposal(secrets.token_urlsafe(32), (), (), pictures.Cleanup(), backup, output, data)
        return {"token": self.pending.token, "layout": layout, "number": number,
                "title": section.title, "original": str(self.path), "backup": str(backup), "output": str(output)}

    def finish(self, token, approve):
        plan = self.pending
        if not plan or token != plan.token:
            raise ValueError("この確認画面は無効です。差分をもう一度確認してください。")
        self.pending = None
        if approve is not True:
            return {"saved": False}
        self._check_original()
        for target in (plan.backup, plan.output):
            _local(target)
            if target.exists():
                raise ValueError("保存先に同名のファイルがあります。上書きしません。")
        # ページ調整は確認時に計測したバイト列に固定し、承認後は再生成しない。
        edited = plan.layout
        if edited is None:
            edited = _render(self.raw, dict(plan.edits), dict(plan.images), plan.cleanup)
        self._check_original()
        _write_new(plan.backup, self.raw)
        self._check_original()
        _write_new(plan.output, edited)
        return {"saved": True, "count": len(plan.edits) + len(plan.images) + int(plan.layout is not None),
                "cleanup": plan.cleanup.counts(), "backup": str(plan.backup), "output": str(plan.output)}
