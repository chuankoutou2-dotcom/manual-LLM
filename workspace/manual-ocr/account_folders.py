"""Open WebUI の利用者 ID ごとに資料の保存先と検索範囲を分ける。"""
from pathlib import Path
from uuid import UUID

import manual_search
from reader import EXTENSIONS
from word_document import _local

USER_HEADER = "X-Manual-User"


def normal(path):
    return (not path.is_symlink() and not path.is_junction() and path.is_file()
            and path.stat().st_nlink == 1 and not path.name.startswith((".", "~$")))


def files(folder, extensions):
    _local(folder)
    return {p.name: p for p in sorted(folder.iterdir()) if p.suffix.lower() in extensions and normal(p)}


def configured_folders(override, config):
    """起動時の指定を優先し、未指定なら PC の設定を読み取る。"""
    if override is not None:
        return AccountFolders(override)
    _local(config)
    try:
        info = config.stat()
    except FileNotFoundError:
        return None
    if not config.is_file() or info.st_nlink != 1 or info.st_size > 16384:
        raise ValueError("private/documents.txt は通常のテキストファイルにしてください。")
    try:
        value = config.read_text(encoding="utf-8-sig").strip()
    except UnicodeDecodeError as error:
        raise ValueError("private/documents.txt を UTF-8 で保存してください。") from error
    if len(value.splitlines()) != 1 or "\x00" in value or not Path(value).is_absolute():
        raise ValueError("private/documents.txt に資料の親フォルダーの絶対パスを1行で指定してください。")
    return AccountFolders(value)


class AccountFolders:
    def __init__(self, root):
        self.root = Path(root).absolute()
        _local(self.root)
        if ".." in self.root.parts or not self.root.is_dir() or self.root == self.root.parent:
            raise ValueError("アカウント別の資料を置く親フォルダーを確認してください。")
        self.cached = self.index = None
        self.parts = {}

    def home(self, user_id):
        # ID は Open WebUI が発行。表示名や利用者から渡されたパスは使わない。
        if not isinstance(user_id, str) or len(user_id) != 36 or str(UUID(user_id)) != user_id:
            raise ValueError("本人の資料フォルダーを確認できません。")
        folder = self.root / user_id
        for directory in (folder, folder / "画像"):
            _local(directory)
            directory.mkdir(exist_ok=True, mode=0o700)
        return folder

    def lookup(self, user_id):
        # LocalSearch が直列で実行する。所有者やファイルの状態が変わったら作り直す。
        folder = self.home(user_id)
        stamps = []
        for path in files(folder, EXTENSIONS).values():
            st = path.stat()
            stamps.append((path.name, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
        key = (user_id, stamps)
        if self.cached != key:
            # 本人の変更がないファイルだけ OCR 結果を再利用し、削除済みの資料は保持しない。
            previous = self.parts if self.cached and self.cached[0] == user_id else {}
            self.parts = {n: previous[n] for n, *stamp in stamps
                          if n in previous and previous[n][0] == tuple(stamp)}
            self.cached = self.index = None
            self.index = manual_search.Index(folder, self.parts)
            self.cached = key
        return self.index
