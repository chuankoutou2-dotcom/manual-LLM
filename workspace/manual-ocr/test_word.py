"""一時フォルダーの合成文書だけを使い、原本と確認画面の対応を検証する。"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from docx import Document
from docx.oxml import OxmlElement

from test_reader import sample_docx, sample_image
from word_document import PART, Review


class WordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = sample_docx(sample_image())

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "手順.docx"
        self.source.write_bytes(self.raw)
        self.review = Review(self.source)

    def assert_no_writes(self):
        self.assertEqual(list(self.source.parent.iterdir()), [self.source])
        self.assertEqual(self.source.read_bytes(), self.raw)

    def test_document(self):
        self.assertEqual(list(self.review.items), [1, 3])
        self.assertTrue(self.review.items[3]["table"])
        plan = self.review.preview({"1": "初期設定の方法", "3": "資料番号 A38"})
        self.assert_no_writes()
        self.assertEqual(plan["changes"][0]["parts"], [["初期設定の", "初期設定の"], ["手順", "方法"]])
        result = self.review.finish(plan["token"], True)
        self.assertEqual(result["count"], 2)
        self.assertEqual(self.source.read_bytes(), self.raw)
        self.assertEqual(Path(plan["backup"]).read_bytes(), self.raw)
        self.assertEqual(result["output"], plan["output"])
        with ZipFile(self.source) as before, ZipFile(result["output"]) as after:
            self.assertEqual(before.namelist(), after.namelist())
            for part in before.namelist():
                if part != PART:
                    self.assertEqual(before.read(part), after.read(part))
        copy = Document(result["output"])
        self.assertEqual(copy.paragraphs[0].text, "初期設定の方法")
        self.assertEqual(copy.tables[0].cell(0, 0).text, "資料番号 A38")
        self.assertEqual(len(copy.inline_shapes), 2)
        with self.assertRaises(ValueError):
            self.review.finish(plan["token"], True)

    def test_runs(self):
        doc = Document()
        paragraph = doc.add_paragraph()
        paragraph.add_run("開始").bold = True
        paragraph.add_run("ボタン")
        paragraph.add_run("を押す").italic = True
        doc.sections[0].header.paragraphs[0].text = "マニュアル"
        doc.add_paragraph("タブ\tを含む")
        doc.add_paragraph("リンク")._p.append(OxmlElement("w:hyperlink"))
        doc.save(self.source)
        review = Review(self.source)
        self.assertEqual(list(review.items), [1])
        plan = review.preview({"1": " 開始キーを押す "})
        copy = Document(review.finish(plan["token"], True)["output"])
        self.assertEqual(copy.paragraphs[0].text, " 開始キーを押す ")
        self.assertTrue(copy.paragraphs[0].runs[0].bold)
        self.assertTrue(copy.paragraphs[0].runs[2].italic)
        self.assertEqual(copy.sections[0].header.paragraphs[0].text, "マニュアル")
        self.assertEqual(copy.paragraphs[1].text, "タブ\tを含む")

    def test_cancel_stale_and_non_boolean(self):
        first = self.review.preview({"1": "案1"})
        second = self.review.preview({"1": "案2"})
        for token in (first["token"], "不正"):
            with self.assertRaises(ValueError):
                self.review.finish(token, True)
        self.assertFalse(self.review.finish(second["token"], False)["saved"])
        with self.assertRaises(ValueError):
            self.review.finish(second["token"], True)
        third = self.review.preview({"1": "案3"})
        self.assertFalse(self.review.finish(third["token"], "true")["saved"])
        self.assert_no_writes()

    def test_invalid(self):
        for changes in ({}, {"2": "画像"}, {"1": "初期設定の手順"}, {"1": "  "},
                        {"1": "改\n行"}, {"1": "長" * 2001}, {"01": "案"}, {"1": 1}):
            with self.subTest(changes=str(changes)[:20]), self.assertRaises(ValueError):
                self.review.preview(changes)
        self.assert_no_writes()

    def test_protected(self):
        doc = Document()
        doc.add_paragraph("テスト")
        doc.settings.element.append(OxmlElement("w:documentProtection"))
        doc.save(self.source)
        with self.assertRaisesRegex(ValueError, "保護"):
            Review(self.source)

    def test_changed_original(self):
        plan = self.review.preview({"1": "案"})
        self.source.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "原本が変更"):
            self.review.finish(plan["token"], True)
        self.assertEqual(self.source.read_bytes(), b"changed")
        self.assertEqual(list(self.source.parent.iterdir()), [self.source])

    def test_collision(self):
        plan = self.review.preview({"1": "案"})
        existing = Path(plan["output"])
        existing.parent.mkdir()
        existing.write_bytes(b"existing")
        with self.assertRaisesRegex(ValueError, "同名"):
            self.review.finish(plan["token"], True)
        self.assertEqual(existing.read_bytes(), b"existing")
        self.assertFalse(Path(plan["backup"]).exists())
        self.assertEqual(self.source.read_bytes(), self.raw)

    def test_link(self):
        link = self.source.parent / "outputs"
        try:
            link.symlink_to(self.source.parent, target_is_directory=True)
        except OSError:
            self.skipTest("リンクを作成できない環境")
        with self.assertRaisesRegex(ValueError, "リンク"):
            self.review.preview({"1": "案"})
