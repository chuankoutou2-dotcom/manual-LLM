"""初回準備専用。公式の日本語・英語データを取得してから照合する。"""
import hashlib
from pathlib import Path
from urllib.request import urlopen

SOURCE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/"
DIGESTS = {
    "jpn": "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d",
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
}


def main():
    directory = Path(__file__).resolve().parent / "tessdata"
    directory.mkdir(exist_ok=True)
    for lang, expected in DIGESTS.items():
        path = directory / (lang + ".traineddata")
        exists = path.exists()
        if exists:
            data = path.read_bytes()
        else:
            with urlopen(SOURCE + path.name, timeout=60) as response:
                data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"{path.name} の内容が指定版と一致しません。上書きせず終了します。")
        if not exists:
            with path.open("xb") as output:
                output.write(data)
        print(path.name, "OK")


if __name__ == "__main__":
    main()
