"""合成文書、実 OCR、模擬画像モデルで承認までを確認する。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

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
        expect(page.locator("#cleanupPlan")).to_contain_text("削除 0 件・保持 1 件")
        expect(page.locator(".disposition")).to_contain_text("残します")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#cancel")
        assert list(folder.iterdir()) == [path]
        page.click("#preview")
        page.click("#approve")
        expect(page.locator("#success")).to_contain_text("2か所")
        expect(page.locator("#cleanupResult")).to_contain_text("削除 0 件・保持 1 件")
        backup, output = map(Path, page.locator("#saved dd").all_text_contents())
        assert backup.read_bytes() == raw == path.read_bytes()
        saved = Review(output)
        assert saved.items[1]["text"] == "初期設定の方法"
        assert original(saved, 1).tobytes() == original(Review(path), 1).tobytes()
        assert original(saved, 2).tobytes() == replacement.tobytes()
        assert not errors, errors
        page.close()
        print(width, "画像・本文同時保存 OK")

    # 編集済みファイルを再度開き、最後の使用箇所を差し替える。
    old_file, new_file = folder / "元画像.png", folder / "差し替え画像.png"
    old_file.write_bytes(sample_image())
    new_file.write_bytes(upload["buffer"])
    with review_server(output) as url:
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.set_default_timeout(7000)
        page.goto(url)
        page.click("#pictures")
        expect(page.locator("#imageTitle")).to_have_text("画像 1　段落 2")
        page.set_input_files("#upload", new_file)
        expect(page.locator("#pair img")).to_have_count(2)
        page.click("#preview")
        expect(page.locator("#cleanupPlan")).to_contain_text("削除 1 件・保持 0 件")
        expect(page.locator(".disposition")).to_contain_text("内部から削除します")
        expect(page.locator("#textLegend")).to_be_hidden()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#approve")
        expect(page.locator("#cleanupResult")).to_contain_text("削除 1 件・保持 0 件")
        last_backup, last_output = map(Path, page.locator("#saved dd").all_text_contents())
        assert last_backup.read_bytes() == output.read_bytes()
        assert set(folder.rglob("*.png")) == {old_file, new_file}
        assert old_file.read_bytes() == sample_image()
        assert new_file.read_bytes() == upload["buffer"]
        assert {p for p in folder.rglob("*") if p.is_file()} == {
            path, backup, output, old_file, new_file, last_backup, last_output
        }
        with ZipFile(last_output) as archive:
            assert saved.images[1]["path"] not in archive.namelist()
            assert all(old_file.read_bytes() != archive.read(n) for n in archive.namelist() if n.startswith("word/media/"))
        page.close()
        print(width, "最後の配置を差し替え、削除予定・結果、内部ファイル、外部の PNG 2枚の保持 OK")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), headless=True)
        try:
            for width in (1280, 390):
                with TemporaryDirectory() as tmp:
                    check(browser, Path(tmp), width)
        finally:
            browser.close()
