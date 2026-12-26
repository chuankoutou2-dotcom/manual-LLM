"""実フォルダーには触れず、合成した Word を使って確認する。"""
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from docx import Document
from fastapi import HTTPException

from folder_access import Workspaces
from library import store, bridge
from library.routes import Manager
import manual_search
from operations import History


def sample(text):
    document = Document()
    document.add_paragraph(text)
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


class LibraryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.work = Workspaces(root, History())
        self.uid = str(uuid4())
        self.home = self.work.folders.home(self.uid)
        self.name = "操作 手順.docx"
        self.path = self.home / self.name
        self.a, self.b = sample("E102"), sample("Z777")
        self.manager = Manager(self.work)
        self.enterContext(patch.object(bridge, "call", store.execute))

    def request(self, phase, op="add", raw=None, role="saved", session="s", uid=None, **extra):
        meta = dict(name=self.name, op=op, source=self.name if raw else "", **extra)
        return self.manager.operation(uid or self.uid, session, role, phase, meta, raw or b"")

    def commit(self, op, raw=None, **kwargs):
        plan = self.request("preview", op, raw, **kwargs)
        return self.request("approve", op, raw, approve=True, token=plan["token"], **kwargs)

    def test_versions(self):
        self.commit("add", self.a)
        self.commit("update", self.b)
        self.assertEqual(self.path.read_bytes(), self.b)
        self.assertFalse(self.request("list")["versions"])
        entry, = self.request("list", role="admin")["versions"]
        self.commit("remove", role="admin")
        self.assertFalse(self.path.exists())
        self.commit("restore", role="admin", version=entry["version"])
        self.assertEqual(self.path.read_bytes(), self.a)
        self.assertEqual(len(self.request("list", role="admin")["versions"]), 2)

    def test_permission(self):
        for role, op in (("temporary", "add"), ("temporary", "update"), ("saved", "remove"),
                         ("saved", "restore"), ("pending", "add")):
            with self.subTest(role=role, op=op), self.assertRaises(HTTPException):
                self.request("preview", op, self.a, role)
        self.assertFalse(self.path.exists())

    def test_approval(self):
        plan = self.request("preview", raw=self.a)
        args = dict(token=plan["token"], approve=True)
        self.assertFalse(self.path.exists())
        for other in (dict(session="another"), dict(uid=str(uuid4()))):
            with self.assertRaises(HTTPException):
                self.request("approve", raw=self.a, **args, **other)
        with self.assertRaises(ValueError):
            self.request("approve", raw=self.b, **args)
        with self.assertRaises(HTTPException):
            self.request("approve", raw=self.a, **args)
        self.assertFalse(self.path.exists())
        for mode in ("cancel", "expired"):
            plan = self.request("preview", raw=self.a)
            if mode == "cancel":
                self.request("cancel")
            with patch("library.routes.time.monotonic", return_value=float("inf")), self.assertRaises(HTTPException):
                self.request("approve", raw=self.a, token=plan["token"], approve=True)

    def test_external_change(self):
        self.path.write_bytes(self.a)
        plan = self.request("preview", "update", self.b)
        self.path.write_bytes(b"external")
        with self.assertRaises(ValueError):
            self.request("approve", "update", self.b, token=plan["token"], approve=True)
        self.assertEqual(self.path.read_bytes(), b"external")

    def test_names_and_links(self):
        for name in ["../file.docx", "a:b.docx", "bad\\a.docx", ".hidden.docx", "nul.pdf", "a.docm"]:
            with self.assertRaises(ValueError):
                store.execute(self.home, "admin", "add", name=name, raw=self.a)
        with self.assertRaises(ValueError):
            self.commit("add", b"broken")
        self.path.write_bytes(self.a)
        os.link(self.path, self.home / "copy.docx")
        with self.assertRaises(ValueError):
            self.commit("update", self.b)

    def test_incremental(self):
        self.path.write_bytes(self.a)
        (self.home / "同じ.docx").write_bytes(self.a)
        with patch("manual_search.passages", wraps=manual_search.passages) as read:
            self.work.folders.lookup(self.uid)
            self.assertEqual(read.call_count, 2)
            self.commit("update", self.b)
            self.assertTrue(self.work.folders.lookup(self.uid).search("Z777"))
            self.assertEqual(read.call_count, 3)
            self.commit("remove", role="admin")
            self.assertFalse(self.work.folders.lookup(self.uid).search("Z777"))
            self.assertEqual(read.call_count, 3)

    def test_restore_conflict(self):
        self.commit("add", self.a)
        self.commit("update", self.b)
        version = self.request("list", role="admin")["versions"][0]["version"]
        plan = self.request("preview", "restore", role="admin", version=version)
        (self.home / store.ARCHIVE / version / self.name).write_bytes(self.b)
        with self.assertRaises(ValueError):
            self.request("approve", "restore", role="admin", version=version, token=plan["token"], approve=True)
        self.assertEqual(self.path.read_bytes(), self.b)

    def test_role_change(self):
        plan = self.request("preview", raw=self.a)
        with self.assertRaises(HTTPException):
            self.request("approve", raw=self.a, role="temporary", token=plan["token"], approve=True)
        self.assertFalse(self.path.exists())

    def test_conflicting_case(self):
        self.path.write_bytes(self.a)
        with self.assertRaises(ValueError):
            store.execute(self.home, "saved", "add", name=self.name.upper(), raw=self.b)

    def test_other_formats(self):
        from test_reader import sample_image, sample_pdf
        from test_search import sample_slides
        image = sample_image()
        for name, content in (("原稿.pptx", sample_slides(image)), ("資料.pdf", sample_pdf(image))):
            plan = store.execute(self.home, "saved", "add", name=name, raw=content)
            store.execute(self.home, "saved", "add", name=name, raw=content, expected=plan)
            self.assertEqual((self.home / name).read_bytes(), content)
