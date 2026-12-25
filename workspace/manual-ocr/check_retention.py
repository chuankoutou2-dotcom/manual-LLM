"""使い捨ての Open WebUI で管理者による分類、通常終了、強制停止と再起動を検証する。"""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import secrets
import signal
import socket
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import time

import requests

from chat_retention import GROUP
from start_ui import local_reader, local_search, ui_command
from test_reader import sample_image


@contextmanager
def server(state, admin, kill=False, folders=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with local_reader() as (url, key), local_search(folders) as search, requests.Session() as probe:
        probe.trust_env = False
        cmd, env = ui_command(state, url, key, port, False, search, folders)
        env.update(WEBUI_ADMIN_EMAIL=admin["email"], WEBUI_ADMIN_PASSWORD=admin["password"])
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        proc = subprocess.Popen(cmd, env=env, cwd=state, creationflags=flags)
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError("サーバー起動失敗")
                try:
                    if probe.get(base+"/health", timeout=2).json().get("status"):
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("起動時間超過")
            yield base+"/api/v1"
        finally:
            if proc.poll() is None:
                if kill:
                    proc.kill()
                else:
                    proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                try:
                    proc.wait(timeout=40)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                if not kill and proc.returncode:
                    raise RuntimeError("サーバーの正常終了に失敗しました。")


def request(client, url, data=None, **options):
    method = "POST" if data is not None or options else "GET"
    result = client.request(method, url, json=data, timeout=40, **options)
    result.raise_for_status()
    return result.json()


def account(name):
    return dict(name=name, email=name+"@example.org", password=secrets.token_urlsafe(30)+"aA1!", role="user")


@contextmanager
def login(base, info):
    with requests.Session() as client:
        client.trust_env = False
        result = request(client, base+"/auths/signin", {k: info[k] for k in ("email", "password")})
        client.headers["Authorization"] = "Bearer "+result["token"]
        yield client


def chat(client, base, title, image):
    attachment = request(client, base+"/files/?process_in_background=false",
                         files={"file": ("test.png", image, "image/png")})
    files = [{"type": "file", "id": attachment["id"], "name": "test.png"}]
    msg = dict(id="m", role="user", content=title, files=files, childrenIds=[], parentId=None)
    history = dict(currentId="m", messages={"m": msg})
    record = request(client, base+"/chats/new", {"chat": dict(title=title, history=history, models=[])})
    assert record["chat"]["history"]["messages"]["m"]["files"][0]["id"] == attachment["id"]
    return record["id"], attachment["id"]


def inspect(state, pair, exists):
    with closing(sqlite3.connect(state/"data/webui.db")) as db:
        for table, column, value in (("chat", "id", pair[0]), ("chat_message", "chat_id", pair[0]),
                                     ("file", "id", pair[1])):
            found = db.execute(f"SELECT 1 FROM {table} WHERE {column}=?", (value,)).fetchone()
            assert bool(found) == exists, (table, exists)
        assert bool(list((state/"data/uploads").glob(pair[1]+"*"))) == exists
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def main():
    admin, keep, erase = map(account, ["admin", "keep", "erase"])
    with TemporaryDirectory() as temp:
        state = Path(temp)
        source = state/"original.png"
        image = sample_image()
        source.write_bytes(image)
        with server(state, admin) as base, login(base, admin) as root:
            request(root, base+"/auths/add", keep)
            new = request(root, base+"/auths/add", erase)
            group = request(root, base+"/groups/create", {"name": GROUP, "description": "終了時に整理"})
            request(root, base+"/groups/id/"+group["id"]+"/users/add", {"user_ids": [new["id"]]})
            with login(base, keep) as user:
                saved = chat(user, base, "保存する例", image)
            with login(base, erase) as user:
                first = chat(user, base, "終了時に消す例", image)
                request(user, base+"/auths/signout", {})
            inspect(state, first, True)
        inspect(state, first, False)
        inspect(state, saved, True)
        print("通常終了で自動削除、保存用は保持 OK", flush=True)
        with server(state, admin, kill=True) as base, login(base, erase) as user:
            second = chat(user, base, "次回の起動前に消す例", image)
        inspect(state, second, True)
        with server(state, admin) as base:
            inspect(state, second, False)
            with login(base, erase) as user:
                assert not request(user, base+"/chats/")
            with login(base, keep) as user:
                assert request(user, base+"/chats/"+saved[0])["title"] == "保存する例"
        inspect(state, saved, True)
        assert source.read_bytes() == image
        print("強制終了後の再起動、両方の再ログイン、元画像と保存履歴の保持 OK")


if __name__ == "__main__":
    main()
