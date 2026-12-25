"""目次範囲、画像倍率、目標未達と承認後の保存を合成文書で検証する。"""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.shared import Inches, Pt
from lxml import etree
from PIL import Image

from word_document import PART, Review, _document
from word_images import A, WP, png
from word_pages import W, _marked, candidate, meter, pack, sections
from word_review import dispatch


def reading(count):
    return dict(start=2, end=count+1, count=count, total=count+2)


def measured(*counts):
    values = Mock(side_effect=list(map(reading, counts)))
    return patch("word_pages.meter", return_value=nullcontext(values))


class PageTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "手順.docx"
        doc = Document()
        doc.add_heading("準備", 1)
        doc.add_paragraph("冒頭")
        doc.add_heading("設定", 1)
        doc.add_paragraph().add_run("設定方法").font.size = Pt(13)
        child = doc.styles.add_style("操作手順", WD_STYLE_TYPE.PARAGRAPH)
        child.base_style = doc.styles["Heading 2"]
        doc.add_paragraph("設定", child)
        doc.add_picture(BytesIO(png(Image.new("RGB", (200, 100), "green"))), width=Inches(2))
        doc.add_heading("終了", 1)
        doc.add_paragraph("最後")
        doc.save(self.path)
        self.r = Review(self.path)
        self.raw = self.r.raw
        self.group = self.r.sections[3]
        self.headings = {s.start for s in self.r.sections.values()}

    def test_hierarchy(self):
        self.assertEqual([(s.number, s.level, s.start, s.stop) for s in self.r.sections.values()],
                         [(1, 1, 0, 2), (3, 1, 2, 6), (5, 2, 4, 6), (7, 1, 6, 9)])
        root = _document(self.raw)
        props = root.find(W+"body")[4].find(W+"pPr")
        etree.SubElement(props, W+"outlineLvl", {W+"val": "9"})
        self.assertNotIn(5, sections(pack(self.raw, root)))

    def test_direct_outline_and_toc(self):
        root = _document(self.raw)
        body = root.find(W+"body")
        etree.SubElement(body[1], W+"pPr").append(etree.Element(W+"outlineLvl", {W+"val": "2"}))
        body[0].find(f"{W}pPr/{W}pStyle").set(W+"val", "TOC1")
        entries = sections(pack(self.raw, root))
        self.assertNotIn(1, entries)
        self.assertEqual(entries[2].level, 3)
        self.assertEqual(entries[2].stop, 2)

    def test_range_and_content(self):
        data, info = candidate(self.raw, self.group, self.headings, (240, 0, 0, 80))
        self.assertEqual((info["images"], info["paragraphs"]), (1, 2))
        before, after = (_document(d).find(W+"body") for d in (self.raw, data))
        for i in (0, 1, 2, 4, 6, 7, 8):
            self.assertEqual(etree.tostring(before[i]), etree.tostring(after[i]))
        self.assertEqual([n.text for n in before.iter(W+"t")], [n.text for n in after.iter(W+"t")])
        self.assertEqual(next(after[3].iter(W+"sz")).get(W+"val"), "26")
        self.assertEqual(next(after[3].iter(W+"spacing")).get(W+"line"), "240")
        for tag in (WP+"extent", A+"ext"):
            size = next(after[5].iter(tag))
            self.assertEqual((int(size.get("cx")), int(size.get("cy"))), (1463040, 731520))
        with ZipFile(BytesIO(self.raw)) as src, ZipFile(BytesIO(data)) as dst:
            self.assertEqual(dst.namelist(), src.namelist())
            for name in src.namelist():
                if name != PART:
                    self.assertEqual(dst.read(name), src.read(name))
        self.assertNotIn(b"bookmarkStart", etree.tostring(after))

    def test_enlarge_and_limit(self):
        data, info = candidate(self.raw, self.group, self.headings, (336, 80, 280, 105))
        self.assertEqual(info["images"], 1)
        self.assertEqual(Document(BytesIO(data)).inline_shapes[0].width, Inches(2.1))
        root = _document(self.raw)
        next(root.iter(WP+"extent")).set("cx", str(Inches(6)))
        _, info = candidate(pack(self.raw, root), self.group, self.headings, (480, 240, 480, 115))
        self.assertEqual(info["images"], 0)

    def test_external_reference(self):
        root = _document(self.raw)
        etree.SubElement(root.find(W+"body")[3], W+"fldSimple", {W+"instr": ' INCLUDEPICTURE "example" '})
        with self.assertRaisesRegex(ValueError, "外部データ"):
            with meter(pack(self.raw, root), self.group):
                self.fail("外部参照を含む文書で計測を開始")

    def test_markers_and_invalid_measurement(self):
        data, names = _marked(self.raw, self.group)
        body = _document(data).find(W+"body")
        self.assertEqual(body[2][1].get(W+"name"), names[0])
        self.assertEqual(body[5][-2].get(W+"name"), names[1])
        files = []

        def invalid(path, marks):
            files.append(path)
            self.assertTrue(path.exists())
            self.assertNotEqual(path, self.path)
            return 2, 1, 10
        with patch("word_pages._libreoffice", invalid), patch("word_pages._word", return_value=nullcontext(invalid)):
            with self.assertRaisesRegex(ValueError, "計測"):
                self.r.pages(3)
        self.assertFalse(files[0].exists())

    def test_no_save_when_unreachable_or_invalid(self):
        with measured(*([2] * 12)):
            for n, target in [(3, 1), (3, 2), (True, 2), (4, 2), (3, True), (3, 1.5), (3, 0), (3, -1)]:
                with self.assertRaises(ValueError):
                    dispatch(self.r, False, "/paginate", {"number": n, "target": target})
        self.assertIsNone(self.r.pending)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_target_between_presets(self):
        with measured(6, 5, 3, 4):
            plan = self.r.pages(3, target=4)
        self.assertEqual(plan["layout"]["after"]["count"], 4)
        self.assertEqual(plan["layout"]["line"], 1.05)

    def test_approval_only_for_measured_copy(self):
        with measured(1, 2):
            plan = dispatch(self.r, False, "/paginate", {"number": 3, "target": 2})
        data = self.r.pending.layout
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        with self.assertRaises(ValueError):
            dispatch(self.r, False, "/approve", {"token": plan["token"], "target": 4, "approve": True})
        result = self.r.finish(plan["token"], True)
        self.assertEqual(self.path.read_bytes(), self.raw)
        self.assertEqual(Path(result["output"]).read_bytes(), data)
        self.assertEqual(Path(result["backup"]).read_bytes(), self.raw)
        with self.assertRaises(ValueError):
            self.r.finish(plan["token"], True)

    def test_cancel_and_changed_original(self):
        with measured(2, 1):
            plan = self.r.pages(3, target=1)
        self.r.finish(plan["token"], False)
        with self.assertRaises(ValueError):
            self.r.finish(plan["token"], True)
        with measured(2, 1):
            plan = self.r.pages(3, target=1)
        self.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "原本"):
            self.r.finish(plan["token"], True)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_first_setting_skips_target(self):
        with measured(5, 2, 3):
            plan = self.r.pages(3, target=3)
        self.assertEqual(plan["layout"]["after"]["count"], 3)
        self.assertEqual(plan["layout"]["percent"], 100)

    def test_word_automation_opens_read_only_and_quits(self):
        import sys
        from word_pages import _word
        client = Mock()
        com = Mock()
        com.com_error = RuntimeError
        app = client.DispatchEx.return_value
        doc = app.Documents.Open.return_value
        doc.Bookmarks.Item.return_value.Range.Information.side_effect = [3, 4]
        doc.ComputeStatistics.return_value = 6
        with patch.dict(sys.modules, {"pythoncom": com, "win32com.client": client}):
            with _word() as read:
                self.assertEqual(read(Path("measure.docx"), ["Start", "End"]), (3, 4, 6))
        client.DispatchEx.assert_called_once_with("Word.Application")
        self.assertEqual(app.AutomationSecurity, 3)
        self.assertTrue(app.Documents.Open.call_args.kwargs["ReadOnly"])
        self.assertFalse(app.Documents.Open.call_args.kwargs["AddToRecentFiles"])
        doc.Repaginate.assert_called_once()
        doc.Close.assert_called_once_with(0)
        app.Quit.assert_called_once_with(0)
        com.CoUninitialize.assert_called_once()
