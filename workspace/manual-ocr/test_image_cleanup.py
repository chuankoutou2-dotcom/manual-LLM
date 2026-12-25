"""承認後の DOCX を ZIP として開き、画像データと関連定義を直接調べる。"""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document
from lxml import etree
from PIL import Image

from test_reader import sample_docx, sample_image
from word_document import PART, Review
from word_images import A, R, RELS, TYPES, encoded, original, png


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "合成.docx"
        self.old = sample_image()
        self.path.write_bytes(sample_docx(self.old))
        self.red = encoded(png(Image.new("RGBA", (1100, 150), "red")))
        self.blue = encoded(png(Image.new("RGBA", (1100, 150), "blue")))

    def save(self, review, changes, removed, retained):
        before = review.path.read_bytes()
        plan = review.preview({}, changes)
        self.assertEqual(plan["cleanup"], {"removed": removed, "retained": retained})
        self.assertFalse(Path(plan["output"]).exists())
        self.assertFalse(Path(plan["backup"]).exists())
        saved = review.finish(plan["token"], True)
        self.assertEqual(saved["cleanup"], plan["cleanup"])
        self.assertEqual(before, review.path.read_bytes())
        self.assertEqual(before, Path(saved["backup"]).read_bytes())
        return Review(saved["output"]), plan

    def assert_gone(self, saved, path, old_bytes):
        with ZipFile(saved.path) as archive:
            self.assertNotIn(path, archive.namelist())
            for name in archive.namelist():
                self.assertNotIn(old_bytes, archive.read(name))
            for name in (RELS, TYPES):
                self.assertNotIn(path.split("/")[-1].encode(), archive.read(name))

    def test_all_shared_occurrences(self):
        review = Review(self.path)
        saved, plan = self.save(review, {"1": self.red, "2": self.blue}, 1, 0)
        self.assertTrue(all(c["removeOriginal"] for c in plan["images"]))
        self.assert_gone(saved, review.images[1]["path"], self.old)
        self.assertEqual(len(Document(saved.path).inline_shapes), 2)
        self.assertEqual(original(saved, 1).getpixel((0, 0)), (255, 0, 0, 255))
        self.assertEqual(original(saved, 2).getpixel((0, 0)), (0, 0, 255, 255))

    def test_last_use_then_replace_again(self):
        review = Review(self.path)
        old_path = review.images[1]["path"]
        first, plan = self.save(review, {"1": self.red}, 0, 1)
        self.assertFalse(plan["images"][0]["removeOriginal"])
        with ZipFile(first.path) as archive:
            self.assertEqual(archive.read(old_path), self.old)
            red_path = first.images[1]["path"]
            red_bytes = archive.read(red_path)
            self.assertIn(red_path.encode(), archive.read(TYPES))
        second, _ = self.save(first, {"2": self.blue}, 1, 0)
        self.assert_gone(second, old_path, self.old)
        third, _ = self.save(second, {"1": self.blue}, 1, 0)
        self.assert_gone(third, red_path, red_bytes)
        self.assertEqual(original(third, 2).tobytes(), original(second, 2).tobytes())

    def test_one_jpeg_and_unrelated_picture(self):
        doc = Document()
        jpeg = BytesIO()
        Image.new("RGB", (80, 60), "gray").save(jpeg, format="JPEG")
        doc.add_picture(BytesIO(jpeg.getvalue()))
        doc.add_picture(BytesIO(self.old))
        doc.save(self.path)
        review = Review(self.path)
        saved, _ = self.save(review, {"1": self.red}, 1, 0)
        self.assert_gone(saved, review.images[1]["path"], jpeg.getvalue())
        with ZipFile(saved.path) as archive:
            self.assertEqual(archive.read(review.images[2]["path"]), self.old)

    def test_header_footer_still_use_it(self):
        doc = Document(self.path)
        for part in (doc.sections[0].header, doc.sections[0].footer):
            part.paragraphs[0].add_run().add_picture(BytesIO(self.old))
        doc.save(self.path)
        review = Review(self.path)
        saved, plan = self.save(review, {"1": self.red, "2": self.blue}, 0, 1)
        self.assertFalse(any(c["removeOriginal"] for c in plan["images"]))
        with ZipFile(saved.path) as archive:
            self.assertEqual(archive.read(review.images[1]["path"]), self.old)
            self.assertNotIn(b"image1.png", archive.read(RELS))
        section = Document(saved.path).sections[0]
        for part in (section.header, section.footer):
            rid = next(part._element.iter(A+"blip")).get(R+"embed")
            self.assertEqual(part.part.related_parts[rid].blob, self.old)

    def test_another_id_and_unlisted_crop(self):
        # 別の関連 ID かつ一覧に出ない画像でも参照を保持する。
        buf = BytesIO()
        with ZipFile(self.path) as source, ZipFile(buf, "w") as out:
            for name in source.namelist():
                data = source.read(name)
                if name == RELS:
                    rels = etree.fromstring(data)
                    alias = deepcopy(next(r for r in rels if r.get("Type").endswith("/image")))
                    alias.set("Id", "rOther")
                    alias.set("Target", "/word/media/image1.png")
                    rels.append(alias)
                    data = etree.tostring(rels)
                if name == PART:
                    root = etree.fromstring(data)
                    second = list(root.iter(A+"blip"))[1]
                    second.set(R+"embed", "rOther")
                    crop = etree.Element(A+"srcRect", l="100")
                    second.addnext(crop)
                    data = etree.tostring(root)
                out.writestr(name, data)
        self.path.write_bytes(buf.getvalue())
        review = Review(self.path)
        self.assertEqual(len(review.images), 1)
        saved, _ = self.save(review, {"1": self.red}, 0, 1)
        with ZipFile(saved.path) as archive:
            self.assertEqual(archive.read(review.images[1]["path"]), self.old)
            self.assertIn(b"rOther", archive.read(RELS))

    def test_cancel_or_failed_check_never_writes(self):
        review = Review(self.path)
        for approve in (False, True):
            plan = review.preview({}, {"1": self.red, "2": self.blue})
            if approve:
                with patch("word_images.verify_cleanup", side_effect=ValueError("照合エラー")):
                    with self.assertRaisesRegex(ValueError, "照合エラー"):
                        review.finish(plan["token"], True)
            else:
                self.assertFalse(review.finish(plan["token"], False)["saved"])
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])
            self.assertEqual(self.path.read_bytes(), review.raw)
