"""検証したアプリのイメージだけを読み込む。既存の別バージョンを上書きしない。"""
from hashlib import file_digest
from pathlib import Path
import subprocess
import sys

from launch import check_engine, docker

TAG = "manual-local-ui:1"
IMAGE = "sha256:adfbca0b5f54d89d77b854279fe02c046e07490f2aa6c2467de5e793a1cf0ac0"
DIGEST = "3ec775455ee24b69c1f92f9b6c12a652f80633814f7779a1581ecae2f72f06d1"


def main():
    check_engine()
    path = Path(__file__).resolve().parent.parent/"manual-local-ui-1.tar.gz"
    with path.open("rb") as stream:
        print("Docker イメージのファイルを確認しています。", flush=True)
        if file_digest(stream, "sha256").hexdigest() != DIGEST:
            sys.exit("ファイルが検証版と一致しません。読み込みを中止しました。")
        current = docker("image", "ls", "--no-trunc", "--quiet", TAG).strip()
        if current and current != IMAGE:
            sys.exit("同名で内容が異なるイメージがあります。上書きせず終了します。")
        if not current:
            stream.seek(0)
            subprocess.run(["docker", "image", "load"], stdin=stream, check=True)
    if docker("image", "inspect", "--format", "{{.Id}}", TAG).strip() != IMAGE:
        sys.exit("イメージの識別番号が一致しません。起動しないでください。")
    print("検証済みのアプリを利用できます。まだ起動していません。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"読み込みを中止しました。{exc}")
