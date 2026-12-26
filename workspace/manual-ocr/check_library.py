"""専用テスト用のマウントと使い捨ての Open WebUI で画面操作を検証する。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

from account_folders import AccountFolders
from check_login import profile, signin, visit
from check_retention import GROUP, account, login, request, server
from library.bridge import check_services
from test_library import sample


def main():
    check_services()
    if os.environ.get("MANUAL_DOCKER_LIBRARY") != "1":
        raise ValueError("テスト用 Docker で実行してください。")
    folders = AccountFolders(os.environ["MANUAL_LIBRARY"])
    admin, keep, erase = map(account, ("admin", "keep", "erase"))
    with TemporaryDirectory() as tmp, sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        with server(Path(tmp), admin, folders=folders) as base, login(base, admin) as manager:
            _, second = [request(manager, base+"/auths/add", u)["id"] for u in (keep, erase)]
            group = request(manager, base+"/groups/create", {"name": GROUP, "description": "終了時に整理"})
            request(manager, base+"/groups/id/"+group["id"]+"/users/add", {"user_ids": [second]})
            page = visit(profile(browser), base)
            page.on("pageerror", lambda error: print("画面エラー", error))
            signin(page, admin, "admin")
            page.click("#files")
            page.click("#manage-open")
            path = Path(page.inner_text("#directory")) / "手順.docx"
            status = page.locator("#manage-status")
            a, b = sample("E102"), sample("B732")
            def preview(op, payload=None):
                page.select_option("#manage-op", op)
                if payload:
                    page.set_input_files("#manage-file", dict(name="手順.docx", mimeType="application/octet-stream",
                                                              buffer=payload))
                page.click("#manage-preview")
                try:
                    expect(page.locator("#manage-review")).to_be_visible(timeout=15000)
                except AssertionError:
                    print(status.inner_text())
                    raise

            def approve():
                page.click("#manage-approve")
                expect(status).to_contain_text("完了", timeout=15000)

            preview("add", a)
            page.click("#manage-cancel")
            expect(status).to_contain_text("取り消し")
            assert not path.exists()
            preview("add", a)
            approve()
            assert path.read_bytes() == a
            preview("update", b)
            if os.environ.get("LIBRARY_SCREENSHOT"):
                page.locator("#manage").screenshot(path=os.environ["LIBRARY_SCREENSHOT"])
            approve()
            assert path.read_bytes() == b
            preview("restore")
            approve()
            assert path.read_bytes() == a
            preview("remove")
            approve()
            assert not path.exists()
            page.click("#manage-close")
            page.click("#files-close")
            page.click("#switch")
            signin(page, keep, "saved")
            page.click("#files")
            page.click("#manage-open")
            expect(page.locator("#manage-op option")).to_have_count(2)
            expect(page.locator("#manage-drop")).to_be_visible()
            page.dispatch_event("#manage-drop", "drop", {"dataTransfer": page.evaluate_handle("""bytes => {
                const data = new DataTransfer();
                data.items.add(new File([new Uint8Array(bytes)], "手順.docx"));
                return data;
            }""", list(b))})
            page.click("#manage-preview")
            expect(page.locator("#manage-review")).to_be_visible(timeout=15000)
            approve()
            page.click("#manage-close")
            page.fill("#terms", "B732")
            page.click("#find button")
            expect(page.locator("#answer")).to_contain_text("B732", timeout=15000)
            page.click("#files-close")
            page.click("#switch")
            signin(page, erase, "temporary")
            page.click("#files")
            expect(page.locator("#file-options")).to_be_visible()
            expect(page.locator("#manage-open")).to_be_hidden()
            expect(page.locator("#documents")).not_to_contain_text("手順.docx")
            assert page.evaluate("""async () => {
                const meta = {owner: current.id, op: 'remove', name: '手順.docx'};
                return (await fetch('/manual/library/preview', {method:'POST', headers:{
                    'X-Manual-Browser':'1','X-Library-Meta':encodeURIComponent(JSON.stringify(meta))
                }})).status;
            }""") == 403
            page.close()
        browser.close()
        print("資料の追加・取消・更新・復元・退避、検索、3種類のアカウントの分離 OK")


if __name__ == "__main__":
    main()
