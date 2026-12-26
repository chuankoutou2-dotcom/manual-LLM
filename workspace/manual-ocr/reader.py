"""Word・PowerPoint の本文と画像、PDF の表示ページをローカルで読む。"""
from io import BytesIO
from pathlib import Path
import posixpath
import os
import subprocess
import unicodedata
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from PIL import Image, ImageOps, UnidentifiedImageError
import pypdfium2 as pdf

MAX_BYTES = 50 * 1024**2
MAX_WORD_BYTES = 64 * 1024**2
MAX_PIXELS = 20_000_000
MAX_PAGES = 100
LANGUAGES = {"jpn", "eng"}


def tesseract(*args, data=None):
    if os.environ.get("MANUAL_DOCKER_LIBRARY") == "1":
        from library.bridge import OCR, run
        return run("exec", "-i", OCR, "tesseract", *args, data=data, timeout=60).decode("utf-8").strip()
    env = {**os.environ, "OMP_THREAD_LIMIT": "2"}
    local_data = Path(__file__).resolve().parent / "tessdata"
    if local_data.is_dir():
        env["TESSDATA_PREFIX"] = str(local_data)
    installed = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR/tesseract.exe"
    default = str(installed) if os.name == "nt" and installed.is_file() else "tesseract"
    result = subprocess.run(
        [os.environ.get("TESSERACT_EXE", default), *args],
        input=data, capture_output=True, timeout=60, check=True,
        env=env,
    )
    return result.stdout.decode("utf-8").strip()


def check_languages():
    missing = LANGUAGES - set(tesseract("--list-langs").splitlines())
    if missing:
        raise ValueError("不足している言語データ " + ", ".join(sorted(missing)))


def ocr(image):
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("画像が大きすぎます。")
    # 透明背景の画面キャプチャも白地で読む。
    rgba = ImageOps.exif_transpose(image).convert("RGBA")
    gray = Image.new("L", rgba.size, 255)
    gray.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
    if gray.width < 1500 and gray.height < 1500:
        gray = gray.resize((gray.width * 2, gray.height * 2), Image.Resampling.LANCZOS)
    buf = BytesIO()
    gray.save(buf, format="PNG")
    return tesseract("stdin", "stdout", "-l", "jpn+eng", "--psm", "11", data=buf.getvalue())


NO_TEXT = "（文字を検出できませんでした）"
BAD_IMAGE = "（未対応または破損した画像）"
LINKED_IMAGE = "（リンク画像または未対応の参照。取得せず）"
OCR_MESSAGES = {NO_TEXT, BAD_IMAGE, LINKED_IMAGE}


def read_image(raw):
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "BMP", "TIFF"]) as image:
            return ocr(image) or NO_TEXT
    except UnidentifiedImageError:
        return BAD_IMAGE


WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PRESENTATION = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EXTENSIONS = (".docx", ".pptx", ".pdf", ".png", ".jpg", ".jpeg")


def relationships(archive, part, kind, directory):
    # 参照先は圧縮ファイル内の指定ディレクトリだけ。外部リンクはたどらない。
    parent, name = part.rsplit("/", 1)
    rels = f"{parent}/_rels/{name}.rels"
    if rels not in archive.namelist():
        return {}
    targets = {}
    for entry in fromstring(archive.read(rels)):
        if entry.get("TargetMode", "Internal") != "Internal" or not entry.get("Type", "").endswith("/" + kind):
            continue
        target = posixpath.normpath(posixpath.join(parent, entry.get("Target", ""))).lstrip("/")
        if posixpath.dirname(target) == directory:
            targets[entry.get("Id")] = target
    return targets


