"""本文の画像配置を文書順に識別し、選択した参照だけを変更する。"""
from base64 import b64decode, b64encode
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

from lxml import etree
from PIL import Image, ImageOps

from reader import MAX_PIXELS, WORD

RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
PIC = "{http://schemas.openxmlformats.org/drawingml/2006/picture}"


def placements(root, archive, parse):
    if RELS not in archive.namelist():
        return
    names = set(archive.namelist())
    links = {}
    for link in parse(archive.read(RELS)):
        target = link.get("Target", "")
        path = target[1:] if target.startswith("/") else "word/" + target
        if (link.get("Type", "").endswith("/image") and link.get("TargetMode", "Internal") == "Internal"
                and path.startswith("word/media/") and ".." not in path and path in names):
            if link.get("Id"):
                links[link.get("Id")] = path
    number = 0
    for paragraph, p in enumerate(root.iter(WORD + "p"), 1):
        for drawing in p.findall(f"{WORD}r/{WORD}drawing"):
            for frame in drawing:
                if frame.tag not in (WP+"inline", WP+"anchor"):
                    continue
                extent = frame.find(WP+"extent")
                fill = frame.find(f"{A}graphic/{A}graphicData/{PIC}pic/{PIC}blipFill")
                if fill is None or extent is None or fill.find(A+"tile") is not None:
                    continue
                crop = fill.find(A+"srcRect")
                if crop is not None and any(v != "0" for v in crop.attrib.values()):
                    continue
                blip = fill.find(A+"blip")
                if blip is None or blip.get(R+"link") or blip.find(".//{*}svgBlip") is not None:
                    continue
                path = links.get(blip.get(R+"embed"))
                if not path or not path.lower().endswith((".png", ".jpg", ".jpeg")):
                    continue
                try:
                    w, h = int(extent.get("cx", "")), int(extent.get("cy", ""))
                except ValueError:
                    continue
                if not (0 < w <= 2**32 and 0 < h <= 2**32):
                    continue
                number += 1
                yield number, blip, dict(number=number, paragraph=paragraph, path=path, w=w, h=h)


def pixels(data):
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
                raise ValueError("静止画は2000万画素以下にしてください。")
            return ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, Image.DecompressionBombError, SyntaxError) as error:
        raise ValueError("PNG または JPEG の静止画を指定してください。") from error


def png(image):
    stream = BytesIO()
    image.info.clear()
    image.save(stream, "PNG")
    return stream.getvalue()


def encoded(data):
    return b64encode(data).decode("ascii")


def original(review, number):
    if type(number) is not int or number not in review.images:
        raise ValueError("画像番号が不正です。")
    with ZipFile(BytesIO(review.raw)) as archive:
        return pixels(archive.read(review.images[number]["path"]))


def fit(item, value):
    if not isinstance(value, str) or len(value) > 12 * 1024**2:
        raise ValueError("画像データが不正です。")
    image = pixels(b64decode(value, validate=True))
    ratio = item["w"] / item["h"]
    w, h = image.size
    if abs(w - h * ratio) <= 0.5:
        return png(image)
    width = max(w, round(h * ratio))
    height = max(h, round(w / ratio))
    if width * height > MAX_PIXELS or max(width, height) > 32768:
        raise ValueError("余白を含めると大きすぎます。枠に近い縦横比の画像を指定してください。")
    canvas = Image.new("RGBA", (width, height))
    canvas.paste(image, ((width-w)//2, (height-h)//2))
    return png(canvas)


def parts(root, archive, replacements, parse):
    if not replacements:
        return {}
    rels = parse(archive.read(RELS))
    types = parse(archive.read(TYPES))
    result = {}
    for n, blip, _ in placements(root, archive, parse):
        if n not in replacements:
            continue
        rid = "rId" + uuid4().hex
        target = f"media/{rid}.png"
        name = "word/" + target
        blip.set(R+"embed", rid)
        etree.SubElement(rels, f"{{{etree.QName(rels).namespace}}}Relationship",
                         Id=rid, Type=R[1:-1]+"/image", Target=target)
        etree.SubElement(types, f"{{{etree.QName(types).namespace}}}Override",
                         PartName="/"+name, ContentType="image/png")
        result[name] = replacements[n]
    if len(result) != len(replacements):
        raise ValueError("画像の配置を照合できません。")
    result[RELS] = etree.tostring(rels, encoding="UTF-8", xml_declaration=True)
    result[TYPES] = etree.tostring(types, encoding="UTF-8", xml_declaration=True)
    return result
