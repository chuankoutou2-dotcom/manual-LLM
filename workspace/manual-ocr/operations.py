"""操作履歴。入力本文・任意の文字列・対象の識別子は保存しない。"""
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
import re
import sqlite3
import stat
import sys

STATE = Path(__file__).resolve().parent / "private" / "ui"
FILENAME = "操作履歴.sqlite3"
PAGE_SIZE = 50
OPERATIONS = {
    "library_add": "資料追加", "library_update": "資料更新",
    "library_remove": "資料退避", "library_restore": "資料復元",
    "start": "アプリ起動", "stop": "アプリ終了", "cleanup": "自動削除の確認・整理",
    "login": "ログイン", "logout": "ログアウト", "password": "パスワード変更",
    "account": "アカウント作成", "group": "グループ設定",
    "auto": "自動ログイン", "enable": "自動ログイン登録", "disable": "自動ログイン解除",
    "web": "Web 検索", "web_cancel": "Web 検索の取消",
    "chat": "チャット作成", "remove": "チャット削除", "message": "チャット送信受付",
    "upload": "添付受付", "read": "添付資料の読み取り", "search": "資料検索",
    "document": "Word 文書を開く", "preview": "Word 変更案の確認", "cancel": "Word 変更の取消",
    "approve": "Word 別名保存", "replace": "Word 画像差し替え・保存", "layout": "Word ページ調整・保存",
    "measure": "ページ数の計測", "paginate": "ページ調整案の作成", "ocr": "画像の文字認識",
    "ask": "画像への質問", "suggest": "文章の修正案作成", "scan": "使用画像の照合",
    "plan": "画像整理案の確認", "discard": "画像整理の取消", "commit": "画像整理",
    "move": "画像の退避", "restore": "画像の復元", "delete": "バックアップ画像の完全削除",
}
RESULTS = ("成功", "失敗")


def check_path(path):
    if (not path.is_absolute() or path.drive.startswith("\\\\") or ".." in path.parts
            or any(p.is_symlink() or p.is_junction() for p in (path, *path.parents))):
        raise ValueError("操作履歴の保存先が不正です。")
    for suffix in ("", "-journal", "-wal", "-shm"):
        try:
            info = path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("操作履歴の保存先を確認してください。")


class History:
    def __init__(self, state=None):
        # ライブラリとして利用する場合や自動試験では実際の履歴に書き込まない。
        self.root = state / "操作履歴" if state is not None else None

    def path(self, period):
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", period):
            raise ValueError("年月を確認してください。")
        path = self.root / (period[:4]+"年") / (period[5:]+"月") / FILENAME
        check_path(path)
        return path

    def record(self, event, success, *, now=None):
        if self.root is None or event is None:
            return
        if event not in OPERATIONS or type(success) is not bool:
            raise ValueError("未定義の操作または結果です。")
        try:
            now = now or datetime.now()
            path = self.path(now.strftime("%Y-%m"))
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with closing(sqlite3.connect(path, timeout=2)) as db, db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("CREATE TABLE IF NOT EXISTS events(stamp TEXT, operation TEXT, result TEXT)")
                db.execute("INSERT INTO events VALUES(?,?,?)", (
                    now.isoformat(" ", timespec="seconds"), event, "成功" if success else "失敗"))
        except (OSError, ValueError, sqlite3.Error):
            # 文書保存や履歴削除の成否を変えない。パスや例外の中身も出力しない。
            print("操作履歴を書き込めません。保存先の権限と空き容量を確認してください。", file=sys.stderr)

    @contextmanager
    def track(self, event):
        try:
            yield
        except Exception:
            self.record(event, False)
            raise
        else:
            self.record(event, True)

    def periods(self):
        if not self.root.exists():
            return []
        check_path(self.root / FILENAME)
        found = []
        for year in self.root.iterdir():
            if not re.fullmatch(r"[0-9]{4}年", year.name) or not year.is_dir():
                continue
            check_path(year / FILENAME)
            for month in year.iterdir():
                if re.fullmatch(r"(0[1-9]|1[0-2])月", month.name):
                    period = year.name[:4] + "-" + month.name[:2]
                    if self.path(period).is_file():
                        found.append(period)
        return sorted(found, reverse=True)

    def read(self, period="", result="", page=1):
        if result not in ("", *RESULTS) or type(page) is not int or not 1 <= page <= 1000000:
            raise ValueError("表示条件を確認してください。")
        periods = self.periods()
        if not period and periods:
            period = periods[0]
        if period and period not in periods:
            raise ValueError("指定した月の履歴が見つかりません。")
        output = dict(periods=periods, period=period, page=page, total=0, size=PAGE_SIZE, rows=[])
        if not period:
            return output
        path = self.path(period)
        where, args = ("WHERE result=?", (result,)) if result else ("", ())
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            output["total"] = db.execute("SELECT count(*) FROM events "+where, args).fetchone()[0]
            rows = db.execute("SELECT stamp, operation, result FROM events "+where+
                              " ORDER BY rowid DESC LIMIT ? OFFSET ?", (*args, PAGE_SIZE, (page-1)*PAGE_SIZE))
            for stamp, event, outcome in rows:
                if (not isinstance(stamp, str) or len(stamp) != 19 or not stamp.startswith(period+"-")
                        or datetime.fromisoformat(stamp).isoformat(" ") != stamp
                        or event not in OPERATIONS or outcome not in RESULTS):
                    raise ValueError("操作履歴の形式が不正です。")
                output["rows"].append((stamp, OPERATIONS[event], outcome))
        return output


# URL、クエリ、ヘッダー、送受信の本文は保存しない。対応する定数のみ記録する。
POSTS = {
    "/api/v1/auths/signin": "login", "/api/v1/auths/signout": "logout",
    "/api/v1/auths/update/password": "password", "/api/v1/auths/add": "account",
    "/api/v1/auths/signup": "account", "/api/v1/groups/create": "group",
    "/manual/enable": "enable", "/manual/disable": "disable",
    "/api/v1/chats/new": "chat", "/api/v1/files/": "upload",
    "/api/chat/completions": "message", "/api/v1/chat/completions": "message",
}


class OperationMiddleware:
    def __init__(self, app, history):
        self.app = app
        self.history = history

    async def __call__(self, scope, receive, send):
        from starlette.concurrency import run_in_threadpool

        path, method = scope.get("path", ""), scope.get("method")
        event = None
        if method == "POST":
            event = POSTS.get(path)
            if re.fullmatch(r"/api/v1/groups/id/[^/]+/(update|users/(add|remove))", path):
                event = "group"
        elif method == "DELETE" and re.fullmatch(r"/api/v1/chats/[^/]*", path):
            event = "remove"
        if not event:
            return await self.app(scope, receive, send)

        async def record_response(message):
            if message["type"] == "http.response.start":
                await run_in_threadpool(self.history.record, event, 200 <= message["status"] < 300)
            await send(message)

        await self.app(scope, receive, record_response)
