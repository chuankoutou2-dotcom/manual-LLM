"""承認した検索語だけを、起動時に指定済みの単一の HTTPS 接続先へ送る。"""
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException as HTTPError
import json
import re
import secrets
from threading import Lock
import time
import unicodedata
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, HTTPException, Request

LIMIT = 512 * 1024
SECONDS = 120


def endpoint(value):
    # 設定は管理されたローカルファイルからのみ。接続確認や DNS 問い合わせは行わない。
    if (not isinstance(value, str) or len(value) > 512 or not re.fullmatch(
            r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?/[a-zA-Z0-9._~/-]*", value)):
        raise ValueError("Web 検索用の HTTPS 接続先を確認してください。")
    parts = urlsplit(value)
    if (parts.port == 0 or ".." in parts.path.split("/") or not all(
            re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
            for label in parts.hostname.split("."))):
        raise ValueError("Web 検索用の接続先が不正です。")
    return value


def load_endpoint(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2048:
            raise ValueError
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict) or set(config) != {"endpoint"}:
            raise ValueError
        return endpoint(config["endpoint"])
    except (ValueError, OSError, RecursionError):
        raise ValueError("Web 検索を有効にできません。会社の許可済み接続先の設定を確認してください。") from None


def search(url, query):
    # 新規接続1回。環境のプロキシ、Cookie、自動転送、再試行、結果ページの取得を使わない。
    target = urlsplit(endpoint(url))
    connection = HTTPSConnection(target.hostname, target.port, timeout=7)
    try:
        connection.request("POST", target.path, urlencode({"q": query, "format": "json"}),
                           {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError
        payload = json.loads(raw.decode("utf-8"))
    finally:
        connection.close()
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError
    rows = []
    for row in payload["results"]:
        if not isinstance(row, dict):
            continue
        title, link, description = (row.get(key, "") for key in ("title", "url", "content"))
        if (isinstance(title, str) and title.strip() and isinstance(link, str)
                and link.startswith(("https://", "http://")) and isinstance(description, str)):
            rows.append({"title": title[:200], "url": link[:500], "content": description[:600]})
        if len(rows) >= 10:
            break
    return rows


class Approvals:
    def __init__(self, url, history):
        self.url = endpoint(url) if url else ""
        self.history = history
        self.pending = {}
        self.lock = Lock()

    def handle(self, session, step, body):
        if not self.url:
            raise HTTPException(403, "会社が許可した接続先が設定されていません。")
        if not isinstance(body, dict) or not session:
            raise HTTPException(400, "要求を確認してください。")
        query = body.get("query")
        if step != "cancel":
            if (not isinstance(query, str) or not 1 <= len(query) <= 300 or query != query.strip()
                    or any(unicodedata.category(c).startswith("C") or c in "\u2028\u2029" for c in query)):
                raise HTTPException(400, "検索語を改行なしで1〜300文字で入力してください。")
            digest = sha256(query.encode()).digest()

        with self.lock:
            now = time.monotonic()
            self.pending = {sid: item for sid, item in self.pending.items() if item[0] > now}
            if step == "prepare" and set(body) == {"query"}:
                token = secrets.token_urlsafe(32)
                self.pending[session] = (now + SECONDS, token, digest)
                return {"token": token, "query": query, "destination": self.url, "seconds": SECONDS}
            item = self.pending.get(session)
            if not item or body.get("token") != item[1]:
                raise HTTPException(409, "この確認は無効です。もう一度確認してください。")
            del self.pending[session]  # 通信に失敗した場合も再利用不可
        if step == "cancel" and set(body) == {"token"}:
            self.history.record("web_cancel", True)
            return {"cancelled": True}
        if (step != "approve" or set(body) != {"token", "query", "approve"}
                or body.get("approve") is not True or item[2] != digest):
            raise HTTPException(409, "検索条件をもう一度確認してください。")
        try:
            with self.history.track("web"):
                return {"results": search(self.url, query)}
        except (ValueError, OSError, HTTPError, RecursionError, OverflowError):
            raise HTTPException(502, "検索できませんでした。再試行には改めて承認が必要です。") from None


def add_routes(router, approvals, authenticate):
    @router.post("/web/{step}")
    def web(step: str, body: dict, request: Request, user=Depends(authenticate)):
        if user.role not in ("user", "admin"):
            raise HTTPException(403, "ログインしてください。")
        return approvals.handle(request.state.claims.get("sid"), step, body)
