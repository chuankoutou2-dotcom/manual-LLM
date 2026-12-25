"""実ファイルに触れず、画像フォルダーの整理をブラウザで確認する。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import os

from playwright.sync_api import sync_playwright, expect

from operations import History
from image_folder import BACKUP, folder_server
from test_image_folder import document, picture


def check(browser, width):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = root / "手順書.docx"
        folder = root / "作業画像"
        folder.mkdir()
        keep = folder / "使用中.png"
        candidate = folder / "旧画面.png"
        keep.write_bytes(picture("navy"))
        candidate.write_bytes(picture("red"))
        document(doc, keep.read_bytes())
        original = doc.read_bytes()
        moved = folder / BACKUP / candidate.name
        history = History(root)
        with folder_server([doc], folder, history=history) as url:
            page = browser.new_page(viewport={"width": width, "height": 850})
            page.set_default_timeout(7000)
            page.goto(url)
            page.click("#summary")
            expect(page.locator("#references img")).to_have_count(1)
            expect(page.locator("#rows label", has_text="使用中.png").locator("input")).to_be_disabled()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#rows label", has_text="旧画面.png").locator("input").check()
            page.click("#move")
            page.click("#cancel")
            expect(page.locator("#browse")).to_be_visible()
            assert not moved.parent.exists()
            for action in ("restore", "delete"):
                page.locator("#rows label", has_text="旧画面.png").locator("input").check()
                page.click("#move")
                page.click("#commit")
                expect(page.locator("#where")).to_have_text("画像バックアップ")
                assert moved.read_bytes() == picture("red") and not candidate.exists()
                page.locator("#rows input").check()
                page.click("#" + action)
                expect(page.locator("#confirm")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                if action == "delete":
                    expect(page.locator("#commit")).to_be_disabled()
                    page.fill("#phrase", "削除")
                    expect(page.locator("#commit")).to_be_disabled()
                    page.fill("#phrase", "完全削除")
                page.click("#commit")
                expect(page.locator("#status")).to_contain_text("完了しました")
                assert not moved.exists()
                assert candidate.exists() == (action == "restore")
            assert keep.read_bytes() == picture("navy")
            assert doc.read_bytes() == original
            assert folder.is_dir() and moved.parent.is_dir()
            rows = history.read()["rows"]
            assert {"画像の退避", "画像の復元", "バックアップ画像の完全削除"} <= {row[1] for row in rows}
            assert candidate.name not in str(rows)
            page.close()
            print(width, "一致画像の保護、取消、退避、復元、完全削除の確認 OK")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            for width in (1280, 390):
                check(browser, width)
        finally:
            browser.close()
