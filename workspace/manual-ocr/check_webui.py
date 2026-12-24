"""一時環境で本物の Open WebUI に合成資料を渡し、取り込み結果を照合する。"""
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

import requests

from reader import check_languages
from start_ui import local_reader, local_search, ui_command
from test_reader import sample_image, sample_docx, sample_pdf
from test_search import sample_slides


def check(client, base):
    image = sample_image()
    cases = [
        ("試験.docx", sample_docx(image),
         "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         ["初期設定の手順", "段落2 画像1", "資料番号 A37"]),
        ("試験.pdf", sample_pdf(image), "application/pdf", ["p.1 OCR", "Manual page 2", "p.2 OCR"]),
        ("試験.png", image, "image/png", ["画像 OCR"]),
        ("試験.pptx", sample_slides(image),
         "application/vnd.openxmlformats-officedocument.presentationml.presentation",
         ["スライド1 画像1", "スライド2 本文", "主電源"]),
    ]
    for name, data, mime, markers in cases:
        response = client.post(base + "/api/v1/files/?process_in_background=false",
                               files={"file": (name, data, mime)}, timeout=90)
        response.raise_for_status()
        file_id = response.json()["id"]
        response = client.get(f"{base}/api/v1/files/{file_id}/data/content", timeout=10)
        response.raise_for_status()
        text = response.json()["content"]
        if not all(marker in text for marker in markers) or "電源ボタンを押すE102" not in "".join(text.split()):
            raise ValueError(f"{name} の読み取り結果を確認してください。")
        print(name, "OK")


def main(check_models=None, index=None, check_search=None):
    check_languages()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    ollama = check_models is not None
    with (tempfile.TemporaryDirectory() as tmp, local_reader() as (url, key),
          local_search(index, ollama) as search, requests.Session() as client):
        client.trust_env = False
        command, env = ui_command(Path(tmp), url, key, port, ollama=ollama, search=search)
        email = "test@example.org"
        password = secrets.token_urlsafe(30) + "aA1!"
        env.update(WEBUI_ADMIN_EMAIL=email, WEBUI_ADMIN_PASSWORD=password)
        process = subprocess.Popen(command, env=env, cwd=tmp)
        try:
            for _ in range(180):
                if process.poll() is not None:
                    raise RuntimeError("Open WebUI が終了しました。")
                try:
                    if client.get(base + "/health", timeout=2).json().get("status"):
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("Open WebUI の起動待ち時間を超えました。")
            response = client.post(base + "/api/v1/auths/signin",
                                   json={"email": email, "password": password}, timeout=15)
            response.raise_for_status()
            client.headers["Authorization"] = "Bearer " + response.json()["token"]
            features = client.get(base + "/api/config", timeout=10).json()["features"]
            if not features["offline_mode"] or features["enable_web_search"] or features["enable_code_execution"]:
                raise ValueError("実行設定が想定と異なります。")
            check(client, base)
            if check_models is not None:
                check_models(client, base)
            if check_search:
                check_search(client, base)
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
