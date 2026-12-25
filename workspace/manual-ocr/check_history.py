"""一時サーバーと実ブラウザで操作履歴の権限、年月、結果、ページ送りを検証する。"""
from datetime import datetime
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

from check_login import profile, signin, visit
from check_retention import account, server, request, login
from operations import History, PAGE_SIZE


def main():
    admin, user = map(account, ("admin", "user"))
    with TemporaryDirectory() as temp, sync_playwright() as driver:
        state = Path(temp)
        history = History(state)
        history.record("search", False, now=datetime(2024, 12, 31))
        for _ in range(PAGE_SIZE):
            history.record("replace", True, now=datetime(2024, 12, 31))
        history.record("ocr", True, now=datetime(2024, 1, 1))
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        with server(state, admin) as base, login(base, admin) as root:
            request(root, base+"/auths/add", user)
            page = visit(profile(browser), base)
            signin(page, user, "saved")
            assert page.locator("#history").is_hidden()
            assert page.evaluate("""async () => (await fetch('/manual/history',
                {method:'POST',headers:{'X-Manual-Browser':'1'}})).status""") == 403
            page.click("#switch")
            signin(page, admin, "admin")
            page.click("#history")
            expect(page.locator("#rows")).to_contain_text("ログイン")
            assert user["email"] not in page.locator("#journal").inner_text()
            page.select_option("#year", "2024")
            expect(page.locator("#rows tr")).to_have_count(PAGE_SIZE)
            page.click("#next")
            expect(page.locator("#rows tr")).to_have_count(1)
            expect(page.locator("#rows")).to_contain_text("資料検索")
            page.click("#prev")
            expect(page.locator("#rows")).to_contain_text("画像差し替え")
            page.select_option("#outcome", "失敗")
            expect(page.locator("#rows .failed")).to_have_count(1)
            page.select_option("#month", "2024-01")
            expect(page.locator("#notice")).to_contain_text("ありません")
            page.select_option("#outcome", "")
            expect(page.locator("#rows")).to_contain_text("文字認識")
            page.set_viewport_size({"width": 375, "height": 730})
            assert page.locator("#journal").evaluate("el => el.scrollWidth <= el.clientWidth")
            page.keyboard.press("Escape")
            expect(page.locator("#rows tr")).to_have_count(0)
            page.close()
        browser.close()
        assert any(row[1] == "ログイン" for row in history.read()["rows"])
        print("管理者限定・年と月・ページ送り・失敗の絞り込み・終了後の保持 OK")


if __name__ == "__main__":
    main()
