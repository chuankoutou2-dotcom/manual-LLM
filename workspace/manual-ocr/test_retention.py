"""Open WebUI の履歴削除範囲と、異常停止後の再試行を一時 SQLite で確認する。"""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from chat_retention import GROUP, cleanup, exclusive


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.state = Path(self.enterContext(TemporaryDirectory()))
        self.data = self.state / "data"
        self.uploads = self.data / "uploads"
        self.uploads.mkdir(parents=True)
        db = self.enterContext(closing(sqlite3.connect(self.data / "webui.db", isolation_level=None)))
        self.db = db
        db.executescript("""
            CREATE TABLE "group"(id, name);
            CREATE TABLE group_member(group_id, user_id);
            CREATE TABLE user(id, role);
            CREATE TABLE chat(id, user_id, chat);
            CREATE TABLE chat_message(chat_id, files);
            CREATE TABLE chat_file(chat_id, user_id, file_id);
            CREATE TABLE file(id, user_id, path);
            CREATE TABLE knowledge_file(file_id);
            CREATE TABLE channel_file(file_id);
            CREATE TABLE automation_run(chat_id);
            CREATE TABLE chat_view_state(chat_id);
            CREATE TABLE shared_chat(chat_id);
            CREATE TABLE feedback(user_id, meta);
            CREATE TABLE resource_tag(resource_type, resource_id);
            CREATE TABLE access_grant(resource_type, resource_id);
            CREATE TABLE comment(id, resource_type, resource_id);
            CREATE TABLE comment_reaction(comment_id);
            INSERT INTO user VALUES ('a','user'),('b','user'),('root','admin');
            INSERT INTO group_member VALUES ('g','a'),('g','root'),('other','b');
            INSERT INTO chat VALUES ('1','a','{}'),('2','b','{}'),('3','root','{}');
            INSERT INTO chat_message VALUES ('1',null),('2',null),('3',null);
            INSERT INTO shared_chat VALUES ('1'),('2');
            INSERT INTO comment VALUES ('x','chat','1'), ('y','note','1');
            INSERT INTO comment_reaction VALUES ('x'),('y');
            INSERT INTO feedback VALUES ('a','{"chat_id":"1"}'),('b','{"chat_id":"2"}');
        """)
        for table in ("folder", "knowledge", "channel", "message", "note", "note_history", "model",
                      "model_history", "artifact", "artifact_history", "canvas", "task", "task_history",
                      "automation", "memory", "calendar_event", "prompt"):
            db.execute(f"CREATE TABLE {table}(data)")
        db.execute('INSERT INTO "group" VALUES (?,?)', ("g", GROUP))

    def upload(self, owner="a", linked=True):
        fid = str(uuid4())
        path = self.uploads / (fid+"_photo.png")
        path.write_bytes(b"copy")
        self.db.execute("INSERT INTO file VALUES (?,?,?)", (fid, owner, str(path)))
        if linked:
            self.db.execute("INSERT INTO chat_file VALUES ('1','a',?)", (fid,))
        return fid, path

    def values(self, sql):
        return {row[0] for row in self.db.execute(sql)}

    def test_scoped(self):
        fid, deleted = self.upload()
        _, unrelated = self.upload(linked=False)
        _, foreign = self.upload(owner="b")
        self.assertEqual(cleanup(self.data), (1, 1))
        self.assertFalse(deleted.exists())
        self.assertTrue(unrelated.exists() and foreign.exists())
        self.assertNotIn(fid, self.values("SELECT id FROM file"))
        self.assertEqual(self.values("SELECT id FROM user"), {"a", "b", "root"})
        self.assertEqual(self.values("SELECT id FROM chat"), {"2", "3"})
        self.assertEqual(self.values("SELECT chat_id FROM chat_message"), {"2", "3"})
        self.assertEqual(self.values("SELECT chat_id FROM shared_chat"), {"2"})
        self.assertEqual(self.values("SELECT comment_id FROM comment_reaction"), {"y"})
        self.assertEqual(self.values("SELECT user_id FROM feedback"), {"b"})
        self.assertEqual(cleanup(self.data), (0, 0))

    def test_references(self):
        for sql in ("INSERT INTO knowledge_file VALUES (?)", "INSERT INTO channel_file VALUES (?)",
                    "INSERT INTO access_grant VALUES ('file', ?)", "INSERT INTO chat_file VALUES ('2','b',?)"):
            fid, _ = self.upload()
            self.db.execute(sql, (fid,))
        fid, _ = self.upload()
        self.db.execute("UPDATE chat_message SET files=? WHERE chat_id='2'", (json.dumps([{"id": fid}]),))
        fid, _ = self.upload()
        self.db.execute("INSERT INTO folder VALUES (?)", (json.dumps({"url": f"/api/v1/files/{fid}/content"}),))
        self.assertEqual(cleanup(self.data), (1, 0))
        self.assertEqual(len(list(self.uploads.iterdir())), 6)
        self.assertEqual(len(self.values("SELECT id FROM file")), 6)

    def test_no_exact_group(self):
        self.db.execute('UPDATE "group" SET name=?', (GROUP+"2",))
        self.assertEqual(cleanup(self.data), (0, 0))
        self.assertIn("1", self.values("SELECT id FROM chat"))

    def test_duplicate_group(self):
        self.db.execute('INSERT INTO "group" VALUES (?,?)', ("another", GROUP))
        with self.assertRaisesRegex(ValueError, "重複"):
            cleanup(self.data)
        self.assertIn("1", self.values("SELECT id FROM chat"))

    def test_external_path(self):
        fid, copy = self.upload()
        original = self.state / (fid+"_original.png")
        original.write_bytes(b"source")
        self.db.execute("UPDATE file SET path=?", (str(original),))
        with self.assertRaisesRegex(ValueError, "保存場所"):
            cleanup(self.data)
        self.assertEqual(original.read_bytes(), b"source")
        self.assertTrue(copy.exists())
        self.assertIn("1", self.values("SELECT id FROM chat"))

    def test_link(self):
        _, path = self.upload()
        original = self.state / "original.png"
        os.link(path, original)
        with self.assertRaisesRegex(ValueError, "リンク"):
            cleanup(self.data)
        self.assertTrue(path.exists() and original.exists())
        self.assertIn("1", self.values("SELECT id FROM chat"))

    def test_resume_failed_unlink(self):
        _, copy = self.upload()
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                cleanup(self.data)
        self.assertTrue(copy.exists())
        self.assertNotIn("1", self.values("SELECT id FROM chat"))
        cleanup(self.data)
        self.assertFalse(copy.exists())
        self.assertFalse(self.values("SELECT id FROM manual_pending_upload"))

    def test_do_not_remove_replaced_file(self):
        _, copy = self.upload()
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                cleanup(self.data)
        copy.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "変更"):
            cleanup(self.data)
        self.assertEqual(copy.read_bytes(), b"replacement")

    def test_double_launch(self):
        with exclusive(self.state):
            with self.assertRaisesRegex(RuntimeError, "起動中"):
                with exclusive(self.state):
                    self.fail("別起動を拒否できませんでした")
        with exclusive(self.state):
            self.assertTrue(self.data.exists())
