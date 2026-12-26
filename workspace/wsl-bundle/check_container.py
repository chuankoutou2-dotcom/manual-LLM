"""クラウド検証用。新規の HOME と合成資料だけを使い、実データを対象にしない。"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import requests
from playwright.sync_api import expect, sync_playwright

from check_pages import manual
from check_login import profile, signin, visit
from check_retention import GROUP, account, chat, inspect, login, request
from test_library import sample
from test_reader import sample_image


@contextmanager
def server(root, docs, kit, port):
    env = dict(os.environ, HOME=str(root))
    command = [sys.executable, str(kit/"launch.py"), "start", "--documents", str(docs), "--port", str(port)]
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, text=True)
    try:
        for line in process.stdout:
            print(line, end="", flush=True)
            if line.startswith(f"http://127.0.0.1:{port}/ "):
                break
        else:
            raise RuntimeError("画面が起動しません。")
        info = json.loads(subprocess.check_output([
            "docker", "inspect", subprocess.check_output([
                "docker", "ps", "-q", "--filter", "label=com.docker.compose.service=ui",
                "--filter", "volume="+str(root/".local/share/manual-llm/private")
            ], env=env, text=True).strip()], env=env))[0]
        assert info["HostConfig"]["NetworkMode"] == "none"
        assert not info["NetworkSettings"]["Ports"]
        assert {v["Destination"] for v in info["Mounts"] if v["Type"] == "bind"} == {
            "/library", "/run/manual", "/app/private"}
        subprocess.run(["docker", "exec", info["Id"], "python", "-c", """
import errno, socket
assert [v[1] for v in socket.if_nameindex()] == ['lo']
assert socket.socket().connect_ex(('192.0.2.1', 80)) == errno.ENETUNREACH
from reader import check_languages
check_languages()
"""], check=True, env=env)
        test_file = root/"pages.docx"
        manual(test_file)
        subprocess.run(["docker", "exec", "-i", info["Id"], "python", "-c", """
import sys
from word_pages import sections, tune
data = sys.stdin.buffer.read()
headings = sections(data)
_, result = tune(data, list(headings.values())[1], {s.start for s in headings.values()}, 1)
assert result["before"]["count"] == 2 and result["after"]["count"] == 1, result
print("LibreOffice で2ページから1ページへ調整 OK")
"""], input=test_file.read_bytes(), check=True, env=env)
        yield f"http://127.0.0.1:{port}/api/v1"
    finally:
        process.terminate()
        if process.wait(timeout=125):
            raise RuntimeError("起動または停止に失敗しました。")


def screen(base, admin, docs):
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        page = visit(profile(browser), base)
        signin(page, admin, "admin")
        page.click("#files")
        page.click("#manage-open")
        home = docs/Path(page.inner_text("#directory")).name
        path = home/"試験.docx"
        a, b = sample("E102"), sample("B732")
        for op, raw, expected in (("add", a, a), ("update", b, b), ("restore", None, a)):
            page.select_option("#manage-op", op)
            if raw:
                page.set_input_files("#manage-file", dict(name=path.name, mimeType="application/octet-stream",
                                                          buffer=raw))
            before = path.read_bytes() if path.exists() else None
            page.click("#manage-preview")
            expect(page.locator("#manage-review")).to_be_visible()
            assert (path.read_bytes() if path.exists() else None) == before
            page.click("#manage-approve")
            expect(page.locator("#manage-status")).to_contain_text("完了")
            assert path.read_bytes() == expected
        page.click("#manage-close")
        page.fill("#terms", "E102")
        page.click("#find button")
        expect(page.locator("#answer")).to_contain_text("E102")
        browser.close()


def main(kit):
    admin, keep, erase = map(account, ("admin", "keep", "erase"))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        docs = root/"閲覧 資料"
        docs.mkdir()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with server(root, docs, kit, port) as base:
            with requests.Session() as client:
                client.trust_env = False
                request(client, base+"/auths/signup", {k: admin[k] for k in ("name", "email", "password")})
            with login(base, admin) as manager:
                request(manager, base+"/auths/add", keep)
                new = request(manager, base+"/auths/add", erase)
                group = request(manager, base+"/groups/create", {"name": GROUP, "description": "試験"})
                request(manager, base+"/groups/id/"+group["id"]+"/users/add", {"user_ids": [new["id"]]})
            screen(base, admin, docs)
            for user in (keep, erase):
                with login(base, user) as client:
                    user["pair"] = chat(client, base, "試験", sample_image())
        state = root/".local/share/manual-llm/private/ui"
        inspect(state, keep["pair"], True)
        inspect(state, erase["pair"], False)
        print("外部経路なし、資料承認・更新・復元・検索、履歴と専用添付の選択削除 OK")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
