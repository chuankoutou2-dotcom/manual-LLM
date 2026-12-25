"""退避・復元・完全削除はテスト専用の一時フォルダーに限定して試験する。"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from docx import Document
from PIL import Image

from image_folder import ImageFolder, BACKUP
from word_images import png, RELS


def picture(color):
    return png(Image.new("RGB", (128, 96), color))


def document(path, data, header=False):
    doc = Document()
    if header:
        doc.sections[0].header.paragraphs[0].add_run().add_picture(BytesIO(data))
    else:
        doc.add_picture(BytesIO(data))
    doc.save(path)


class FolderTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.doc = root / "手順書.docx"
        self.folder = root / "画像"
        self.folder.mkdir()
        self.backup = self.folder / BACKUP
        self.used = self.folder / "別名.png"
        self.used.write_bytes(picture("navy"))
        self.other = self.folder / "候補.png"
        self.other.write_bytes(picture("red"))
        document(self.doc, self.used.read_bytes())
        self.app = ImageFolder([self.doc], self.folder)

    def key(self, name="候補.png"):
        return next(k for k, row in self.app.entries.items() if row.path.name == name)

    def move(self):
        self.app.scan()
        plan = self.app.preview("move", [self.key()])
        self.assertFalse(self.backup.exists())
        self.assertTrue(self.app.finish(plan["token"], True, "")["done"])
        self.assertFalse(self.other.exists())
        self.assertEqual((self.backup / self.other.name).read_bytes(), picture("red"))

    def test_move_restore(self):
        original = self.doc.read_bytes()
        self.move()
        self.app.scan()
        plan = self.app.preview("restore", [self.key()])
        self.app.finish(plan["token"], True, "")
        self.assertEqual(self.other.read_bytes(), picture("red"))
        self.assertEqual(self.doc.read_bytes(), original)
        self.assertEqual(self.used.read_bytes(), picture("navy"))
        with self.assertRaises(ValueError):
            self.app.finish(plan["token"], True, "")

    def test_delete_backup_only(self):
        self.app.scan()
        with self.assertRaises(ValueError):
            self.app.preview("delete", [self.key()])
        self.move()
        self.app.scan()
        file = self.backup / self.other.name
        for phrase in ("", "削除"):
            plan = self.app.preview("delete", [self.key()])
            with self.assertRaises(ValueError):
                self.app.finish(plan["token"], True, phrase)
            self.assertTrue(file.exists())
        plan = self.app.preview("delete", [self.key()])
        self.assertFalse(self.app.finish(plan["token"], False, "完全削除")["done"])
        self.assertTrue(file.exists())
        plan = self.app.preview("delete", [self.key()])
        self.app.finish(plan["token"], True, "完全削除")
        self.assertFalse(file.exists())
        self.assertTrue(self.backup.is_dir())
        self.assertTrue(self.used.exists())

    def test_recheck_doc(self):
        self.move()
        self.app.scan()
        plan = self.app.preview("delete", [self.key()])
        document(self.doc, picture("red"), header=True)
        with self.assertRaises(ValueError):
            self.app.finish(plan["token"], True, "完全削除")
        self.app.scan()
        with self.assertRaises(ValueError):
            self.app.preview("delete", [self.key()])
        self.assertTrue((self.backup / self.other.name).is_file())

    def test_unapproved_or_changed(self):
        extra = self.folder / "候補2.png"
        extra.write_bytes(picture("green"))
        self.app.scan()
        ids = [self.key(), self.key(extra.name)]
        for bad in ([self.key("別名.png")], ids + [ids[0]], ["../候補.png"], []):
            with self.assertRaises(ValueError):
                self.app.preview("move", bad)
        plan = self.app.preview("move", ids)
        extra.write_bytes(picture("blue"))
        with self.assertRaises(ValueError):
            self.app.finish(plan["token"], True, "")
        self.assertFalse(self.backup.exists())
        self.assertTrue(self.other.exists())

    def test_conflict(self):
        self.move()
        self.other.write_bytes(picture("green"))
        self.app.scan()
        for key, row in self.app.entries.items():
            if row.path.name == self.other.name:
                with self.assertRaisesRegex(ValueError, "上書き"):
                    self.app.preview("restore" if row.backup else "move", [key])
        self.assertEqual(self.other.read_bytes(), picture("green"))

    def test_multiple_and_similar(self):
        other = self.doc.with_name("補足.docx")
        document(other, self.other.read_bytes(), header=True)
        self.app = ImageFolder([self.doc, other], self.folder)
        (self.folder / "類似.png").write_bytes(picture((255, 2, 2)))
        (self.folder / "破損.jpg").write_bytes(b"no image")
        (self.folder / "サブ").mkdir()
        (self.folder / "サブ" / "内部.png").write_bytes(picture("lime"))
        (self.folder / "メモ.txt").write_text("保持")
        items = self.app.scan()["items"]
        self.assertEqual({r["name"]:r["status"] for r in items},
                         {"別名.png":"used", "候補.png":"used", "類似.png":"unknown", "破損.jpg":"unknown"})
        for row in items:
            with self.assertRaises(ValueError):
                self.app.preview("move", [row["id"]])

    def test_links(self):
        link = self.folder / "リンク.png"
        try:
            link.symlink_to(self.other)
        except OSError:
            self.skipTest("リンク作成権限なし")
        self.app.scan()
        with self.assertRaises(ValueError):
            self.app.preview("move", [self.key(link.name)])
        plan = self.app.preview("move", [self.key()])
        self.backup.symlink_to(self.doc.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.app.finish(plan["token"], True, "")
        self.assertTrue(self.other.exists())

    def test_external(self):
        buf = BytesIO()
        with ZipFile(self.doc) as src, ZipFile(buf, "w") as dest:
            for name in src.namelist():
                data = src.read(name)
                if name == RELS:
                    data = data.replace(b'Target="media/image1.png"',
                                        b'TargetMode="External" Target="https://example.invalid/a.jpg"')
                dest.writestr(name, data)
        self.doc.write_bytes(buf.getvalue())
        self.assertTrue(self.app.scan()["warnings"])
        with self.assertRaises(ValueError):
            self.app.preview("move", [self.key()])

    def test_transparent_padding_and_reencoded(self):
        frame = Image.new("RGBA", (180, 160))
        with Image.open(self.used) as source:
            frame.paste(source, (26, 32))
        document(self.doc, png(frame))
        self.app.scan()
        self.assertEqual(self.app.entries[self.key(self.used.name)].status, "used")
        self.assertEqual(self.app.entries[self.key()].status, "candidate")

    def test_multiple_and_rescan(self):
        extra = self.folder / "候補2.png"
        extra.write_bytes(picture("green"))
        self.app.scan()
        ids = [self.key(), self.key(extra.name)]
        plan = self.app.preview("move", ids)
        self.app.scan()
        with self.assertRaises(ValueError):
            self.app.finish(plan["token"], True, "")
        self.assertFalse(self.backup.exists())
        for action in ["move", "restore"]:
            plan = self.app.preview(action, [self.key(), self.key(extra.name)])
            result = self.app.finish(plan["token"], True, "")
            self.assertEqual(set(result["names"]), {extra.name, self.other.name})
            self.app.scan()
        self.assertEqual(extra.read_bytes(), picture("green"))
        self.assertEqual(self.other.read_bytes(), picture("red"))

    def test_api_boundaries(self):
        import requests
        from image_folder import folder_server
        with folder_server([self.doc], self.folder) as url, requests.Session() as client:
            client.trust_env = False
            base, key = url.split("/#")
            client.headers.update({"Origin": base, "Authorization": "Bearer " + key})

            def post(route, data, status, headers=None):
                result = client.post(base + route, json=data, headers=headers, timeout=10)
                self.assertEqual(result.status_code, status)
                return result.json()

            post("/scan", {}, 403, {"Authorization": None})
            post("/scan", {"folder": "/"}, 422)
            state = post("/scan", {}, 200)
            ids = [item["id"] for item in state["items"] if item["status"] == "candidate"]
            plan = post("/plan", {"action": "move", "ids": ids}, 200)
            commit = {"token": plan["token"], "approve": True, "phrase": ""}
            post("/commit", commit, 403, {"Origin":"https://example.invalid"})
            post("/commit", {**commit, "action": "delete"}, 422)
            post("/commit", {**commit, "ids": ["../x"]}, 422)
            post("/cancel", {"token":plan["token"]}, 200)
            post("/commit", commit, 422)
            self.assertTrue(self.other.exists())
            self.assertFalse(self.backup.exists())
