"""Open WebUI 0.14.3 のブラウザ登録とローカルのアカウント表示。"""
from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import secrets
import sqlite3
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from operations import History, OperationMiddleware
from web_search import Approvals, add_routes
from folder_access import add_folder_routes

COOKIE = "manual_device"
LIFETIME = 30 * 86400
DEVICE = "manual_device"
ASSETS = Path(__file__).parent / "account"


def reset_browsers(database):
    """起動をまたぐ通常のブラウザセッションを破棄。API クライアントや登録は対象外。"""
    if not database.exists():
        return
    with closing(sqlite3.connect(database.as_uri()+"?mode=rw", uri=True)) as db, db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='auth_session'").fetchone():
            return
        db.execute("DELETE FROM auth_session WHERE json_extract(data, '$.type')='browser'")
        # 自動ログイン中の一般ユーザーが管理者や保存用になった場合、既存の権限を引き継がせない。
        db.execute("""CREATE TRIGGER IF NOT EXISTS manual_role_change AFTER UPDATE OF role ON user
            WHEN NEW.role IS NOT OLD.role BEGIN
              DELETE FROM auth_session WHERE user_id=OLD.id AND
                json_extract(data,'$.type') IN ('browser','manual_device');
            END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS manual_membership_change AFTER DELETE ON group_member
            WHEN EXISTS(SELECT 1 FROM auth_session WHERE user_id=OLD.user_id AND
              json_extract(data,'$.group_id')=OLD.group_id AND json_extract(data,'$.type')='manual_device')
            BEGIN
              DELETE FROM auth_session WHERE user_id=OLD.user_id AND
                json_extract(data,'$.type') IN ('browser','manual_device');
            END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS manual_group_change AFTER UPDATE OF name ON "group"
            WHEN NEW.name IS NOT OLD.name BEGIN
              DELETE FROM auth_session WHERE json_extract(data,'$.type') IN ('browser','manual_device') AND
                user_id IN (SELECT user_id FROM auth_session WHERE json_extract(data,'$.group_id')=OLD.id
                            AND json_extract(data,'$.type')='manual_device');
            END""")


def device_secret(raw):
    if not raw or len(raw) > 150 or raw.count(".") != 1:
        return None, None
    sid, secret = raw.split(".")
    return sid, sha256(secret.encode()).hexdigest()


def kind(role, group_id):
    if role == "admin":
        return "admin"
    if role != "user":
        return "pending"
    return "temporary" if group_id else "saved"


