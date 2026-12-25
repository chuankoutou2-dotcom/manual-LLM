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

from reader import WORD as W, MAX_WORD_BYTES
from word_document import PART, _document, _xml
from word_images import WP, A, PIC, R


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
        if re.fullmatch(r"(?:toc|目次)\s*(?:\d+|heading|見出し)?", name or style, re.I):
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


def sections(raw, root=None):
    if root is None:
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
    for name, p in zip(names, (paragraphs[0], paragraphs[-1])):
        index = int(p.find(W+"pPr") is not None) if name == names[0] else len(p)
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
    blocks = _document(raw).find(W+"body")[section.start:section.stop]
    if any(block.tag not in (W+"p", W+"tbl", W+"sectPr") and
           next(block.iter(W+"p"), None) is not None for block in blocks):
        raise ValueError("項目内に特殊な構造があり、見出しの範囲を確認できません。")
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


# 行間（1行=240）、段落の前後（1pt=20）、画像の縦横の倍率（%）。
# 元の画像を保つ案から試し、達成できなければ画像の倍率も変更する。
COMPACT = ((264, 0, 100, 100), (240, 0, 0, 100), (240, 0, 0, 95),
           (240, 0, 0, 90), (240, 0, 0, 85), (240, 0, 0, 80), (240, 0, 0, 75), (240, 0, 0, 70))
EXPAND = ((288, 20, 200, 100), (312, 40, 240, 100), (336, 80, 280, 105),
          (360, 100, 320, 110), (396, 140, 360, 115), (432, 180, 400, 115), (480, 240, 480, 115))


def _spacing(p, line, before, after):
    props = p.find(W+"pPr")
    if props is None:
        props = etree.Element(W+"pPr")
        p.insert(0, props)
    spacing = props.find(W+"spacing")
    if spacing is None:
        spacing = etree.Element(W+"spacing")
        # WordprocessingML の pPr 内の順序を保持する。
        later = {W+tag for tag in ("ind", "contextualSpacing", "mirrorIndents", "suppressOverlap",
                 "jc", "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl",
                 "divId", "cnfStyle", "rPr", "sectPr", "pPrChange")}
        props.insert(next((i for i, node in enumerate(props) if node.tag in later), len(props)), spacing)
    for tag in ("beforeLines", "afterLines"):
        spacing.attrib.pop(W+tag, None)
    for key, val in dict(lineRule="auto", line=line, before=before, after=after,
                         beforeAutospacing=0, afterAutospacing=0).items():
        spacing.set(W+key, str(val))


def _max_frame(body):
    # 複数セクションや段組み等、幅を確定できない場合は拡大しない。
    props = list(body.iter(W+"sectPr"))
    if len(props) != 1:
        return None
    cols = props[0].find(W+"cols")
    if cols is not None and (cols.get(W+"num", "1") != "1" or len(cols)):
        return None
    size, margin = props[0].find(W+"pgSz"), props[0].find(W+"pgMar")
    if size is None or margin is None:
        return None
    width = int(size.get(W+"w", 0)) - sum(int(margin.get(W+k, 0)) for k in ("left", "right", "gutter"))
    height = int(size.get(W+"h", 0)) - sum(int(margin.get(W+k, 0)) for k in ("top", "bottom"))
    return width*635, height*635


def _resize(p, percent, bounds):
    if percent == 100:
        return 0
    frames = p.findall(f"{W}r/{W}drawing/{WP}inline")
    if percent > 100 and (not bounds or len(frames) != 1 or p.getparent().tag != W+"body"
                          or any((t.text or "").strip() for t in p.iter(W+"t"))
                          or p.find(f"{W}pPr/{W}ind") is not None):
        return 0
    count = 0
    for frame in frames:
        size = frame.find(WP+"extent")
        pic = frame.find(f"{A}graphic/{A}graphicData/{PIC}pic")
        if size is None or pic is None:
            continue
        blip = pic.find(f"{PIC}blipFill/{A}blip")
        transform = pic.find(f"{PIC}spPr/{A}xfrm")
        if blip is None or not blip.get(R+"embed") or transform is None or transform.get("rot", "0") != "0":
            continue
        inner = transform.find(A+"ext")
        if inner is None:
            continue
        sizes = [(node, key, round(int(node.get(key, 0)) * percent / 100))
                 for node in (size, inner) for key in ("cx", "cy")]
        if any(value <= 0 for _, _, value in sizes):
            continue
        if percent > 100 and (sizes[0][2] > bounds[0] or sizes[1][2] > bounds[1]):
            continue
        for node, key, value in sizes:
            node.set(key, str(value))
        count += 1
    return count


