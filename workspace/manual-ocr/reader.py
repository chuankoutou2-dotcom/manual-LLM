"""Word の本文・埋め込み画像と PDF の表示ページをローカルで読む。"""
from io import BytesIO
from pathlib import Path, PurePosixPath
import os
import subprocess
import unicodedata
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from PIL import Image, ImageOps, UnidentifiedImageError
import pypdfium2 as pdf

MAX_BYTES = 50 * 1024**2
MAX_PIXELS = 20_000_000
MAX_PAGES = 100
LANGUAGES = {"jpn", "eng"}


def tesseract(*args, data=None):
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


def read_image(raw):
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "BMP", "TIFF"]) as image:
            return ocr(image) or "（文字を検出できませんでした）"
    except UnidentifiedImageError:
        return "（未対応または破損した画像）"


def read_docx(raw):
    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    drawing = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with ZipFile(BytesIO(raw)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 200 * 1024**2:
            raise ValueError("Word ファイルの展開後のサイズが上限を超えました。")
        root = fromstring(archive.read("word/document.xml"))
        relations = fromstring(archive.read("word/_rels/document.xml.rels"))
        # 外部リンクや任意のパスは開かない。アーカイブ内の画像だけを読む。
        media = {}
        for entry in relations:
            target = PurePosixPath(entry.get("Target", ""))
            if (entry.get("TargetMode", "Internal") == "Internal"
                    and entry.get("Type", "").endswith("/image")
                    and target.parent == PurePosixPath("media")):
                media[entry.get("Id")] = "word/" + str(target)
        cache = {}
        number = 0
        for index, paragraph in enumerate(root.iter(word + "p"), start=1):
            text = "".join(t.text or "" for t in paragraph.iter(word + "t")).strip()
            if text:
                yield f"[Word 段落{index} 本文]\n{text}"
            for blip in paragraph.iter(drawing + "blip"):
                number += 1
                if number > 300:
                    raise ValueError("画像数が上限を超えました。")
                name = media.get(blip.get(rel + "embed"))
                if not name:
                    content = "（リンク画像または未対応の参照。取得せず）"
                else:
                    if name not in cache:
                        cache[name] = read_image(archive.read(name))
                    content = cache[name]
                yield f"[Word 段落{index} 画像{number} OCR・要照合]\n{content}"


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
                    yield f"[PDF p.{index} 本文]\n{text}"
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
                    content = "\n".join(extra) or "（文字を検出できませんでした）"
                    yield f"[PDF p.{index} OCR・要照合]\n{content}"
            finally:
                page.close()


def extract(raw, suffix):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("空のファイルまたは50 MiB超のファイルです。")
    if suffix.lower() == ".docx":
        parts = read_docx(raw)
    elif suffix.lower() == ".pdf":
        parts = read_pdf(raw)
    elif suffix.lower() in {".png", ".jpg", ".jpeg"}:
        parts = ["[画像 OCR・要照合]\n" + read_image(raw)]
    else:
        raise ValueError("未対応のファイル形式です。")
    result = "\n\n".join(parts)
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
        print(extract(source.read(MAX_BYTES + 1), path.suffix))
