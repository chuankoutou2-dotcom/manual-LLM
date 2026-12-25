"""実際の Open WebUI と模擬検索で未承認時の送信がないことを確認する。"""
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_retention
from operations import History
from start_ui import ui_command


def fake_command(*args):
    cmd, env = ui_command(*args)
    cmd[1] = str(Path(__file__).resolve())
    env["MANUAL_WEB_ENDPOINT"] = "https://example.invalid/search"
    return cmd, env


def fake_search(url, query):
    assert url == "https://example.invalid/search" and query == "E102"
    return [dict(title="確認結果", url="https://example.invalid/1", content="<img src=x>")]


def main():
    from playwright.sync_api import sync_playwright, expect
    from check_login import profile, signin, visit

    admin = check_retention.account("admin")
    with TemporaryDirectory() as temp, sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        state = Path(temp)
        context = profile(browser)
        with check_retention.server(state, admin) as base:
            page = visit(context, base)
            signin(page, admin, "admin")
            page.click("#web-search")
            expect(page.locator("#web-status")).to_contain_text("無効です")
            assert page.locator("#query").is_hidden()
            assert page.evaluate("""async () => (await fetch('/manual/web/prepare', {
                method:'POST', headers:{'X-Manual-Browser':'1','Content-Type':'application/json'},
                body:JSON.stringify({query:'E102'})})).status""") == 403
            page.close()
        history = History(state)
        with patch.object(check_retention, "ui_command", fake_command), check_retention.server(state, admin) as base:
            page = visit(context, base)
            signin(page, admin, "admin")
            page.click("#web-search")
            page.fill("#query", "E102")
            page.click("#prepare")
            expect(page.locator("#exact")).to_have_text("E102")
            expect(page.locator("#destination")).to_have_text("https://example.invalid/search")
            page.click("#reject")
            expect(page.locator("#web-status")).to_contain_text("取り消し")
            page.click("#prepare")
            expect(page.locator("#approve-web")).to_be_visible()
            assert not any(row[1] == "Web 検索" for row in history.read()["rows"])
            page.click("#approve-web")
            expect(page.locator("#results")).to_contain_text("確認結果")
            assert page.locator("#results img, #results a").count() == 0
            page.click("#prepare")
            expect(page.locator("#approve-web")).to_be_visible()
            page.keyboard.press("Escape")
            expect(page.locator("#exact")).to_have_text("")
            page.close()
        browser.close()
        rows = history.read()["rows"]
        assert len([r for r in rows if r[1] == "Web 検索"]) == 1
        assert "E102" not in str(rows)
        print("未設定時の拒否・取消・都度承認・アプリ内の模擬結果・履歴の秘匿 OK")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1].isdigit():
        with patch("web_search.search", fake_search), patch("web_search.HTTPSConnection", side_effect=AssertionError):
            runpy.run_module("chat_retention", run_name="__main__")
    else:
        main()
