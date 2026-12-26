"""WSL で使う専用起動コマンド。Docker の全体設定や既存アプリは変更しない。"""
import argparse
import asyncio
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys

from relay import listen

HERE = Path(__file__).resolve().parent
STATE = Path.home() / ".local/share/manual-llm"
PROJECT = "manual-wsl-" + sha256(os.fsencode(STATE)).hexdigest()[:12]


def docker(*args, env=None, capture=True):
    return subprocess.run(["docker", *args], cwd=HERE, env=env, check=True, text=True,
                          start_new_session=True, stdout=subprocess.PIPE if capture else None).stdout


def directory(path):
    if (not path.is_absolute() or path.resolve() != path or not path.is_dir()
            or len(path.parts) < 3 or path in (Path.home(), Path("/mnt/d"))
            or (path.is_relative_to("/mnt") and not path.is_relative_to("/mnt/d"))
            or any(path.is_relative_to(p) or p.is_relative_to(path) for p in (STATE, HERE))):
        sys.exit("資料とモデルには専用の通常フォルダーを絶対パスで指定してください。")
    return str(path)


def configuration(args):
    if not docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").strip().startswith("unix:///"):
        sys.exit("WSL のローカル Docker Engine で実行してください。")
    security = docker("info", "--format", "{{json .SecurityOptions}}")
    uid = "0:0" if "name=rootless" in security else f"{os.getuid()}:{os.getgid()}"
    env = {k: v for k, v in os.environ.items() if k in ("HOME", "PATH", "LANG", "XDG_RUNTIME_DIR")}
    env.update(APP_USER=uid, DOCUMENTS=directory(args.documents), UI_PORT=str(args.port),
               PRIVATE_DIR=str(STATE / "private"), RUN_DIR=str(STATE / "run"))
    cmd = ["compose", "--env-file", "/dev/null", "-p", PROJECT, "-f", "compose.yaml"]
    if args.models:
        if not args.ollama_image or not re.fullmatch(r"ollama/ollama:(?:[0-9]+\.){2}[0-9]+(?:@sha256:[a-f0-9]{64})?", args.ollama_image):
            sys.exit("承認済みの Ollama イメージを版番号付きで指定してください。")
        models = Path(directory(args.models))
        if models.is_relative_to(args.documents) or args.documents.is_relative_to(models):
            sys.exit("資料とモデルの場所を分けてください。")
        env.update(MODELS=str(models), OLLAMA_IMAGE=args.ollama_image)
        cmd.extend(["-f", "ai.yaml"])
    elif args.ollama_image:
        sys.exit("--models を指定してください。")

    def compose(*options, capture=True):
        return docker(*cmd, *options, env=env, capture=capture)
    config = json.loads(compose("config", "--format", "json"))
    for name, service in config["services"].items():
        mode = "service:ollama" if args.models and name == "ui" else "none"
        if (service.get("network_mode") != mode or service.get("ports") or service.get("privileged")
                or not service.get("read_only") or service.get("pull_policy") != "never"):
            sys.exit("通信またはコンテナの制限を確認できません。")
    return compose


async def healthy(path):
    try:
        async with asyncio.timeout(3):
            reader, writer = await asyncio.open_unix_connection(path)
            try:
                writer.write(b"GET /health HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
                await writer.drain()
                return (await reader.readline()).startswith(b"HTTP/1.1 200 ")
            finally:
                writer.close()
    except OSError:
        return False


async def launch(args, compose):
    stop = asyncio.Event()
    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    path = STATE / "run/ui.sock"
    if len(os.fsencode(path)) >= 108:
        sys.exit("WSL のホームフォルダーのパスが長すぎます。")
    # 先にポートを確保する。使用中なら既存アプリを停止せずに終了する。
    async with await listen(path, args.port):
        if compose("ps", "-aq").strip():
            sys.exit("このアプリのコンテナが残っています。起動中でない場合は stop を実行してください。")
        if path.is_socket():
            path.unlink()
        try:
            compose("up", "-d", "--no-build", "--pull", "never", capture=False)
            print("画面の準備中です。", flush=True)
            ready = False
            attempts = 0
            while not stop.is_set():
                running = compose("ps", "--status", "running", "--services").split()
                if "ui" not in running or (args.models and "ollama" not in running):
                    compose("logs", "--tail", "20", capture=False)
                    sys.exit("アプリが停止しました。")
                if not ready:
                    if await healthy(path):
                        ready = True
                        print(f"http://127.0.0.1:{args.port}/ を開いてください。終了は Ctrl+C です。", flush=True)
                    attempts += 1
                    if attempts > 240:
                        sys.exit("起動時間を超えました。")
                try:
                    await asyncio.wait_for(stop.wait(), timeout=5 if ready else 1)
                except TimeoutError:
                    pass
        finally:
            print("履歴の整理と停止を待っています。", flush=True)
            compose("down", capture=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "start", "stop"])
    parser.add_argument("--documents", type=Path, default=Path("/mnt/d/閲覧資料"))
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--ollama-image")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or (args.models and args.port == 11434):
        parser.error("画面のポート番号を確認してください。")
    if os.getuid() == 0 or os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT"):
        sys.exit("sudo や Docker 接続先の環境変数なしで実行してください。")
    if STATE.resolve() != STATE or STATE.is_relative_to("/mnt"):
        sys.exit("WSL 内の通常のホームフォルダーを使ってください。")
    compose = configuration(args)
    if args.action == "check":
        print("Compose の設定を確認しました。コンテナは起動していません。")
        return
    os.umask(0o077)
    for folder in (STATE, STATE / "private", STATE / "run"):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
            sys.exit("専用の保存先の所有者または権限を確認してください。")
    with (STATE / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("起動した端末で Ctrl+C を押して終了してください。")
        if args.action == "stop":
            compose("down", capture=False)
        else:
            asyncio.run(launch(args, compose))


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"起動または終了に失敗しました。{error}")
