"""配布を許可したソースと手順だけでキットを再現する。生成物、設定、資料は収集しない。"""
import gzip
from hashlib import sha256
from pathlib import Path
import sys
import tarfile

BASE = Path(__file__).resolve().parent
FILES = {
    BASE: """.dockerignore Dockerfile compose.yaml ai.yaml entry.py launch.py relay.py load_image.py README.md""",
    BASE.parent/"manual-ocr": """
        account_folders.py browser_login.py chat_retention.py folder_access.py image_folder.py
        local_models.py manual_search.py operations.py reader.py start_ui.py web_search.py
        word_document.py word_images.py word_pages.py word_review.py requirements.txt
        account/account.css account/account.html account/account.js account/files.js
        account/library.js account/web.js library/__init__.py library/bridge.py
        library/routes.py library/store.py review/folder.css review/folder.html review/folder.js
        review/index.html review/review.css review/review.js""",
}


def package(destination):
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination/"manual-wsl-1.tar.gz"
    with archive.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as zipped:
        with tarfile.open(mode="w", fileobj=zipped) as tar:
            for root, names in FILES.items():
                for filename in names.split():
                    source = root/filename
                    if source.resolve() != source or not source.is_file():
                        raise ValueError(filename)
                    name = "manual-wsl/" + ("" if root == BASE else "app/") + filename
                    item = tarfile.TarInfo(name)
                    item.mode = 0o644
                    item.size = source.stat().st_size
                    with source.open("rb") as stream:
                        tar.addfile(item, stream)
    digest = sha256(archive.read_bytes()).hexdigest()
    (destination/(archive.name+".sha256")).write_text(f"{digest}  {archive.name}\n")
    print(archive, digest)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
