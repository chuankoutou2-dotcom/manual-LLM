"""合成 DOCX の配置、承認とローカル画像処理。"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docx import Document
from docx.oxml.ns import qn
from PIL import Image

from test_reader import sample_docx, sample_image
from word_document import Review
from word_images import encoded, png, original
from word_review import dispatch


class PictureTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.docx"
        doc = Document(BytesIO(sample_docx(sample_image())))
        doc.sections[0].header.paragraphs[0].add_run().add_picture(BytesIO(sample_image()))
        doc.save(self.path)
        self.raw = self.path.read_bytes()
        self.review = Review(self.path)
        self.new = encoded(png(Image.new("RGB", (1100, 150), "red")))

    def test_shared_media(self):
        r = self.review
        self.assertEqual(r.images[1]["path"], r.images[2]["path"])
        plan = r.preview({"1": "更新"}, {"2": self.new})
        self.assertEqual(plan["images"][0]["paragraph"], 4)
        result = r.finish(plan["token"], True)
        self.assertEqual(result["count"], 2)
        self.assertEqual(self.raw, self.path.read_bytes())
        self.assertEqual(self.raw, Path(result["backup"]).read_bytes())
        saved = Review(result["output"])
        self.assertEqual(saved.items[1]["text"], "更新")
        self.assertEqual(original(saved, 1).tobytes(), original(r, 1).tobytes())
        self.assertEqual(encoded(png(original(saved, 2))), plan["images"][0]["after"])
        self.assertEqual(original(saved, 2).tobytes(), Image.new("RGBA", (1100, 150), "red").tobytes())
        doc = Document(result["output"])
        header = doc.sections[0].header
        rid = next(header._element.iter(qn("a:blip"))).get(qn("r:embed"))
        self.assertEqual(header.part.related_parts[rid].blob, sample_image())
        for attr in ("w", "h"):
            self.assertEqual(saved.images[2][attr], r.images[2][attr])

    def test_padding_image_only(self):
        doc = Document()
        doc.add_picture(BytesIO(sample_image()))
        doc.save(self.path)
        r = Review(self.path)
        plan = r.preview({}, {"1": encoded(png(Image.new("RGB", (150, 150), "blue")))})
        image = original(Review(r.finish(plan["token"], True)["output"]), 1)
        self.assertEqual(image.size, (1100, 150))
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertEqual(image.getpixel((550, 75)), (0, 0, 255, 255))

    def test_cancel_recheck(self):
        r = self.review
        token = r.preview({}, {"1": self.new})["token"]
        self.assertFalse(r.finish(token, False)["saved"])
        fresh = r.preview({}, {"2": self.new})["token"]
        with self.assertRaises(ValueError):
            r.finish(token, True)
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            r.finish(fresh, True)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_output_limit(self):
        token = self.review.preview({}, {"1": self.new})["token"]
        with patch("word_document.MAX_WORD_BYTES", len(self.raw)):
            with self.assertRaisesRegex(ValueError, "編集後"):
                self.review.finish(token, True)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_invalid(self):
        for changes in ({"3": self.new}, {"1": "broken"}, {"1": encoded(b"bad")}):
            with self.assertRaises(ValueError):
                self.review.preview({}, changes)
        with self.assertRaises(ValueError):
            dispatch(self.review, False, "/ask", {"number": 1, "question": "test"})

    def test_vision(self):
        with patch("local_models._require_local"), patch("local_models._request") as model:
            model.return_value = {"message": {"content": "E102"}}
            with self.assertRaises(ValueError):
                dispatch(self.review, True, "/ask", {"number": 2, "question": " "})
            model.assert_not_called()
            result = dispatch(self.review, True, "/ask", {"number": 2, "question": "番号は？"})
            self.assertEqual(result["text"], "E102")
            self.assertEqual(model.call_args.args[1]["messages"], [{
                "role": "user", "images": [encoded(png(original(self.review, 2)))], "content": "番号は？"
            }])