def read_office(raw, slides=False):
    with ZipFile(BytesIO(raw)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 200 * 1024**2:
            raise ValueError("展開後のサイズが上限を超えました。")
        parts = ["word/document.xml"]
        if slides:
            # slide1.xml 等のファイル名と、並べ替え後の表示順は一致しない。
            part = "ppt/presentation.xml"
            targets = relationships(archive, part, "slide", "ppt/slides")
            root = fromstring(archive.read(part))
            ids = root.findall(f"{PRESENTATION}sldIdLst/{PRESENTATION}sldId")
            if len(ids) > MAX_PAGES:
                raise ValueError("スライド数が上限を超えました。")
            parts = [targets[item.attrib[REL + "id"]] for item in ids]

        cache = {}
        number = 0
        for page, part in enumerate(parts, 1):
            root = fromstring(archive.read(part))
            media = relationships(archive, part, "image", "ppt/media" if slides else "word/media")
            blocks = [root] if slides else root.iter(WORD + "p")
            for index, block in enumerate(blocks, 1):
                if slides:
                    label = f"PowerPoint スライド{page}"
                    text = "\n".join("".join(t.text or "" for t in p.iter(DRAWING + "t"))
                                     for p in block.iter(DRAWING + "p"))
                else:
                    label = f"Word 段落{index}"
                    text = "".join(t.text or "" for t in block.iter(WORD + "t"))
                if text.strip():
                    yield label + " 本文", text.strip()
                for blip in block.iter(DRAWING + "blip"):
                    number += 1
                    if number > 300:
                        raise ValueError("画像数が上限を超えました。")
                    name = media.get(blip.get(REL + "embed"))
                    if not name:
                        content = LINKED_IMAGE
                    else:
                        if name not in cache:
                            cache[name] = read_image(archive.read(name))
                        content = cache[name]
                    yield f"{label} 画像{number} OCR・要照合", content


def line_key(line):
    return "".join(unicodedata.normalize("NFKC", line).split())


def read_pdf(raw):
    with pdf.PdfDocument(raw) as document:
        if len(document) > MAX_PAGES:
            raise ValueError("PDF を100ページ以内に分けてください。")
        for index, page in enumerate(document, start=1):
            try:
                text_page = page.get_textpage()
                text = text_page.get_text_bounded().strip()
                text_page.close()
                if text:
                    yield f"PDF p.{index} 本文", text
                # 本文とスクリーンショットが混在するページも画像として読む。
                if text and not any(page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])):
                    continue
                scale = 250 / 72
                width, height = page.get_size()
                if width * height * scale**2 > MAX_PIXELS:
                    raise ValueError("PDF のページサイズが大きすぎます。")
                bitmap = page.render(scale=scale)
                try:
                    scanned = ocr(bitmap.to_pil())
                finally:
                    bitmap.close()
                known = {line_key(line) for line in text.splitlines()}
                extra = [line for line in scanned.splitlines()
                         if line.strip() and line_key(line) not in known]
                if extra or not text:
                    content = "\n".join(extra) or NO_TEXT
                    yield f"PDF p.{index} OCR・要照合", content
            finally:
                page.close()


def byte_limit(suffix):
    return MAX_WORD_BYTES if suffix.lower() == ".docx" else MAX_BYTES


def sections(raw, suffix):
    limit = byte_limit(suffix)
    if not raw or len(raw) > limit:
        raise ValueError(f"空のファイルまたは{limit // 1024**2} MiB超のファイルです。")
    if suffix.lower() in {".docx", ".pptx"}:
        yield from read_office(raw, slides=suffix.lower() == ".pptx")
    elif suffix.lower() == ".pdf":
        yield from read_pdf(raw)
    elif suffix.lower() in {".png", ".jpg", ".jpeg"}:
        yield "画像 OCR・要照合", read_image(raw)
    else:
        raise ValueError("未対応のファイル形式です。")


def extract(raw, suffix):
    result = "\n\n".join(f"[{location}]\n{text}" for location, text in sections(raw, suffix))
    if not result:
        raise ValueError("本文や画像が見つかりません。")
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    path = parser.parse_args().file
    check_languages()
    with path.open("rb") as source:
        print(extract(source.read(byte_limit(path.suffix) + 1), path.suffix))
