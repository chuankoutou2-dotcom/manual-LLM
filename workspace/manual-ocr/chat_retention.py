"""Open WebUI 0.14.3 専用。起動前と停止後だけ、管理者指定の履歴を整理する。"""
from contextlib import closing, contextmanager
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import stat
import sys

from operations import History

GROUP = "終了時にチャットと専用添付を削除"
VERSION = "0.14.3"
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


@contextmanager
def exclusive(state):
    """同じ保存先で別のサーバーが稼働している間は、起動前の削除もしない。"""
    _local(state / ".ui.lock")
    with (state / ".ui.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("同じ保存場所の Open WebUI が起動中です。") from exc
        yield


def _local(path):
    if (not path.is_absolute() or path.drive.startswith("\\\\") or ".." in path.parts
            or any(p.is_symlink() or p.is_junction() for p in (path, *path.parents))):
        raise ValueError("履歴保存先にはローカルの通常フォルダーを指定してください。")


def _upload_stamp(folder, file_id, path):
    # DB のパスをそのまま信用しない。Open WebUI の自動命名と保存領域だけを許可。
    _local(path)
    if (not UUID.fullmatch(file_id) or path.parent != folder or ":" in path.name
            or not (path.name.startswith(file_id + "_") or path.name == file_id
                    or path.stem == file_id)):
        raise ValueError("添付コピーの保存場所を確認できません。")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("リンクや特殊ファイルは削除できません。")
    return json.dumps([info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns])


def _attachments(db):
    # 通常送信は chat_file、インポートや一部の画像は files 配列にのみ残る。
    pairs = set(db.execute("""
        SELECT t.owner, f.file_id FROM expired t JOIN chat_file f ON f.chat_id=t.id
        WHERE f.user_id=t.owner
    """))
    for owner, raw in db.execute("""
        SELECT t.owner, m.files FROM expired t JOIN chat_message m ON m.chat_id=t.id
        WHERE m.files IS NOT NULL
        UNION ALL
        SELECT t.owner, json_extract(c.chat, '$.files') FROM expired t JOIN chat c ON c.id=t.id
    """):
        entries = json.loads(raw) if raw else None
        for item in entries if isinstance(entries, list) else ():
            if not isinstance(item, dict):
                continue
            if item.get("type") in ("file", "image") and isinstance(item.get("id"), str):
                pairs.add((owner, item["id"]))
            match = re.fullmatch(r"/api/v1/files/([^/]+)/content", str(item.get("url", "")))
            if match:
                pairs.add((owner, match[1]))
    result = {}
    for owner, file_id in pairs:
        row = db.execute("SELECT path FROM file WHERE id=? AND user_id=?", (file_id, owner)).fetchone()
        if row and row[0]:
            result[file_id] = Path(row[0])
    return result


def _forget_chats(db):
    # チャットの本文、共有スナップショット、付随するコメントと関連付けを同じ取引で消す。
    db.execute("UPDATE automation_run SET chat_id=NULL WHERE chat_id IN (SELECT id FROM expired)")
    db.execute("""DELETE FROM comment_reaction WHERE comment_id IN (
        SELECT id FROM comment WHERE resource_type='chat' AND resource_id IN (SELECT id FROM expired))""")
    for table in ("comment", "resource_tag", "access_grant"):
        db.execute(f"DELETE FROM {table} WHERE resource_type='chat' AND resource_id IN (SELECT id FROM expired)")
    db.execute("""DELETE FROM feedback WHERE EXISTS (
        SELECT 1 FROM expired t WHERE feedback.user_id=t.owner AND json_extract(feedback.meta,'$.chat_id')=t.id)""")
    for table in ("chat_view_state", "shared_chat", "chat_file", "chat_message"):
        db.execute(f"DELETE FROM {table} WHERE chat_id IN (SELECT id FROM expired)")
    db.execute("DELETE FROM chat WHERE id IN (SELECT id FROM expired)")


def _keep_referenced(db, candidates):
    # 残ったチャット、ナレッジ、共有権限、フォルダー、ノート等の参照を保護する。
    # JSON 内の URL 参照もあるため、外部キーだけで未使用と決めない。
    for table in ("chat_file", "knowledge_file", "channel_file"):
        for (fid,) in db.execute(f"SELECT file_id FROM {table}"):
            candidates.pop(fid, None)
    for (fid,) in db.execute("SELECT resource_id FROM access_grant WHERE resource_type='file'"):
        candidates.pop(fid, None)
    for table in ("chat", "chat_message", "shared_chat", "folder", "knowledge", "channel",
                  "message", "note", "note_history", "model", "model_history", "feedback", "comment",
                  "user", "artifact", "artifact_history", "canvas", "task", "task_history",
                  "automation", "memory", "calendar_event", "prompt"):
        if not candidates:
            return
        for row in db.execute(f'SELECT * FROM "{table}"'):
            for value in row:
                if isinstance(value, str):
                    for match in UUID.finditer(value):
                        candidates.pop(match[0].lower(), None)


def _drain(db, uploads):
    # DB 確定後の電源断でも次回起動前に再試行。差し替わったファイルは消さない。
    with db:
        db.execute("BEGIN IMMEDIATE")
        for fid, name, stamp in db.execute("SELECT id, name, stamp FROM manual_pending_upload").fetchall():
            path = uploads / name
            actual = _upload_stamp(uploads, fid, path)
            if actual is not None:
                if actual != stamp or db.execute("SELECT 1 FROM file WHERE id=? OR path=?", (fid, str(path))).fetchone():
                    raise ValueError("削除待ちの添付コピーが変更されました。")
                path.unlink()
            db.execute("DELETE FROM manual_pending_upload WHERE id=?", (fid,))


def cleanup(data, *, show_policy=False):
    """ログイン情報を保持。対象者なしの既存環境には書き込まない。"""
    database, uploads = data / "webui.db", data / "uploads"
    _local(database)
    if not database.exists():
        return 0, 0
    if database.stat().st_nlink != 1:
        raise ValueError("履歴データベースが共有されています。")
    with closing(sqlite3.connect(database.as_uri()+"?mode=rw", uri=True, timeout=5)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "manual_pending_upload" in tables:
            _drain(db, uploads)
        if "group" not in tables:  # 初回のデータベース準備中
            if "chat" in tables and db.execute("SELECT 1 FROM chat LIMIT 1").fetchone():
                raise ValueError("履歴の管理グループを確認できません。")
            return 0, 0
        with db:
            db.execute("BEGIN IMMEDIATE")
            groups = db.execute('SELECT id FROM "group" WHERE name=?', (GROUP,)).fetchall()
            if not groups:
                if show_policy:
                    print(f"履歴は保存されます。自動削除グループ「{GROUP}」は未設定です。", flush=True)
                return 0, 0
            if len(groups) != 1:
                raise ValueError("自動削除グループの名前が重複しています。")
            if show_policy:
                members = db.execute("""SELECT COUNT(*) FROM user WHERE role='user' AND id IN
                    (SELECT user_id FROM group_member WHERE group_id=?)""", groups[0]).fetchone()[0]
                print(f"「{GROUP}」の対象は一般ユーザー {members} 人です。", flush=True)
            db.execute("CREATE TEMP TABLE expired(id TEXT PRIMARY KEY, owner TEXT NOT NULL)")
            db.execute("""INSERT INTO expired SELECT c.id, c.user_id FROM chat c
                JOIN user u ON u.id=c.user_id WHERE u.role='user' AND u.id IN (
                  SELECT user_id FROM group_member WHERE group_id=?)""", groups[0])
            count = db.execute("SELECT COUNT(*) FROM expired").fetchone()[0]
            if not count:
                return 0, 0
            candidates = _attachments(db)
            _forget_chats(db)
            if candidates:
                _keep_referenced(db, candidates)
            if candidates:
                db.execute("""CREATE TABLE IF NOT EXISTS manual_pending_upload(
                           id TEXT PRIMARY KEY, name TEXT NOT NULL, stamp TEXT NOT NULL)""")
                for fid, path in candidates.items():
                    if db.execute("SELECT 1 FROM file WHERE path=? AND id<>?", (str(path), fid)).fetchone():
                        raise ValueError("複数の添付に同じ保存場所が登録されています。")
                    stamp = _upload_stamp(uploads, fid, path)
                    if stamp is not None:
                        db.execute("INSERT INTO manual_pending_upload VALUES (?,?,?)", (fid, path.name, stamp))
                    db.execute("DELETE FROM file WHERE id=?", (fid,))
        if candidates:
            _drain(db, uploads)
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return count, len(candidates)


def report(data):
    try:
        chats, uploads = cleanup(data, show_policy=True)
    except ValueError as exc:
        raise RuntimeError(f"履歴の整理を停止しました。{exc}") from exc
    except (OSError, sqlite3.Error) as exc:
        raise RuntimeError("履歴整理が完了していません。起動を停止します。保存先と権限、対応版を確認してください。") from exc
    print(f"自動削除　チャット {chats} 件・専用添付 {uploads} 件", flush=True)


def serve(port):
    if version("open-webui") != VERSION:
        raise RuntimeError(f"履歴管理には Open WebUI {VERSION} が必要です。")
    state = Path.cwd()
    data = state / "data"
    if Path(os.environ["DATA_DIR"]) != data:
        raise RuntimeError("Open WebUI の保存先が一致しません。")
    _local(state)
    with exclusive(state):
        history = History(state)
        with history.track("cleanup"):
            report(data)
        from browser_login import launch
        try:
            launch(port, GROUP, data / "webui.db")
        finally:
            with history.track("stop"), history.track("cleanup"):
                report(data)


if __name__ == "__main__":
    # uvicorn の停止後に再送される SIGTERM でも finally を通す。
    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    if os.name == "nt":
        signal.signal(signal.SIGBREAK, stop)
    try:
        if len(sys.argv) > 2:
            import local_models
            local_models.PORT = int(sys.argv[2])
        serve(int(sys.argv[1]))
    except KeyboardInterrupt:
        pass
    except RuntimeError as exc:
        sys.exit(str(exc))
