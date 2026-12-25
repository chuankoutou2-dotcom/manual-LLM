"""起動時とアカウント変更時のブラウザ登録を一時 DB で検査する。"""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from browser_login import reset_browsers


class BrowserLoginTests(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "webui.db"
        self.db = self.enterContext(closing(sqlite3.connect(path, isolation_level=None)))
        self.db.executescript("""
            CREATE TABLE user(id, role);
            CREATE TABLE "group"(id, name);
            CREATE TABLE group_member(group_id, user_id);
            CREATE TABLE auth_session(id, user_id, data);
            INSERT INTO user VALUES('a','user'), ('b','admin');
            INSERT INTO "group" VALUES('g','original'), ('h','other');
            INSERT INTO group_member VALUES('g','a'), ('h','a');
            INSERT INTO auth_session VALUES
              (1,'a','{"type":"manual_device","group_id":"g"}'),
              (2,'a','{"type":"browser"}'), (3,'b','{"type":"browser"}'),
              (4,'a','{"name":"API client"}');
        """)
        reset_browsers(path)
        reset_browsers(path)

    def ids(self):
        return [r[0] for r in self.db.execute("SELECT id FROM auth_session ORDER BY id")]

    def test_start(self):
        self.assertEqual(self.ids(), [1, 4])
        self.db.execute("DELETE FROM group_member WHERE group_id='h'")
        self.assertEqual(self.ids(), [1, 4])

    def check_revoked(self, sql):
        self.db.execute("""INSERT INTO auth_session VALUES
            (5,'a','{"type":"browser"}'), (6,'b','{"type":"browser"}')""")
        self.db.execute(sql)
        self.assertEqual(self.ids(), [4, 6])

    def test_promotion(self):
        self.check_revoked("UPDATE user SET role='admin' WHERE id='a'")

    def test_group_rename(self):
        self.check_revoked("""UPDATE "group" SET name='renamed' WHERE id='g'""")

    def test_membership_removed(self):
        self.check_revoked("DELETE FROM group_member WHERE group_id='g'")
