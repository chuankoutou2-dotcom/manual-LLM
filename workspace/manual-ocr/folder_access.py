"""専用フォルダーの検索と、ログイン本人に限定した承認画面。"""
from dataclasses import dataclass
from pathlib import Path
import secrets
from threading import Lock
import time

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from account_folders import AccountFolders, files
from image_folder import folder_handler, file_data, SUFFIXES
import manual_search
from reader import EXTENSIONS
from word_images import encoded
from word_review import word_handler


@dataclass
class Editor:
    owner: str
    key: str
    mode: str
    execute: object
    touched: float

    def call(self, home, route, data):
        if self.mode != "word":
            return self.execute(route, data)
        images = files(home / "画像", SUFFIXES)
        if route == "/document":
            return {**self.execute(route, data), "choices": list(images)}

        # ブラウザから画像のパスや任意のバイト列は受け付けない。
        def picture(name):
            path = images.get(name) if isinstance(name, str) else None
            if not path or path.stat().st_size > 9 * 1024**2:
                raise ValueError("自分の「画像」内の9 MiB以下の画像を選んでください。")
            return encoded(file_data(path)[0])

        if route == "/fit":
            data["image"] = picture(data.get("image"))
        if route == "/preview":
            if "images" in data or not isinstance(data.get("imageGroups", []), list):
                raise ValueError("画像を選び直してください。")
            size = 0
            for group in data.get("imageGroups", []):
                if not isinstance(group, dict):
                    raise ValueError("画像を選び直してください。")
                group["image"] = picture(group.get("image"))
                size += len(group["image"])
                if size > 16 * 1024**2:
                    raise ValueError("画像を分けて変更してください。")
        return self.execute(route, data)


def available(home):
    docs = files(home, EXTENSIONS)
    output = home / "outputs"
    if output.is_dir():
        docs.update({"outputs/"+name: path for name, path in files(output, (".docx",)).items()})
    return docs


class Workspaces:
    def __init__(self, root, history, ai=False):
        self.folders = AccountFolders(root)
        self.history = history
        self.ai = ai
        self.lock = Lock()
        self.active = {}

    def request(self, owner, session, key, action, data):
        if not session or not isinstance(data, dict):
            raise HTTPException(403)
        with self.lock:
            now = time.monotonic()
            self.active = {k: v for k, v in self.active.items() if now - v.touched < 1800}
            home = self.folders.home(owner)
            if action == "list" and not data:
                return {"folder": str(home), "files": list(available(home))}
            if action == "search" and set(data) == {"query"} and isinstance(data["query"], str):
                with self.history.track("search"):
                    index = self.folders.lookup(owner)
                    return {"answer": manual_search.answer(index, data["query"])}
            if action == "open" and set(data) == {"mode", "names"}:
                names, mode = data["names"], data["mode"]
                docs = {n: p for n, p in available(home).items() if p.suffix.lower() == ".docx"}
                if (not isinstance(names, list) or not names or not all(isinstance(n, str) and n in docs for n in names)
                        or len(set(names)) != len(names)):
                    raise ValueError("自分のフォルダーの Word を選択してください。")
                paths = [docs[n] for n in names]
                if mode == "word" and len(paths) == 1:
                    review, execute = word_handler(paths[0], self.ai, self.history)
                    review.destination = home
                elif mode == "images":
                    _, execute = folder_handler(paths, home / "画像", self.history)
                else:
                    raise ValueError("Word 編集は1件だけ選択してください。")
                editor = Editor(owner, secrets.token_urlsafe(32), mode, execute, now)
                self.active[session] = editor
                return {"key": editor.key}
            editor = self.active.get(session)
            if not editor or editor.owner != owner or editor.key != key:
                raise HTTPException(403, "本人のアカウントで資料を開き直してください。")
            if action == "close":
                del self.active[session]
                return {"closed": True}
            editor.touched = now
            return editor.call(home, "/" + action, data)


def add_folder_routes(router, authenticate, history, root, ai):
    work = Workspaces(Path(root), history, ai) if root else None

    @router.post("/files/{action}")
    def operation(request: Request, action: str, body: dict, user=Depends(authenticate)):
        if work is None or user.role not in ("user", "admin"):
            raise HTTPException(403, "資料フォルダーは使用できません。")
        if int(request.headers.get("content-length", 0)) > 1024**2:
            raise HTTPException(413, "変更量を減らしてください。")
        try:
            return work.request(user.id, request.state.claims.get("sid"),
                                request.headers.get("x-manual-editor"), action, body)
        except HTTPException:
            raise
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, 422)
        except (OSError, RuntimeError):
            return JSONResponse({"error": "自分の資料と保存先の権限を確認してください。"}, 409)
    return work
