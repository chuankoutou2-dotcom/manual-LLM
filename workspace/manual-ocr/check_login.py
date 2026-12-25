"""一時環境の Open WebUI と Chromium でブラウザ登録・失効を確認。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from check_retention import GROUP, server, account, request, login


def profile(browser):
    context = browser.new_context(locale="ja-JP", service_workers="block")
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
        "http://127.0.0.1:") else route.abort())
    return context


def visit(context, base):
    page = context.new_page()
    page.on("dialog", lambda dialog: dialog.accept())
    page.set_default_timeout(18000)
    page.goto(base.removesuffix("/api/v1") + "/")
    return page


def expect(page, kind):
    page.locator(f'#kind[data-kind="{kind}"]').wait_for()
    assert page.locator("#retry").is_hidden()
    print("表示確認", kind, flush=True)


def signin(page, user, kind):
    expect(page, "guest")
    frame = page.frame_locator("#webui")
    frame.locator('input#email').fill(user["email"])
    frame.locator('input[type=password]').fill(user["password"])
    frame.locator('button[type=submit]').first.click()
    expect(page, kind)
    frame.locator('input[type=password]').wait_for(state="hidden")
    assert page.locator("#name").text_content() == user["name"] or kind == "admin"


def denied(page):
    assert page.locator("#enable").is_hidden()
    code = page.evaluate("""async () => (await fetch('/manual/enable',
        {method:'POST',headers:{'X-Manual-Browser':'1'}})).status""")
    assert code == 403, code


def main():
    admin, keep, erase = map(account, ["admin", "keep", "erase"])
    with TemporaryDirectory() as temp, sync_playwright() as driver:
        state = Path(temp)
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        context = profile(browser)
        with server(state, admin) as base, login(base, admin) as root:
            request(root, base+"/auths/add", keep)
            new = request(root, base+"/auths/add", erase)
            group = request(root, base+"/groups/create", {"name": GROUP, "description": "終了時に整理"})
            request(root, base+"/groups/id/"+group["id"]+"/users/add", {"user_ids": [new["id"]]})
            page = visit(context, base)
            signin(page, erase, "temporary")
            assert page.evaluate("async () => (await fetch('/manual/enable',{method:'POST'})).status") == 403
            page.click("#enable")
            page.locator("#disable").wait_for()
            cookie = next(c for c in context.cookies() if c["name"] == "manual_device")
            assert cookie["httpOnly"] and cookie["sameSite"] == "Strict" and cookie["path"] == "/manual"
            page.click("#switch")
            signin(page, keep, "saved")
            denied(page)
            page.click("#switch")
            signin(page, admin, "admin")
            denied(page)
            page.close()
        with server(state, admin, kill=True) as base:
            wrong = profile(browser)
            wrong.add_cookies([{**cookie, "value": cookie["value"]+"x"}])
            expect(visit(wrong, base), "guest")
            wrong.close()
            page = visit(context, base)
            expect(page, "temporary")
            assert page.locator("#name").text_content() == erase["name"]
            page.frame_locator("#webui").locator("#chat-input").wait_for()
            fresh = visit(profile(browser), base)
            expect(fresh, "guest")
            fresh.close()
            page.click("#disable")
            page.locator("#enable").wait_for()
            assert not any(c["name"] == "manual_device" for c in context.cookies())
            page.close()
        with server(state, admin) as base:
            page = visit(context, base)
            expect(page, "guest")
            page.frame_locator("#webui").locator('input[type=password]').wait_for()
            page.close()
            # 登録したまま、管理者が所属を解除した場合も次回は手動認証。
            other = profile(browser)
            page = visit(other, base)
            signin(page, erase, "temporary")
            page.click("#enable")
            page.locator("#disable").wait_for()
            with login(base, admin) as root:
                request(root, base+"/groups/id/"+group["id"]+"/users/remove", {"user_ids": [new["id"]]})
            expect(page, "guest")
            page.close()
        with server(state, admin) as base:
            page = visit(other, base)
            signin(page, erase, "saved")
            denied(page)
            page.close()
        browser.close()
    print("実ブラウザの登録・切替・再起動・別ブラウザ・解除 OK")


if __name__ == "__main__":
    main()
