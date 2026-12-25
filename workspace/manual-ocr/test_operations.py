"""一時的な操作履歴で日付、閲覧範囲、記録内容を検証する。"""
from contextlib import closing, redirect_stderr
from datetime import datetime
from io import StringIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from operations import FILENAME, History, PAGE_SIZE


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.state = Path(self.enterContext(TemporaryDirectory()))
        self.history = History(self.state)

    def test_dates(self):
        self.assertEqual(self.history.read()["rows"], [])
        self.history.record("read", True, now=datetime(2025, 12, 31, 23, 59, 59))
        self.history.record("search", False, now=datetime(2026, 1, 1))
        for month in ("2025年/12月", "2026年/01月"):
            self.assertTrue((self.state / "操作履歴" / month / FILENAME).is_file())
        data = self.history.read()
        self.assertEqual(data["periods"], ["2026-01", "2025-12"])
        self.assertEqual(data["rows"], [("2026-01-01 00:00:00", "資料検索", "失敗")])
        self.assertEqual(self.history.read("2025-12")["rows"][0][1:], ("添付資料の読み取り", "成功"))

    def test_fields(self):
        with self.assertRaises(ValueError):
            self.history.record("社外秘.docx", True)
        with self.assertRaises(ValueError):
            self.history.record("chat", "秘密の会話")
        with self.assertRaises(OSError), self.history.track("approve"):
            raise OSError("秘密のパス")
        path = next(self.state.rglob(FILENAME))
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual([r[1] for r in db.execute("PRAGMA table_info(events)")],
                             ["stamp", "operation", "result"])
            self.assertNotIn("秘密", str(list(db.execute("SELECT * FROM events"))))
            self.assertEqual(self.history.read()["rows"][0][2], "失敗")
            db.execute("UPDATE events SET operation='自由記述'")
            db.commit()
        with self.assertRaises(ValueError):
            self.history.read()

    def test_pages(self):
        self.history.record("login", False)
        for _ in range(PAGE_SIZE):
            self.history.record("logout", True)
        self.assertEqual(self.history.read()["total"], PAGE_SIZE+1)
        self.assertEqual(len(self.history.read()["rows"]), PAGE_SIZE)
        self.assertEqual(self.history.read(page=2)["rows"], self.history.read(result="失敗")["rows"])

    def test_bad_inputs(self):
        for options in (dict(period="../01"), dict(period="2026-13"), dict(page=-1), dict(result="任意")):
            with self.assertRaises(ValueError):
                self.history.read(**options)

    def test_link(self):
        target = self.state / "outside"
        target.mkdir()
        try:
            self.history.root.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("リンク作成権限なし")
        with redirect_stderr(StringIO()) as warning:
            with self.history.track("approve"):
                pass
        self.assertIn("操作履歴を書き込めません", warning.getvalue())
        self.assertFalse(list(target.iterdir()))
        with self.assertRaises(ValueError):
            self.history.read()
