"""同一 PC の Open WebUI で、本人・セッション・操作内容に結び付けて承認する。"""
import json
import re
import secrets
import time
from urllib.parse import unquote

from fastapi import Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from library import bridge
from library.store import ARCHIVE, LIMITS, VERSION, suffix
from word_document import _local


class Manager:
    def __init__(self, work):
        self.work = work
        self.pending = {}

    def operation(self, owner, session, role, phase, meta, raw):
        if not session or role not in ("admin", "saved", "temporary"):
            raise HTTPException(403)
        with self.work.lock:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
            key = (owner, session)
            home = self.work.folders.home(owner)
            _local(home / ARCHIVE)
            if phase == "list":
                return bridge.call(home, role, "list")
            pending = self.pending.pop(key, None)
            if phase == "cancel":
                return {"cancelled": True}
            op = meta.get("op")
            if (op not in ("add", "update", "restore", "remove") or role == "temporary"
                    or (role != "admin" and op in ("restore", "remove"))):
                raise HTTPException(403, "この操作を行う権限がありません。")
            name = meta.get("name")
            ext = suffix(name)
            _local(home / name)
            version = meta.get("version", "")
            if (not isinstance(version, str) or (op == "restore" and not re.fullmatch(VERSION, version))
                    or (op != "restore" and version)):
                raise ValueError("復元する版を選んでください。")
            if op == "restore":
                _local(home / ARCHIVE / version / name)
            source = meta.get("source", "")
            modified = meta.get("modified", 0)
            if op in ("add", "update"):
                if (suffix(source) != ext or (op == "add" and name != source)
                        or type(modified) is not int or not 0 <= modified <= 8640000000000000):
                    raise ValueError("同じ形式のファイルを選んでください。")
            elif source or raw or modified:
                raise ValueError("一覧を更新してください。")
            options = dict(name=name, raw=raw, version=version, modified=modified)
            if phase == "preview":
                plan = bridge.call(home, role, op, **options)
                token = secrets.token_urlsafe(32)
                self.pending[key] = (now + 300, token, role, source, plan)
                # ファイル本体や内容のハッシュはブラウザーに返さない。
                def public(info):
                    return {k: v for k, v in info.items() if k != "digest"} if info else None
                return {"token": token, "old": public(plan["old"]), "new": public(plan["new"])}
            if (phase != "approve" or meta.get("approve") is not True or not pending
                    or pending[1:4] != (meta.get("token"), role, source)):
                raise HTTPException(409, "承認期限または権限を確認して、もう一度内容を確認してください。")
            with self.work.history.track("library_" + op):
                return bridge.call(home, role, op, expected=pending[4], **options)


def install(router, authenticate, classify, work):
    manager = Manager(work)

    @router.post("/library/{phase}")
    async def manage(request: Request, phase: str, user=Depends(authenticate)):
        if phase not in ("list", "preview", "approve", "cancel") or user.archived_at:
            raise HTTPException(403)
        try:
            header = request.headers.get("x-library-meta", "")
            if len(header) > 8192:
                raise ValueError("ファイル名を短くしてください。")
            meta = json.loads(unquote(header))
            if not isinstance(meta, dict) or meta.get("owner") != user.id:
                raise HTTPException(403, "アカウントを確認してください。")
            op = meta.get("op")
            maximum = LIMITS[suffix(meta.get("name"))] if op in ("add", "update") else 0
            if int(request.headers.get("content-length", 0)) > maximum:
                raise HTTPException(413, "Word は64 MiB、PDF と PowerPoint は50 MiBまでです。")
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > maximum:
                    raise HTTPException(413, "ファイルサイズの上限を超えています。")
                raw.extend(chunk)
            role = await classify(user)
            return await run_in_threadpool(manager.operation, user.id, request.state.claims.get("sid"),
                                           role, phase, meta, raw)
        except (ValueError, OSError) as error:
            message = str(error) if isinstance(error, ValueError) else "資料の保存先と権限を確認してください。"
            raise HTTPException(422, message) from None
