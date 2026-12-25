"""複数選択、一括変更の取消、別々の画像の割り当てと保存を確認する。"""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

from PIL import Image
from playwright.sync_api import sync_playwright, expect

from test_reader import sample_docx, sample_image
from word_document import Review
from word_images import original, png
from operations import History
from word_review import review_server


def upload(name, color):
    return {"name": name, "mimeType": "image/png", "buffer": png(Image.new("RGB", (1100, 150), color))}


def check(browser, width):
    with TemporaryDirectory() as tmp, TemporaryDirectory() as logs:
        path = Path(tmp) / "操作手順.docx"
        path.write_bytes(sample_docx(sample_image()))
        red, blue = upload("2.png", "red"), upload("10.png", "blue")
        history = History(Path(logs))
        with review_server(path, history=history) as url:
            page = browser.new_page(viewport={"width": width, "height": 860})
            page.set_default_timeout(8000)
            page.goto(url)
            page.click("#pictures")
            page.click("#selectShown")
            expect(page.locator("#batchCount")).to_contain_text("2か所")
            page.set_input_files("#batchFiles", red)
            expect(page.locator("#preview")).to_contain_text("2件")
            page.click("#preview")
            expect(page.locator("#diff .fileName")).to_have_text(["新しい画像　2.png"] * 2)
            page.click("#cancel")
            page.click("#undoBatch")
            expect(page.locator("#preview")).to_be_disabled()
            page.set_input_files("#batchFiles", [red, blue, upload("3.png", "pink")])
            expect(page.locator("#error")).to_be_visible()
            expect(page.locator("#preview")).to_be_disabled()
            page.set_input_files("#batchFiles", [blue, red])
            expect(page.locator("#preview")).to_contain_text("2件")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.click("#preview")
            expect(page.locator("#diff .fileName")).to_have_text(["新しい画像　2.png", "新しい画像　10.png"])
            assert list(path.parent.iterdir()) == [path]
            page.click("#approve")
            expect(page.locator("#success")).to_contain_text("2か所")
            saved = Review(page.locator("#saved dd").last.inner_text())
            assert original(saved, 1).getpixel((0, 0)) == (255, 0, 0, 255)
            assert original(saved, 2).getpixel((0, 0)) == (0, 0, 255, 255)
            rows = history.read()["rows"]
            assert rows[0][1:] == ("Word 画像差し替え・保存", "成功")
            assert path.name not in str(rows)
            page.close()
            print(width, "一括指定、取消、枚数エラー、個別割り当て保存 OK")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            for width in (1280, 390):
                check(browser, width)
        finally:
            browser.close()
