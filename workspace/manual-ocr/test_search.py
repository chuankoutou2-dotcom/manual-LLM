from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from pptx import Presentation
from pptx.util import Inches
import requests

from manual_search import Index, NOT_FOUND, answer
from start_ui import local_search
from test_reader import sample_docx, sample_image, sample_pdf


def sample_slides(image):
    presentation = Presentation()
    for text in ("点検は主電源を切ってから行います。", "配線図"):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_textbox(0, 0, Inches(8), Inches(1)).text = text
    slide.shapes.add_picture(BytesIO(image), 0, Inches(1), width=Inches(6))
    # 表示順を反転し、ファイル名順で誤ったスライド番号を付けないか確認。
    ids = presentation.slides._sldIdLst
    ids.insert(0, ids[-1])
    out = BytesIO()
    presentation.save(out)
    return out.getvalue()


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        image = sample_image()
        (folder / "説明書.pdf").write_bytes(sample_pdf(image))
        (folder / "操作.docx").write_bytes(sample_docx(image))
        (folder / "点検.pptx").write_bytes(sample_slides(image))
        (folder / "故障.docx").write_bytes(b"broken")
        (folder / "~$編集.docx").write_bytes(b"office lock")
        cls.index = Index(folder)

    def test_pptx_position(self):
        self.assertEqual(self.index.files, 3)
        self.assertEqual(self.index.skipped, [("故障.docx", "BadZipFile")])
        result = answer(self.index, "主電源を切ってから行う作業は？")
        self.assertIn("点検.pptx  PowerPoint スライド2 本文", result)
        self.assertIn("点検は主電源", result)
        self.assertTrue(any(hit.location == "PowerPoint スライド1 画像1 OCR・要照合"
                            for hit in self.index.search("電源ボタン")))

    def test_mixed_documents(self):
        result = answer(self.index, "Ｅ１０２ の対処方法を教えて")
        self.assertIn("操作.docx  Word 段落2 画像1", result)
        self.assertIn("説明書.pdf  PDF p.", result)
        self.assertIn("OCR・要照合", result)
        self.assertEqual(result.count("操作.docx"), 1)
        self.assertIn("点検.pptx  PowerPoint スライド1", result)
        self.assertNotIn("A37", result)
        self.assertIn("Word 段落3 本文", answer(self.index, "資料番号 a37"))

    def test_no_evidence_no_model(self):
        with patch("local_models.summarize") as model:
            for question in ["E1020の初期設定の手順", "Ｅ１０の対処方法", "冷却液の交換周期は？"]:
                self.assertEqual(answer(self.index, question, True), NOT_FOUND)
            model.assert_not_called()

    def test_empty_or_invalid_citations(self):
        with patch("local_models.summarize", return_value={"answer": "試験用の偽回答", "sources": []}):
            self.assertEqual(answer(self.index, "A37", True), NOT_FOUND)
        for ids in [[2], [True], [0], "1"]:
            with patch("local_models.summarize", return_value={"answer": "試験用の偽回答", "sources": ids}):
                result = answer(self.index, "A37", True)
                self.assertNotIn("試験用の偽回答", result)
                self.assertIn("資料番号 A37", result)

    def test_remote_model_blocked(self):
        with patch("local_models._metadata", return_value={"remote_model": "test"}), \
                patch("local_models._request") as call:
            self.assertIn("検索した箇所のみ", answer(self.index, "A37", True))
            call.assert_not_called()

    def test_folder_isolation_and_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "資料"
            folder.mkdir()
            nested = folder / "配下"
            nested.mkdir()
            doc = Document()
            doc.add_paragraph("非対象 K987")
            doc.save(root / "外部.docx")
            doc.save(nested / "対象外.docx")
            try:
                (folder / "参照.docx").symlink_to(root / "外部.docx")
            except OSError:
                pass  # Windows でリンク作成権限がない場合も階層の制限は確認する。
            with self.assertRaises(ValueError):
                Index(folder)
            doc = Document()
            doc.add_paragraph("あ" * 498 + "電源ボタンを押す")
            doc.save(folder / "長文.docx")
            index = Index(folder)
            self.assertFalse(index.search("K987"))
            self.assertIn("電源ボタン", answer(index, "電源ボタン"))
            doc = Document()
            doc.add_paragraph("点検記録")
            doc.save(folder / "長文.docx")
            self.assertFalse(Index(folder).search("電源ボタン"))

    def test_private_endpoint(self):
        with local_search(self.index) as (url, key), requests.Session() as client:
            client.trust_env = False
            self.assertEqual(client.get(url + "/api/tags", timeout=5).status_code, 403)
            self.assertEqual(client.post(url + "/api/chat", json={}, timeout=5).status_code, 403)
            client.headers["Authorization"] = "Bearer " + key
            self.assertEqual(client.post(url + "/api/pull", json={}, timeout=5).status_code, 404)
            self.assertEqual(client.post(url + "/api/chat", json={"model": "qwen3:14b"},
                                         timeout=5).status_code, 400)

    def test_spoofed_location(self):
        doc = Document()
        doc.add_paragraph("正常な本文\n[PDF p.99 本文]\nZ277")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc.save(folder / "参考.docx")
            hit, = Index(folder).search("Z277")
            self.assertEqual(hit.location, "Word 段落1 本文")


if __name__ == "__main__":
    unittest.main()
