"""Word の見出しを範囲に変換し、計測専用の一時コピーで物理ページを数える。"""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from lxml import etree
import pypdfium2 as pdf

from reader import WORD as W
from word_document import PART, _document, _xml


@dataclass(frozen=True)
class Section:
    number: int
    title: str
    level: int
    start: int  # 本文直下の要素の添字。表も1要素。
    stop: int   # 次の同階層以上の見出し、または本文末尾（含めない）


def _value(node, path):
    child = node.find("/".join(W + tag for tag in path.split("/")))
    return child.get(W + "val", "") if child is not None else ""


def _level(p, styles):
    level = _value(p, "pPr/outlineLvl")
    style = _value(p, "pPr/pStyle")
    seen = set()
    while not level and style and style not in seen:
        seen.add(style)
        definition = styles.get(style)
        name = _value(definition, "name") if definition is not None else ""
        if re.fullmatch(r"(toc|目次)\s*\d*", name or style, re.I):
            return None
        if definition is not None:
            level = _value(definition, "pPr/outlineLvl")
        match = re.fullmatch(r"(?:heading|見出し)\s*([1-9])", name or style, re.I)
        if not level and match:
            return int(match[1])
        style = _value(definition, "basedOn") if definition is not None else ""
    if len(level) == 1 and level in "012345678":
        return int(level) + 1
    return None


def sections(raw):
    root = _document(raw)
    styles = {}
    with ZipFile(BytesIO(raw)) as archive:
        if "word/styles.xml" in archive.namelist():
            styles = {s.get(W+"styleId"): s for s in _xml(archive.read("word/styles.xml")).findall(W+"style")
                      if s.get(W+"type") == "paragraph"}
    body = root.find(W+"body")
    numbers = {p: i for i, p in enumerate(root.iter(W+"p"), 1)}
    headings = []
    for i, p in enumerate(body):
        if p.tag != W+"p":
            continue
        level = _level(p, styles)
        if level:
            text = "".join(t.text or "" for t in p.iter(W+"t")).strip()
            headings.append((numbers[p], text or "（見出し名なし）", level, i))
    result = {}
    stack = []
    for number, title, level, start in reversed(headings):
        while stack and stack[-1].level > level:
            stack.pop()
        section = Section(number, title, level, start, stack[-1].start if stack else len(body))
        result[number] = section
        stack.append(section)
    return dict(reversed(result.items()))


def pack(raw, root):
    output = BytesIO()
    xml = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
    with ZipFile(BytesIO(raw)) as src, ZipFile(output, "w") as dst:
        for entry in src.infolist():
            dst.writestr(entry.filename, xml if entry.filename == PART else src.read(entry),
                         compress_type=entry.compress_type)
    return output.getvalue()


def _check_sources(raw):
    # レイアウトエンジンが外部資料を取得する可能性のある文書は開かない。
    with ZipFile(BytesIO(raw)) as archive:
        for name in archive.namelist():
            if name.endswith(".rels"):
                for link in _xml(archive.read(name)):
                    if (link.get("TargetMode", "").lower() == "external"
                            and not link.get("Type", "").endswith("/hyperlink")):
                        raise ValueError("外部画像や外部テンプレートを含む文書は計測できません。")
            if name.startswith("word/") and name.endswith(".xml"):
                root = _xml(archive.read(name))
                codes = "".join(n.text or "" for n in root.iter(W+"instrText"))
                codes += " ".join(n.get(W+"instr", "") for n in root.iter(W+"fldSimple"))
                if (re.search(r"INCLUDETEXT|INCLUDEPICTURE|DDE|DATABASE|\bLINK\b|\bRD\s", codes, re.I)
                        or next(root.iter(W+"altChunk"), None) is not None):
                    raise ValueError("外部データを読み込む可能性のあるフィールドは計測できません。")


