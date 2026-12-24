"""合成文書、実 OCR、模擬画像モデルで承認までを確認する。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import sync_playwright, expect

from test_reader import sample_docx, sample_image
from word_document import Review
from word_images import original, png
from word_review import review_server


def check(browser, folder, width):
    path = folder / "合成.docx"
    raw = sample_docx(sample_image())
    path.write_bytes(raw)
    replacement = Image.new("RGBA", (1100, 150), "green")
    upload = {"name": "new.png", "mimeType": "image/png", "buffer": png(replacement)}
    errors = []
    with review_server(path, True) as url, patch("local_models.ask_image", return_value="E102") as model:
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.set_default_timeout(7000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.fill("#filter", "初期設定")
        page.fill("#after", "初期設定の方法")
        page.click("#pictures")
        page.locator("#gallery button").nth(1).click()
        expect(page.locator("#imageTitle")).to_have_text("画像 2　段落 4")
        expect(page.locator("#ask")).to_be_disabled()
        page.fill("#question", "番号は？")
        page.click("#ask")
        expect(page.locator("#answer")).to_have_text("E102")
        model.assert_called_once()
        assert model.call_args.args[1] == "番号は？"
        page.click("#readOne")
        expect(page.locator("#recognized")).to_contain_text("E102")
        print(width, page.inner_text("#recognized"))
        page.fill("#searchImages", "E102")
        expect(page.locator("#gallery button")).to_have_count(1)
        page.click("#readAll")
        expect(page.locator("#gallery button")).to_have_count(2)
        page.set_input_files("#upload", upload)
        expect(page.locator("#pair img")).to_have_count(2)
        page.locator("#pair button").last.click()
        expect(page.locator("#zoom")).to_be_visible()
        page.click("#closeZoom")
        page.click("#restore")
        expect(page.locator("#pair img")).to_have_count(1)
        page.set_input_files("#upload", upload)
        expect(page.locator("#pair img")).to_have_count(2)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#preview")
        expect(page.locator("#diffTitle")).to_have_text("2か所の変更を確認")
        expect(page.locator("#diff img")).to_have_count(2)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#cancel")
        assert list(folder.iterdir()) == [path]
        page.click("#preview")
        page.click("#approve")
        expect(page.locator("#success")).to_contain_text("2か所")
        backup, output = map(Path, page.locator("#saved dd").all_text_contents())
        assert backup.read_bytes() == raw == path.read_bytes()
        saved = Review(output)
        assert saved.items[1]["text"] == "初期設定の方法"
        assert original(saved, 1).tobytes() == original(Review(path), 1).tobytes()
        assert original(saved, 2).tobytes() == replacement.tobytes()
        assert not errors, errors
        page.close()
        print(width, "画像・本文同時保存 OK")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), headless=True)
        try:
            for width in (1280, 390):
                with TemporaryDirectory() as tmp:
                    check(browser, Path(tmp), width)
        finally:
            browser.close()
