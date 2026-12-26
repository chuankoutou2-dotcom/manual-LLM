"""アカウントの境界と本人の編集確認を一時フォルダーで検証する。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from docx import Document
from fastapi import HTTPException

from folder_access import Workspaces
from operations import History


class AccountFolderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.work = Workspaces(self.root, History())
        self.a, self.b = str(uuid4()), str(uuid4())
        self.home = self.work.folders.home(self.a)
        self.other = self.work.folders.home(self.b)
        doc = Document()
        doc.add_paragraph("A37 取扱説明書")
        doc.save(self.home/"例.docx")
        doc.save(self.other/"別資料.docx")

    def run_action(self, action, data, key=None):
        return self.work.request(self.a, "one", key, action, data)

    def start(self, name, mode="word"):
        return self.run_action("open", dict(names=[name], mode=mode))["key"]

    def test_name_and_path(self):
        for uid in ("", None, "../outside", self.a.upper()+"/.."):
            with self.assertRaises(ValueError):
                self.work.folders.home(uid)
        for mode in ("word", "images"):
            for path in ("別資料.docx", f"../{self.b}/別資料.docx", "outputs/../例.docx",
                         str(self.other/"別資料.docx"), "例.docx:stream"):
                with self.assertRaises(ValueError):
                    self.start(path, mode)
        self.assertEqual(self.run_action("list", {})["files"], ["例.docx"])

    def test_separate_session(self):
        key = self.start("例.docx")
        plan = self.run_action("preview", {"changes": {"1": "確認用"}}, key)
        data = {"token": plan["token"], "approve": True}
        for owner, sid in [(self.a, "two"), (self.b, "one"), (self.b, "two")]:
            with self.assertRaises(HTTPException):
                self.work.request(owner, sid, key, "approve", data)
        self.assertFalse((self.home/"outputs").exists())
        self.run_action("approve", data, key)
        output = next((self.home/"outputs").glob("*.docx"))
        assert "outputs/"+output.name in self.run_action("list", {})["files"]
        self.start("outputs/"+output.name)
        with self.assertRaises(HTTPException):
            self.run_action("document", {}, key)

    def test_invalid_images(self):
        key = self.start("例.docx")
        for image in (str(self.other/"画像"/"other.png"), "../other.png", "arbitrary"):
            with self.assertRaises(ValueError):
                self.run_action("fit", {"number": 1, "image": image}, key)

    def test_links(self):
        try:
            os.link(self.other/"別資料.docx", self.home/"link.docx")
            (self.home/"outputs").symlink_to(self.other, target_is_directory=True)
        except OSError:
            self.skipTest("リンクを作れません")
        self.assertEqual(self.work.folders.lookup(self.a).files, 1)
        with self.assertRaises(ValueError):
            self.run_action("list", {})

    def test_cache_refresh(self):
        self.assertEqual(self.work.folders.lookup(self.a).files, 1)
        (self.home/"例.docx").rename(self.home/"変更.docx")
        self.assertEqual(self.work.folders.lookup(self.a).passages[0].filename, "変更.docx")
        self.assertEqual(self.work.folders.lookup(self.b).passages[0].filename, "別資料.docx")


class DocumentRootTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.config = root / "app" / "private" / "documents.txt"
        self.config.parent.mkdir(parents=True)
        self.docs = root / "閲覧 資料"
        self.docs.mkdir()

    def load(self, override=None):
        from account_folders import configured_folders
        return configured_folders(override, self.config)

    def test_separate_root_and_restart(self):
        self.assertIsNone(self.load())
        self.config.write_text(f"{self.docs}\r\n", encoding="utf-8-sig")
        a, b = str(uuid4()), str(uuid4())
        home = self.load().home(a)
        self.assertEqual(home, self.docs / a)
        self.assertTrue((home / "画像").is_dir())
        doc = Document()
        doc.add_paragraph("E102")
        doc.save(home / "確認用.docx")
        restarted = self.load()
        self.assertEqual(restarted.lookup(a).files, 1)
        with self.assertRaisesRegex(ValueError, "検索できる資料がありません"):
            restarted.lookup(b)
        self.assertEqual(list(self.config.parent.iterdir()), [self.config])

    def test_override_is_temporary(self):
        self.config.write_text(str(self.docs), encoding="utf-8")
        other = self.docs.parent / "別の場所"
        other.mkdir()
        self.assertEqual(self.load(other).root, other)
        self.assertEqual(self.load().root, self.docs)

    def test_bad_settings_do_not_fall_back(self):
        for value in ("", "relative", f"{self.docs}\n{self.docs}", self.docs.anchor,
                      str(self.docs / "missing"), str(self.docs / ".."), str(self.config)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.config.write_text(value, encoding="utf-8")
                self.load()
        self.config.write_bytes(b"\xff\xfe")
        with self.assertRaises(ValueError):
            self.load()
        self.assertFalse((self.docs / "missing").exists())