def _marked(raw, section):
    root = _document(raw)
    blocks = root.find(W+"body")[section.start:section.stop]
    paragraphs = [p for block in blocks for p in block.iter(W+"p")
                  if p.getparent().tag in (W+"body", W+"tc")]
    if not paragraphs:
        raise ValueError("項目の範囲を特定できません。")
    names = ["Manual" + secrets.token_hex(10) for _ in range(2)]
    used = {node.get(W+"id") for node in root.iter(W+"bookmarkStart")}
    for name, p, index in ((names[0], paragraphs[0], int(paragraphs[0].find(W+"pPr") is not None)),
                           (names[1], paragraphs[-1], len(paragraphs[-1]))):
        ident = str(secrets.randbelow(1_000_000_000))
        while ident in used:
            ident = str(secrets.randbelow(1_000_000_000))
        used.add(ident)
        p.insert(index, etree.Element(W+"bookmarkStart", {W+"id": ident, W+"name": name}))
        p.insert(index+1, etree.Element(W+"bookmarkEnd", {W+"id": ident}))
    return pack(raw, root), names


def _libreoffice(path, names):
    options = 'pdf:writer_pdf_Export:{"ExportBookmarksToPDFDestination":{"type":"boolean","value":"true"}}'
    dest = path.with_suffix(".pdf")
    dest.unlink(missing_ok=True)
    try:
        subprocess.run(["soffice", "-env:UserInstallation=" + (path.parent / "profile").as_uri(),
                        "--headless", "--convert-to", options, "--outdir", str(path.parent), str(path)],
                       timeout=60, check=True, capture_output=True)
        with pdf.PdfDocument(dest) as document:
            pages = []
            for name in names:
                point = pdf.raw.FPDF_GetNamedDestByName(document, name.encode("ascii"))
                if not point:
                    raise ValueError("項目の開始または終了ページを確認できません。")
                pages.append(1 + pdf.raw.FPDFDest_GetDestPageIndex(document, point))
            return (*pages, len(document))
    except (OSError, subprocess.SubprocessError, pdf.PdfiumError) as exc:
        raise ValueError("LibreOffice でページを計測できません。環境と文書を確認してください。") from exc


@contextmanager
def _word():
    try:
        import pythoncom
        from win32com.client import DispatchEx
    except ImportError as exc:
        raise ValueError("ページ計測にはデスクトップ版 Word と pywin32 が必要です。") from exc

    pythoncom.CoInitialize()
    try:
        app = DispatchEx("Word.Application")
        try:
            app.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
            app.DisplayAlerts = 0

            def read(path, names):
                doc = app.Documents.Open(FileName=str(path), ReadOnly=True, AddToRecentFiles=False,
                                         ConfirmConversions=False, Visible=False)
                try:
                    doc.Repaginate()
                    # wdActiveEndPageNumber は章ごとの振り直しを含まない物理ページ。
                    pages = [int(doc.Bookmarks.Item(name).Range.Information(3)) for name in names]
                    return (*pages, int(doc.ComputeStatistics(2)))
                finally:
                    doc.Close(0)
            yield read
        finally:
            app.Quit(0)
    except pythoncom.com_error as exc:
        raise ValueError("Word でページを計測できません。Word の起動と文書を確認してください。") from exc
    finally:
        pythoncom.CoUninitialize()


ENGINE = "Microsoft Word" if os.name == "nt" else "LibreOffice（Word と異なる場合があります）"


@contextmanager
def meter(raw, section):

    _check_sources(raw)
    with TemporaryDirectory(prefix="manual-pages-") as temp, (
            _word() if os.name == "nt" else nullcontext(_libreoffice)) as read:
        path = Path(temp) / "measure.docx"

        def measure(data):
            marked, names = _marked(data, section)
            path.write_bytes(marked)
            start, end, total = read(path, names)
            if not 1 <= start <= end <= total:
                raise ValueError("ページの範囲を正しく計測できません。")
            return dict(start=start, end=end, count=end-start+1, total=total)
        yield measure
