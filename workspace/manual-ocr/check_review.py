"""任意の画面テスト。ローカルの Chromium、合成 Word、模擬の修正案で検証する。"""
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from docx import Document
from playwright.sync_api import sync_playwright, expect

from test_reader import sample_docx, sample_image
from word_review import review_server


def check(browser, folder, ai, width):
    path = folder / "初期設定マニュアル.docx"
    raw = sample_docx(sample_image())
    path.write_bytes(raw)
    errors = []
    with review_server(path, ai) as url, patch("local_models.suggest_revision", return_value="初期設定の方法") as model:
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.locator("#name")).to_have_text(path.name)
        assert "#" not in page.url
        if ai:
            page.fill("#instruction", "分かりやすく")
            page.click("#suggest")
            expect(page.locator("#proposal")).to_have_text("初期設定の方法")
            expect(page.locator("#preview")).to_be_disabled()
            model.assert_called_once_with("初期設定の手順", "分かりやすく")
            page.click("#adopt")
        else:
            expect(page.locator("#ai")).to_be_hidden()
            page.fill("#after", "初期設定の方法")
            model.assert_not_called()
        page.fill("#filter", "A37")
        page.click("#list button")
        page.fill("#after", "資料番号 A38")
        page.click("#preview")
        expect(page.locator("#diffTitle")).to_have_text("2か所の変更を確認")
        expect(page.locator("ins")).to_have_text(["方法", "8"])
        expect(page.locator("del")).to_have_text(["手順", "7"])
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#cancel")
        expect(page.locator("#after")).to_have_value("資料番号 A38")
        assert list(folder.iterdir()) == [path]
        page.fill("#after", "資料番号 A39")
        page.click("#preview")
        expect(page.locator("ins")).to_have_text(["方法", "9"])
        page.click("#approve")
        expect(page.locator("#success")).to_have_text("2か所を修正した文書を保存しました")
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        backup, output = [Path(p) for p in page.locator("#saved dd").all_text_contents()]
        assert backup.read_bytes() == path.read_bytes() == raw
        doc = Document(output)
        assert doc.tables[0].cell(0, 0).text == "資料番号 A39"
        assert doc.paragraphs[0].text == "初期設定の方法"
        assert len(doc.inline_shapes) == 2
        page.close()
        print("差分、取消、再確認、別名保存 OK", width, "模擬 AI" if ai else "手入力")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), headless=True)
        try:
            for ai, width in [(True, 1280), (False, 390)]:
                with tempfile.TemporaryDirectory() as tmp:
                    check(browser, Path(tmp), ai, width)
        finally:
            browser.close()
