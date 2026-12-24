"""Open WebUI と同じ PC の中でのみ OCR を実行する。"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from threading import Thread
from urllib.parse import unquote

import local_models
from reader import MAX_BYTES, check_languages, extract


class LocalReader(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        # ファイル名や文書の内容を記録しない。
        pass

    def do_PUT(self):
        if self.path != "/process":
            self.send_error(404)
            return
        auth = self.headers.get("Authorization", "").encode()
        if not secrets.compare_digest(auth, self.server.authorization):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BYTES:
                self.send_error(413)
                return
            payload = self.rfile.read(size)
            if len(payload) != size:
                self.send_error(400)
                return
            suffix = Path(unquote(self.headers.get("X-Filename", ""))).suffix
            text = extract(payload, suffix)
        except Exception as error:
            print("読み取り失敗", type(error).__name__, flush=True)
            self.send_error(422, "Cannot read this document")
            return
        result = json.dumps({"page_content": text, "metadata": {}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(result)))
        self.end_headers()
        self.wfile.write(result)


@contextmanager
def local_reader():
    # PDFium は複数のスレッドで同時に呼ばない。読み取り要求を順番に処理する。
    with HTTPServer(("127.0.0.1", 0), LocalReader) as server:
        key = secrets.token_urlsafe(32)
        server.authorization = f"Bearer {key}".encode()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", key
        finally:
            server.shutdown()
            thread.join()


def ui_command(state, url, key, port, ollama=False):
    exe = shutil.which("open-webui", path=str(Path(sys.executable).parent))
    if not exe:
        sys.exit("Open WebUI の仮想環境の Python で起動してください。")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    # 外部サーバー・ストレージなど、他の用途で設定した接続先を引き継がない。
    keys = {"PATH", "HOME", "TEMP", "TMP", "TMPDIR", "LANG", "SYSTEMROOT",
            "USERPROFILE", "APPDATA", "LOCALAPPDATA", "WINDIR", "COMSPEC",
            "PATHEXT", "PROGRAMDATA", "PROGRAMFILES", "NUMBER_OF_PROCESSORS"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keys}
    env.update(
        DATA_DIR=str(state / "data"),
        PYTHONUTF8="1",
        NO_PROXY="localhost,127.0.0.1",
        OFFLINE_MODE="true",
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        ANONYMIZED_TELEMETRY="false",
        ENABLE_VERSION_UPDATE_CHECK="false",
        ENABLE_OPENAI_API="false",
        ENABLE_OLLAMA_API=str(ollama).lower(),
        ENABLE_WEB_SEARCH="false",
        ENABLE_WEB_SEARCH_CONFIRMATION="true",
        ENABLE_COMMUNITY_SHARING="false",
        ENABLE_CODE_INTERPRETER="false",
        ENABLE_CODE_EXECUTION="false",
        ENABLE_PERSISTENT_CONFIG="false",
        ENABLE_SIGNUP="false",
        WEBUI_AUTH="true",
        DEFAULT_LOCALE="ja-JP",
        EMBEDDING_MODEL="",
        BYPASS_EMBEDDING_AND_RETRIEVAL="true",
        CORS_ALLOW_ORIGIN=f"http://127.0.0.1:{port}",
        CONTENT_EXTRACTION_ENGINE="external",
        EXTERNAL_DOCUMENT_LOADER_URL=url,
        EXTERNAL_DOCUMENT_LOADER_API_KEY=key,
        ALLOWED_FILE_EXTENSIONS="docx,pdf,png,jpg,jpeg",
        FILE_MAX_SIZE="50",
    )
    if ollama:
        env.update(local_models.settings())
    return [exe, "serve", "--host", "127.0.0.1", "--port", str(port)], env


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true", help="同じ PC の Ollama を使う")
    args = parser.parse_args()
    try:
        check_languages()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Tesseract と jpn・eng の設定を確認してください。{error}")
    try:
        state = Path(__file__).resolve().parent / "private" / "ui"
        with local_reader() as (url, key):
            command, env = ui_command(state, url, key, 8080, args.ollama)
            sys.exit(subprocess.call(command, env=env, cwd=state))
    except ValueError as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        pass