def install(app, port, group_name, history):
    from sqlalchemy import select
    from open_webui.config import ENABLE_PASSWORD_AUTH
    from open_webui.internal.db import get_async_db
    from open_webui.models.auth_sessions import AuthSession, AuthSessions
    from open_webui.models.groups import Group, GroupMember
    from open_webui.models.users import Users
    from open_webui.utils.auth import create_signin_response, get_human_user, decode_token, get_token_user
    from open_webui.utils.mfa import get_auth, get_mfa_config

    app.add_middleware(OperationMiddleware, history=history)
    run = secrets.token_urlsafe(24)
    host = f"127.0.0.1:{port}"

    async def local(request: Request, response: Response):
        if (request.headers.get("host") != host or request.headers.get("origin") != "http://"+host
                or request.headers.get("sec-fetch-site") != "same-origin"
                or request.headers.get("x-manual-browser") != "1" or "authorization" in request.headers):
            raise HTTPException(403, "この PC の登録画面から操作してください。")
        response.headers["Cache-Control"] = "no-store"

    router = APIRouter(prefix="/manual", dependencies=[Depends(local)])

    web = Approvals(os.environ.get("MANUAL_WEB_ENDPOINT"), history)
    add_routes(router, web, get_human_user)
    root = os.environ.get("MANUAL_DOCUMENTS_ROOT")
    work = add_folder_routes(router, get_human_user, history, root, os.environ.get("MANUAL_WORD_AI") == "1")

    docker_library = bool(work and (os.environ.get("MANUAL_DOCKER_LIBRARY") == "1"
                                    or os.environ.get("MANUAL_EMBEDDED_LIBRARY") == "1"))

    async def membership(user, *, strict=False):
        if user.role != "user" or user.archived_at:
            return None
        async with get_async_db() as db:
            groups = (await db.scalars(select(Group.id).where(Group.name == group_name))).all()
            if strict and len(groups) > 1:
                raise HTTPException(403, "自動削除グループの重複を解消してください。")
            if len(groups) != 1:
                return None
            return await db.scalar(select(GroupMember.group_id).where(
                GroupMember.group_id == groups[0], GroupMember.user_id == user.id))

    if docker_library:
        from library.routes import install as install_library

        async def classify(user):
            return kind(user.role, await membership(user, strict=True))

        install_library(router, get_human_user, classify, work)

    async def registered(request):
        sid, digest = device_secret(request.cookies.get(COOKIE))
        if not sid:
            return None
        row = await AuthSessions.get(sid)
        if (row and row.data.get("type") == DEVICE and row.expires_at > time.time()
                and secrets.compare_digest(row.data["digest"], digest)):
            return row
        return None

    async def allowed():
        return ENABLE_PASSWORD_AUTH and not (await get_mfa_config()).ENABLE_MFA

    def forget(response):
        response.delete_cookie(COOKIE, path="/manual", httponly=True, samesite="strict")

    @router.post("/status")
    async def status(request: Request):
        # 状態確認では有効期限や最終操作時刻を延長しない。
        token = request.cookies.get("token")
        claims = decode_token(token) if token else None
        user = await get_token_user(claims, via_cookie=True) if claims and claims.get("typ") == "session" else None
        row = await registered(request)
        if not user:
            return {"kind": "guest", "run": run, "device": bool(row)}
        group_id = await membership(user)
        return {"kind": kind(user.role, group_id), "id": user.id, "name": user.name,
                "library": docker_library, "folders": bool(root), "web": web.url, "enabled": bool(group_id and await allowed()),
                "registered": bool(row and row.user_id == user.id and row.data["group_id"] == group_id),
                "device": bool(row), "run": run}

    @router.post("/history")
    def history_page(period: str = "", result: str = "", page: int = 1, user=Depends(get_human_user)):
        if user.role != "admin":
            raise HTTPException(403, "操作履歴は管理者専用です。")
        try:
            return history.read(period, result, page)
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(400, "年月と操作履歴の保存先を確認してください。") from None

    @router.post("/enable")
    async def enable(request: Request, response: Response, user=Depends(get_human_user)):
        group_id = await membership(user)
        claims = request.state.claims
        if not group_id or not await allowed():
            raise HTTPException(403, "自動削除用の一般ユーザーだけが登録できます。")
        if (claims.get("auth_method") != "password"
                or not 0 <= int(time.time()) - claims.get("auth_time", 0) <= 300):
            raise HTTPException(403, "パスワードでログインし直し、5分以内に登録してください。")
        old = await registered(request)
        if old:
            await AuthSessions.revoke(old.id, old.user_id)
        secret = secrets.token_urlsafe(32)
        row = await AuthSessions.create(
            user_id=user.id, refresh_token_id=None, expires_at=int(time.time())+LIFETIME,
            data={"type": DEVICE, "group_id": group_id, "stamp": claims["session_stamp"],
                  "digest": sha256(secret.encode()).hexdigest(), "run": run})
        response.set_cookie(COOKIE, row.id+"."+secret, path="/manual", max_age=LIFETIME,
                            httponly=True, samesite="strict")
        return {"registered": True}

    @router.post("/disable")
    async def disable(request: Request, response: Response):
        row = await registered(request)
        if row:
            await AuthSessions.revoke(row.id, row.user_id)
        forget(response)
        return {"registered": False}

    @router.post("/open")
    async def enter(request: Request, response: Response):
        # ブラウザごとにサーバー起動後の最初の1回だけ。ログアウト後の再ログインは手動。
        row = await registered(request)
        if not row or row.data["run"] == run:
            return {"signed": False}
        try:
            result = await auto_login(row, request, response)
        except Exception:
            await run_in_threadpool(history.record, "auto", False)
            raise
        await run_in_threadpool(history.record, "auto", result["signed"])
        return result

    async def auto_login(row, request, response):
        user = await Users.get_user_by_id(row.user_id)
        try:
            auth = await get_auth(row.user_id) if user else None
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
            auth = None
        if (not user or not await allowed() or not auth or not auth.session_stamp
                or auth.session_stamp != row.data["stamp"] or await membership(user) != row.data["group_id"]):
            await AuthSessions.revoke(row.id, row.user_id)
            forget(response)
            return {"signed": False}
        # 別タブによる同時消費を拒否し、認証時刻をパスワード再確認に流用させない。
        if not await AuthSessions.change(row.id, [AuthSession.data["run"].as_string() == row.data["run"]],
                                         data={**row.data, "run": run}):
            return {"signed": False}
        result = await create_signin_response(request, user, response=response, set_cookie=True,
                                               source=DEVICE, auth=auth, auth_time=0)
        # 認証中に権限や所属が変わるとトリガーで登録が消える。作成した Cookie を送らない。
        if result.get("id") != user.id or not await registered(request):
            raise HTTPException(409, "アカウント設定が変わりました。再接続してください。")
        return {"signed": True}

    # 同一オリジンの枠の中に標準画面をそのまま表示する。配布物の HTML やロゴは変更しない。
    ui = APIRouter()

    @ui.get("/manual/{asset}")
    async def resource(asset: str):
        if asset not in ("account.js", "account.css", "web.js", "files.js", "library.js"):
            raise HTTPException(404)
        return FileResponse(ASSETS / asset, headers={"Cache-Control": "no-store"})

    @ui.get("/manual/editor/{asset}")
    async def editor_asset(asset: str):
        if asset not in ("index.html", "folder.html", "review.css", "folder.css", "review.js", "folder.js"):
            raise HTTPException(404)
        return FileResponse(ASSETS.parent/"review"/asset, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; img-src data:; frame-ancestors 'self'; "
                                       "base-uri 'none'; object-src 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer"})

    spa = app.router.routes[-1]
    if spa.name != "spa-static-files":
        raise RuntimeError("対応する Open WebUI 画面を確認できません。")

    @ui.get("/")
    async def home(request: Request):
        if request.headers.get("host") != host:
            raise HTTPException(403)
        if request.headers.get("sec-fetch-dest") == "iframe" and request.headers.get("sec-fetch-site") == "same-origin":
            page = await spa.app.get_response("index.html", request.scope)
            page.headers["Cache-Control"] = "no-store"
            return page
        return FileResponse(ASSETS/"account.html", headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
            "Referrer-Policy": "no-referrer"})

    app.router.routes.pop()
    app.include_router(router)
    app.include_router(ui)
    app.router.routes.append(spa)


def launch(port, group_name, database):
    # Open WebUI の同じ秘密鍵と設定で、最初の要求を受ける前にルートを追加する。
    import open_webui
    os.environ["FROM_INIT_PY"] = "true"
    key = open_webui.KEY_FILE
    if not key.exists():
        with key.open("x") as stream:
            stream.write(secrets.token_urlsafe(48))
    os.environ["WEBUI_SECRET_KEY"] = key.read_text()
    from open_webui.main import app
    reset_browsers(database)
    history = History(database.parent.parent)
    install(app, port, group_name, history)
    history.record("start", True)
    open_webui.serve(host="127.0.0.1", port=port)
