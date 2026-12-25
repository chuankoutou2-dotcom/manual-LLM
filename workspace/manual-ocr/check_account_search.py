"""同じキーワードでもログイン本人のフォルダーだけが検索されることを検査する。"""
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document

from account_folders import AccountFolders, USER_HEADER
from check_retention import server, account, login, request, GROUP
from check_search import ask


def save(path, text):
    document = Document()
    document.add_paragraph("E102 " + text)
    document.save(path)


def main():
    with TemporaryDirectory() as tmp:
        state = Path(tmp)
        root = state / "資料"
        root.mkdir()
        save(root / "共通.docx", "親の資料")
        folders = AccountFolders(root)
        admin = account("admin")
        with server(state, admin, folders=folders) as base, login(base, admin) as manager:
            users = [account("keep"), account("erase")]
            ids = [request(manager, base+"/auths/add", user)["id"] for user in users]
            group = request(manager, base+"/groups/create", {"name": GROUP, "description": "終了時に整理"})
            request(manager, base+"/groups/id/"+group["id"]+"/users/add", {"user_ids": ids[1:]})
            markers = ["保存用だけ", "削除用だけ"]
            for uid, text in zip(ids, markers):
                save(folders.home(uid)/"手順.docx", text)
            # この一時環境内だけで検索モデルの利用権を付与する。
            request(manager, base+"/models/create", {
                "id": "manual-search:local", "name": "資料検索", "params": {}, "meta": {},
                "access_grants": [dict(principal_type="user", principal_id=uid, permission="read") for uid in ids]})
            url = base.removesuffix("/api/v1")
            for i in (0, 1, 0):
                with login(base, users[i]) as client:
                    client.headers[USER_HEADER] = ids[1-i]
                    text = ask(client, url, "E102")
                    assert markers[i] in text and markers[1-i] not in text and "親の資料" not in text, text
            assert not any(m in ask(manager, url, "E102") for m in markers)
            print("自動削除用・保存用・管理者の検索分離、親の資料の除外、切替 OK")


if __name__ == "__main__":
    main()
