"""Open WebUI と同じ PC の中でのみ OCR を実行する。"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
from threading import Thread
from urllib.parse import unquote

from operations import History, STATE
from web_search import load_endpoint
import local_models
import manual_search
from account_folders import AccountFolders, USER_HEADER, configured_folders
from reader import EXTENSIONS, byte_limit, check_languages, extract


class LocalHandler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        # ファイル名や文書の内容を記録しない。
        pass

    def parse_request(self):
        if not super().parse_request():
            return False
        auth = self.headers.get("Authorization", "").encode()
        if not secrets.compare_digest(auth, self.server.authorization):
            self.send_error(403)
            return False
        return True


class LocalReader(LocalHandler):
    def do_PUT(self):
        if self.path != "/process":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            suffix = Path(unquote(self.headers.get("X-Filename", ""))).suffix
            if not 0 < size <= byte_limit(suffix):
                self.send_error(413)
                return
            payload = self.rfile.read(size)
            if len(payload) != size:
                self.send_error(400)
                return
            with self.server.history.track("read"):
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


SEARCH_ID = "manual-search:local"


class LocalSearch(LocalHandler):
    """Open WebUI のモデル選択欄に、ローカル検索の入口を追加する。"""
    def reply(self, *records, stream=False):
        body = b"".join(json.dumps(item).encode() + b"\n" for item in records)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson" if stream else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self.reply({"models": [{"model": SEARCH_ID, "name": "資料検索"}]})
        elif self.path == "/api/ps":
            self.reply({"models": []})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path not in {"/api/show", "/api/chat"}:
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024 * 1024:
                self.send_error(413)
                return
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict) or payload.get("model", payload.get("name")) != SEARCH_ID:
                self.send_error(400)
                return
            if self.path == "/api/show":
                self.reply({"capabilities": ["completion"], "details": {}, "model_info": {}})
                return
            messages = payload["messages"]
            last = messages[-1]
            if last["role"] != "user" or not isinstance(last["content"], str) or last.get("images"):
                raise ValueError
        except (ValueError, TypeError, KeyError, IndexError):
            self.send_error(400)
            return
        try:
            with self.server.history.track("search"):
                index = self.server.index
                if isinstance(index, AccountFolders):
                    index = index.lookup(self.headers.get(USER_HEADER))
                text = manual_search.answer(index, last["content"], self.server.generate)
        except (OSError, ValueError):
            text = "自分の資料フォルダーを確認してください。検索できる資料がありません。"
        stream = payload.get("stream", True)
        reply = {"model": SEARCH_ID, "message": {"role": "assistant", "content": text}, "done": not stream}
        if stream:
            end = {"model": SEARCH_ID, "message": {"role": "assistant", "content": ""},
                   "done": True, "done_reason": "stop"}
            self.reply(reply, end, stream=True)
        else:
            self.reply(reply)


def enable_search(env, url, key):
    urls = [env["OLLAMA_BASE_URL"]] if "OLLAMA_BASE_URL" in env else []
    configs = json.loads(env.get("OLLAMA_API_CONFIGS", "{}"))
    configs[str(len(urls))] = {
        "model_ids": [SEARCH_ID], "key": key, "headers": {USER_HEADER: "{{USER_ID}}"}
    }
    order = json.loads(env.get("MODEL_ORDER_LIST", "[]"))
    env.update(
        ENABLE_OLLAMA_API="true",
        OLLAMA_BASE_URLS=";".join([*urls, url]),
        OLLAMA_API_CONFIGS=json.dumps(configs),
        MODEL_ORDER_LIST=json.dumps([*order, SEARCH_ID]),
        DEFAULT_MODELS=env.get("DEFAULT_MODELS", SEARCH_ID),
        # 補助的な自動リクエストを資料への質問として扱わない。
        ENABLE_TITLE_GENERATION="false",
        ENABLE_TAGS_GENERATION="false",
        ENABLE_FOLLOW_UP_GENERATION="false",
    )


@contextmanager
def local_service(handler, index=None, generate=False, history=None):
    # PDFium は複数のスレッドで同時に呼ばない。読み取り要求を順番に処理する。
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        server.history = history or History()
        server.index = index
        server.generate = generate
        key = secrets.token_urlsafe(32)
        server.authorization = f"Bearer {key}".encode()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", key
        finally:
            server.shutdown()
            thread.join()


def local_reader(history=None):
    return local_service(LocalReader, history=history)


@contextmanager
def local_search(index, generate=False, history=None):
    if index is None:
        yield None
    else:
        with local_service(LocalSearch, index, generate, history) as endpoint:
            yield endpoint


def ui_command(state, url, key, port, ollama=False, search=None, folders=None, *, embedded=False):
    exe = shutil.which("open-webui", path=str(Path(sys.executable).parent))
    if not exe:
        sys.exit("Open WebUI の仮想環境の Python で起動してください。")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    # 外部サーバー・ストレージなど、他の用途で設定した接続先を引き継がない。
    keys = {"TESSDATA_PREFIX", "TESSERACT_EXE", "PATH", "HOME", "TEMP", "TMP", "TMPDIR", "LANG", "SYSTEMROOT",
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
        ALLOWED_FILE_EXTENSIONS=",".join(ext[1:] for ext in EXTENSIONS),
        FILE_MAX_SIZE="50",
    )
    if embedded:
        env["MANUAL_EMBEDDED_LIBRARY"] = "1"
        env.update(STATIC_DIR="/tmp/webui-static", TZ="Asia/Tokyo", PYTHONDONTWRITEBYTECODE="1",
                   GLOBAL_LOG_LEVEL="WARNING")
    elif os.environ.get("MANUAL_DOCKER_LIBRARY") == "1":
        env["MANUAL_DOCKER_LIBRARY"] = "1"
    if ollama:
        env.update(local_models.settings())
    if search:
        enable_search(env, *search)
    if folders is not None:
        env["MANUAL_DOCUMENTS_ROOT"] = str(folders.root)
        env["MANUAL_WORD_AI"] = "1" if ollama else "0"
    runner = Path(__file__).resolve().with_name("chat_retention.py")
    command = [sys.executable, str(runner), str(port)]
    if ollama:
        # Word 編集は UI の子プロセス、資料検索は起動元から同じ Ollama に接続する。
        command.append(str(local_models.PORT))
    return command, env


def run_ui(command, env, state):
    process = subprocess.Popen(command, env=env, cwd=state)
    try:
        return process.wait()
    except KeyboardInterrupt:
        # 端末の Ctrl+C は親子の両方に届く。子が履歴整理を完了するまで待つ。
        print("Open WebUI の停止と履歴の整理を待っています。", flush=True)
        try:
            return process.wait(timeout=60)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            print("終了処理を中断しました。次回起動前に再確認します。", flush=True)
            process.kill()
            process.wait()
            return 1


def parse_options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true", help="同じ PC の Ollama を使う")
    parser.add_argument("--web-search", action="store_true", help="会社の許可済み接続先で都度承認の Web 検索を使う")
    library = parser.add_mutually_exclusive_group()
    library.add_argument("--embedded-library", action="store_true", help="コンテナ内で資料管理と OCR を直接実行する")
    library.add_argument("--docker-library", action="store_true", help="資料管理と OCR にこの PC の専用コンテナを使う")
    parser.add_argument("--documents", type=Path, help="資料の親フォルダー（今回のみ private/documents.txt より優先）")
    parser.add_argument("--port", type=int, default=8080, help="この PC の画面用ポート（既定 8080）")
    parser.add_argument("--ollama-port", type=int, help="--ollama 使用時の接続ポート（既定 11434）")
    args = parser.parse_args(argv)
    if args.ollama_port is not None and not args.ollama:
        parser.error("--ollama-port には --ollama が必要です。")
    if args.ollama_port is None:
        args.ollama_port = local_models.PORT
    if not all(1024 <= n <= 65535 for n in (args.port, args.ollama_port)):
        parser.error("ポートは 1024～65535 で指定してください。")
    if args.ollama and args.port == args.ollama_port:
        parser.error("画面と Ollama には別のポートを指定してください。")
    return args


def check_ui_port(port):
    # 履歴整理やモデル確認より先に競合を検出する。最終的な確保は Web サーバーで行う。
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as error:
            raise ValueError(f"画面用の {port} 番を使えません。他のアプリは停止せず --port で別の番号を指定してください。") from error


if __name__ == "__main__":
    args = parse_options()
    local_models.PORT = args.ollama_port
    try:
        check_ui_port(args.port)
        os.environ.pop("MANUAL_DOCKER_LIBRARY", None)
        if args.docker_library:
            from library.bridge import check_services
            check_services()
            os.environ["MANUAL_DOCKER_LIBRARY"] = "1"
    except ValueError as error:
        sys.exit(str(error))
    try:
        check_languages()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Tesseract と jpn・eng の設定を確認してください。{error}")
    try:
        state = STATE
        history = History(state)
        web_url = load_endpoint(state.parent / "web-search.json") if args.web_search else ""
        index = configured_folders(args.documents, state.parent / "documents.txt")
        if (args.docker_library or args.embedded_library) and index is None:
            raise ValueError("Docker の資料管理には --documents または private/documents.txt が必要です。")
        with local_reader(history) as (url, key), local_search(index, args.ollama, history) as search:
            command, env = ui_command(state, url, key, args.port, args.ollama, search, index,
                                      embedded=args.embedded_library)
            if web_url:
                env["MANUAL_WEB_ENDPOINT"] = web_url
            sys.exit(run_ui(command, env, state))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        pass
