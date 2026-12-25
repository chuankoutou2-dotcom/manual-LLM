"""実際の Open WebUI で本人だけが資料の検索・編集・画像整理を行えることを確認する。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

from account_folders import AccountFolders
from check_login import profile, signin, visit
from check_retention import GROUP, server, account, request, login
from image_folder import BACKUP
from test_image_folder import picture
from test_reader import sample_docx, sample_image


def main():
    with TemporaryDirectory() as tmp, sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        state = Path(tmp)
        root = state/"資料"
        root.mkdir()
        folders = AccountFolders(root)
        admin, keep, erase = map(account, ("admin", "keep", "erase"))
        with server(state, admin, folders=folders) as base, login(base, admin) as manager:
            first, second = [request(manager, base+"/auths/add", u)["id"] for u in (keep, erase)]
            group = request(manager, base+"/groups/create", {"name": GROUP, "description": "終了時に整理"})
            request(manager, base+"/groups/id/"+group["id"]+"/users/add", {"user_ids": [second]})
            material = sample_docx(sample_image())
            for uid, name in [(first, "保存用"), (second, "削除用")]:
                home = folders.home(uid)
                (home/(name+".docx")).write_bytes(material)
                (home/"画像"/(name+".png")).write_bytes(picture("red"))
            page = visit(profile(browser), base)
            signin(page, erase, "temporary")
            page.click("#files")
            expect(page.locator("#documents")).to_have_text("削除用.docx")
            page.fill("#terms", "A37")
            page.click("#find button")
            expect(page.locator("#answer")).to_contain_text("削除用.docx", timeout=35000)
            assert "保存用.docx" not in page.inner_text("#library")
            page.locator("#documents input").check()
            page.click("#edit-word")
            edit = page.frame_locator("#editor")
            edit.locator("#after").fill("新しい手順")
            edit.locator("#pictures").click()
            edit.locator("#gallery button").first.click()
            edit.locator("main:not([inert])").wait_for()
            expect(edit.locator("#upload")).not_to_contain_text("保存用.png")
            edit.locator("#upload").select_option("削除用.png")
            edit.locator("main:not([inert])").wait_for()
            assert not edit.locator("#error").is_visible(), edit.locator("#error").inner_text()
            expect(edit.locator("#preview")).to_contain_text("2件")
            edit.locator("#preview").click()
            expect(edit.locator("#approve")).to_be_visible()
            own = folders.home(second)
            assert not (own/"outputs").exists()
            key = page.evaluate("editorKey")
            edit.locator("#approve").click()
            expect(edit.locator("#success")).to_contain_text("保存しました")
            assert len(list((own/"outputs").glob("*.docx"))) == 1
            assert next((own/"backups").glob("*.docx")).read_bytes() == material
            assert not (folders.home(first)/"outputs").exists()
            page.click("#exit-editor")
            page.click("#edit-images")
            candidate = edit.locator("#rows label", has_text="削除用.png").locator("input")
            candidate.check()
            edit.locator("#move").click()
            edit.locator("#commit").click()
            expect(edit.locator("#where")).to_have_text("画像バックアップ")
            assert (own/"画像"/BACKUP/"削除用.png").is_file()
            assert (folders.home(first)/"画像"/"保存用.png").is_file()
            page.click("#exit-editor")
            page.click("#files-close")
            page.click("#switch")
            signin(page, keep, "saved")
            page.click("#files")
            expect(page.locator("#documents")).to_have_text("保存用.docx")
            assert page.evaluate("""async key => (await fetch('/manual/files/document', {method:'POST',
                headers:{'Content-Type':'application/json','X-Manual-Browser':'1','X-Manual-Editor':key},
                body:'{}'})).status""", key) == 403
            page.locator("#documents input").check()
            page.click("#edit-word")
            expect(edit.locator("#name")).to_have_text("保存用.docx")
            page.close()
        assert (own/"削除用.docx").read_bytes() == material
        browser.close()
        print("本人の資料検索・承認保存・差し替え・画像整理、切替後の拒否、原本保持 OK")


if __name__ == "__main__":
    main()
