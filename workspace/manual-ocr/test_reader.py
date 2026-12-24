from io import BytesIO
import os
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
import requests

from reader import check_languages, extract
from start_ui import local_reader


def sample_image():
    default = (r"C:\Windows\Fonts\meiryo.ttc" if os.name == "nt"
               else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    font = ImageFont.truetype(os.getenv("TEST_FONT", default), 70)
    image = Image.new("RGB", (1100, 150), "white")
    ImageDraw.Draw(image).text((60, 20), "電源ボタンを押す  E102", fill="black", font=font)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def sample_docx(image):
    document = Document()
    document.add_paragraph("初期設定の手順")
    document.add_picture(BytesIO(image))
    document.add_table(rows=1, cols=1).cell(0, 0).text = "資料番号 A37"
    document.add_picture(BytesIO(image))
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def sample_pdf(image):
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=(500, 300))
    for page in range(1, 4):
        if page != 1:
            canvas.setFont("Helvetica", 18)
            canvas.drawString(24, 245, f"Manual page {page}")
        if page != 3:
            canvas.drawImage(ImageReader(BytesIO(image)), 24, 70, 440, 60)
        canvas.showPage()
    canvas.save()
    return stream.getvalue()


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        check_languages()
        cls.image = sample_image()

    def test_docx(self):
        text = extract(sample_docx(self.image), ".docx")
        self.assertIn("初期設定の手順", text)
        self.assertIn("資料番号 A37", text)
        self.assertIn("段落2 画像1", text)
        self.assertIn("段落4 画像2", text)
        self.assertEqual(text.count("E102"), 2)
        self.assertIn("電源ボタンを押す", "".join(text.split()))

    def test_pdf(self):
        text = extract(sample_pdf(self.image), ".PDF")
        self.assertIn("p.1 OCR", text)
        self.assertIn("p.2 OCR", text)
        self.assertIn("Manual page 2", text)
        self.assertIn("Manual page 3", text)
        self.assertNotIn("p.3 OCR", text)
        self.assertEqual(text.count("E102"), 2)
        self.assertEqual("".join(text.split()).count("電源ボタンを押す"), 2)

    def test_external_image_not_opened(self):
        result = BytesIO()
        with ZipFile(BytesIO(sample_docx(self.image))) as source, ZipFile(result, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                if name == "word/_rels/document.xml.rels":
                    data = data.replace(b'Target="media/image1.png"',
                                        b'TargetMode="External" Target="https://example.invalid/a.png"')
                target.writestr(name, data)
        with patch("reader.read_image") as read:
            self.assertIn("取得せず", extract(result.getvalue(), ".docx"))
            read.assert_not_called()

    def test_missing_language(self):
        with patch("reader.tesseract", return_value="eng"):
            with self.assertRaisesRegex(ValueError, "jpn"):
                check_languages()

    def test_local_reader(self):
        with local_reader() as (url, key), requests.Session() as client:
            client.trust_env = False
            endpoint = url + "/process"
            self.assertEqual(client.put(endpoint, data=self.image, timeout=5).status_code, 403)
            client.headers["Authorization"] = "Bearer " + key
            client.headers["X-Filename"] = "test.png"
            response = client.put(endpoint, data=self.image, timeout=70)
            self.assertIn("E102", response.json()["page_content"])
            client.headers["X-Filename"] = "test.exe"
            self.assertEqual(client.put(endpoint, data=self.image, timeout=5).status_code, 422)


if __name__ == "__main__":
    unittest.main()
