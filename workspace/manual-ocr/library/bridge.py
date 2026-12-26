"""この PC の専用コンテナだけを標準入出力で呼ぶ。ポートも Docker ソケットの共有も不要。"""
import json
import os
import subprocess
from uuid import uuid4

DOCKER = ["docker", "--host", "npipe:////./pipe/dockerDesktopLinuxEngine" if os.name == "nt"
          else "unix:///var/run/docker.sock"]
WRITER = "manual-llm-writer"
OCR = "manual-llm-ocr"


def run(*args, data=b"", timeout=90):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("DOCKER_")}
    try:
        return subprocess.run([*DOCKER, *args], input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, check=True, timeout=timeout, env=env).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("専用 Docker の起動と権限を確認し、再実行前に資料一覧を更新してください。") from exc


def check_services():
    for name, service in ((WRITER, "writer"), (OCR, "ocr")):
        info, = json.loads(run("inspect", "--type", "container", name))
        labels = info["Config"]["Labels"]
        mounts = [v for v in info["Mounts"] if v["Type"] != "tmpfs"]
        if (not info["State"]["Running"] or info["HostConfig"]["NetworkMode"] != "none"
                or labels.get("com.docker.compose.project") != "manual-llm-library"
                or labels.get("com.docker.compose.service") != service
                or (name == OCR and mounts)
                or (name == WRITER and (len(mounts) != 1 or mounts[0]["Type"] != "bind"
                                        or not mounts[0]["RW"] or mounts[0]["Destination"] != "/library"))):
            raise ValueError("資料管理用 Compose のマウントとネットワーク設定を確認してください。")


def call(home, role, op, raw=b"", **kwargs):
    if os.environ.get("MANUAL_EMBEDDED_LIBRARY") == "1":
        # コンテナ内では同じ権限・版確認を直接行い、Docker の操作権限を渡さない。
        from library.store import execute
        return execute(home, role, op, raw=raw, **kwargs)
    # Windows 側とコンテナ側で同じ利用者フォルダーが見えている場合のみ実行する。
    proof = home / (".mount-" + uuid4().hex)
    proof.touch(exist_ok=False)
    try:
        message = dict(owner=home.name, proof=proof.name, role=role, op=op, **kwargs)
        header = json.dumps(message).encode() + b"\n"
        result = json.loads(run("exec", "-i", WRITER, "python", "/store.py", data=header + raw))
        if "error" in result:
            raise ValueError(result["error"])
        return result
    finally:
        proof.unlink(missing_ok=True)
