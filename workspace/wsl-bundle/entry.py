"""コンテナ専用。Docker の停止を UI と履歴整理プロセスに伝える。"""
import asyncio
import os
from pathlib import Path
import signal
import sys

from relay import listen


async def main():
    os.umask(0o077)
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    port = int(os.environ["UI_PORT"])
    args = [sys.executable, "start_ui.py", "--documents", "/library", "--embedded-library",
            "--port", str(port)]
    if os.environ.get("WITH_AI") == "1":
        for _ in range(90):
            if stop.is_set():
                return 0
            try:
                _, writer = await asyncio.open_connection("127.0.0.1", 11434)
                writer.close()
                break
            except OSError:
                await asyncio.sleep(1)
        else:
            sys.exit("Ollama が応答しません。GPU とモデルの設定を確認してください。")
        args.append("--ollama")
    path = Path("/run/manual/ui.sock")
    async with await listen(path, port, inside=True):
        process = await asyncio.create_subprocess_exec(*args, start_new_session=True)
        finished = asyncio.create_task(process.wait())
        await asyncio.wait([finished, asyncio.create_task(stop.wait())],
                           return_when=asyncio.FIRST_COMPLETED)
        if process.returncode is None:
            # 端末の Ctrl+C と同じ信号を親子の両方へ送り、データベースの整理を待つ。
            os.killpg(process.pid, signal.SIGINT)
        return await finished


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