def candidate(raw, section, headings, setting):
    line, before, after, percent = setting
    root = _document(raw)
    body = root.find(W+"body")
    bounds = _max_frame(body)
    paragraphs = images = 0
    for pos in range(section.start+1, section.stop):
        block = body[pos]
        if pos in headings:
            continue
        if block.tag == W+"p":
            if any(next(block.iter(W+tag), None) is not None for tag in ("fldChar", "instrText", "fldSimple")):
                continue
            _spacing(block, line, before, after)
            paragraphs += 1
            images += _resize(block, percent, bounds)
        elif block.tag == W+"tbl" and percent < 100:
            for p in block.iter(W+"p"):
                if p.getparent().tag == W+"tc":
                    images += _resize(p, percent, bounds)
    if not paragraphs and not images:
        return None
    data = pack(raw, root)
    if len(data) > MAX_WORD_BYTES:
        raise ValueError("調整後の文書が64 MiB（約67.11 MB）を超えます。")
    _document(data)
    return data, dict(line=round(line/240, 3), beforePt=before/20, afterPt=after/20,
                      percent=percent, paragraphs=paragraphs, images=images)


def tune(raw, section, headings, target):
    if type(target) is not int or target < 1:
        raise ValueError("目標は1以上の整数で指定してください。")
    with meter(raw, section) as measure:
        before = measure(raw)
        if before["count"] == target:
            raise ValueError(f"すでに{target}ページです。変更はありません。")
        presets = COMPACT if target < before["count"] else EXPAND
        counts = {before["count"]}
        previous = None
        previous_count = before["count"]
        # 原稿の余白が特に大きい／小さい場合、最初の候補で目標を通過することもある。
        # そのときは逆方向の余白設定も試す。画像倍率は元のままにする。
        attempts = list(presets)
        for setting in attempts:
            item = candidate(raw, section, headings, setting)
            if item is None:
                continue
            data, detail = item
            after = measure(data)
            counts.add(after["count"])
            if after["count"] == target:
                return data, dict(engine=ENGINE, before=before, after=after, **detail)
            if not previous and (after["count"]-target)*(previous_count-target) < 0:
                reverse = EXPAND if target < before["count"] else COMPACT[:2]
                attempts[1:] = [(line, pre, post, 100) for line, pre, post, _ in reverse]
            # 大きな項目で目標を飛び越えたら、中間の設定も実測する。
            if previous and (after["count"]-target)*(previous_count-target) < 0:
                low, high = previous, setting
                for _ in range(5):
                    mid = tuple(round((x+y)/2) for x, y in zip(low, high))
                    if mid in (low, high):
                        break
                    middle = candidate(raw, section, headings, mid)
                    if middle is None:
                        break
                    data, detail = middle
                    probe = measure(data)
                    counts.add(probe["count"])
                    if probe["count"] == target:
                        return data, dict(engine=ENGINE, before=before, after=probe, **detail)
                    if (probe["count"]-target)*(previous_count-target) > 0:
                        low = mid
                    else:
                        high = mid
                break
            previous, previous_count = setting, after["count"]
            if detail["images"] == 0 and setting[3] < 100:
                break
    reached = "・".join(map(str, sorted(counts)))
    raise ValueError(f"目標の{target}ページに調整できませんでした。実測は{reached}ページです。"
                     "保存していません。目標や手動改ページを確認してください。")
