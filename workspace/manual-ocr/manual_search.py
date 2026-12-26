"""指定フォルダー直下だけの、メモリ内の資料検索。"""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import re
import unicodedata

import local_models
from reader import EXTENSIONS, OCR_MESSAGES, byte_limit, sections

NOT_FOUND = "指定した資料に該当箇所が見つかりませんでした。"
MAX_QUESTION = 500
MAX_HITS = 4


@dataclass(frozen=True)
class Passage:
    filename: str
    location: str
    text: str


def terms(text):
    """型番は分割せず、日本語は空白の揺れを吸収して隣り合う2文字で探す。"""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=[ぁ-ヿ一-鿿])\s+(?=[ぁ-ヿ一-鿿])", "", text)
    for word in re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*|[ぁ-ヿ一-鿿]+", text):
        if word.isascii():
            yield word
        else:
            for i in range(len(word) - 1):
                pair = word[i:i + 2]
                if not re.fullmatch("[ぁ-ん]{2}", pair):
                    yield pair


def passages(path):
    with path.open("rb") as source:
        raw = source.read(byte_limit(path.suffix) + 1)
    for label, text in sections(raw, path.suffix):
        if "OCR" in label and text in OCR_MESSAGES:
            continue
        # 長いページは境界の用語が落ちないよう、少し重ねる。
        for start in range(0, len(text), 420):
            yield Passage(path.name, label, text[start:start + 500])
            if start + 500 >= len(text):
                break


class Index:
    def __init__(self, folder, cache=None):
        if (folder.drive.startswith("\\\\") or folder.is_symlink()
                or folder.is_junction() or not folder.is_dir()):
            raise ValueError("資料用の通常のフォルダーを指定してください。")
        self.passages = []
        self.postings = defaultdict(list)
        self.files = 0
        self.skipped = []
        for path in sorted(folder.iterdir()):
            if (path.suffix.lower() not in EXTENSIONS or path.name.startswith((".", "~$"))
                    or path.is_symlink() or path.is_junction() or not path.is_file() or path.stat().st_nlink != 1):
                continue
            try:
                st = path.stat()
                stamp = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
                if cache is not None and path.name in cache and cache[path.name][0] == stamp:
                    parts = cache[path.name][1]
                else:
                    parts = list(passages(path))
                    if cache is not None:
                        cache[path.name] = (stamp, parts)
            except Exception as error:
                # 破損したファイルから途中まで読めた断片も採用しない。
                self.skipped.append((path.name, type(error).__name__))
                continue
            if not parts:
                self.skipped.append((path.name, "読み取り可能な文字なし"))
                continue
            self.files += 1
            for part in parts:
                index = len(self.passages)
                self.passages.append(part)
                for term, count in Counter(terms(part.text)).items():
                    self.postings[term].append((index, count))
        if not self.passages:
            raise ValueError(f"検索できる資料がありません。読み取り不可 {len(self.skipped)} 件。")

    def search(self, question):
        query = re.sub("について|を教えて|ください|を説明して", " ", question)
        words = set(terms(query))
        # 「E102」と「E1020」の取り違えを防ぐ。存在しない型番なら他の語だけで答えない。
        codes = {word for word in words if re.search("[a-z]", word) and re.search("[0-9]", word)}
        scores = Counter()
        matched = Counter()
        code_hits = Counter()
        for word in sorted(words):
            entries = self.postings.get(word, ())
            if not entries and word in codes:
                return []
            weight = math.log1p(len(self.passages) / (1 + len(entries)))
            for index, count in entries:
                scores[index] += weight * (1 + math.log(count))
                matched[index] += 1
                if word in codes:
                    code_hits[index] += 1
        # 同じ画像が何度も登場しても、他のファイルの結果を押し出さない。
        seen = set()
        hits = []
        for idx in sorted(scores, key=lambda i: (-scores[i], i)):
            if code_hits[idx] != len(codes) or (not codes and matched[idx] < math.ceil(len(words) * 0.35)):
                continue
            part = self.passages[idx]
            key = (part.filename, part.text)
            if key not in seen:
                seen.add(key)
                hits.append(part)
            if len(hits) == MAX_HITS:
                break
        return hits


def literal(text):
    # 抜粋に含まれるリンク、画像タグ、Markdown をチャット上で実行・展開しない。
    return "```text\n" + text.replace("`", "｀") + "\n```"


def answer(index, question, generate=False):
    question = question.strip()
    if not question or len(question) > MAX_QUESTION:
        return f"質問を1〜{MAX_QUESTION}文字で入力してください。"
    hits = index.search(question)
    if not hits:
        return NOT_FOUND
    intro = "関連箇所を表示します（検索のみ）。"
    references = list(enumerate(hits, 1))
    if generate:
        # モデルへの入力は質問と候補本文のみ。ファイル名・位置は元の索引から表示する。
        try:
            result = local_models.summarize(question, [hit.text for hit in hits])
            ids = result["sources"]
            if not isinstance(ids, list) or any(type(n) is not int or not 1 <= n <= len(hits) for n in ids):
                raise ValueError("不正な出典番号")
            if not ids:
                return NOT_FOUND
            summary = result["answer"]
            if not isinstance(summary, str) or not summary.strip():
                raise ValueError("空の回答")
            references = [(n, hits[n - 1]) for n in dict.fromkeys(ids)]
            intro = "回答案（下の原文と照合してください）\n\n" + literal(summary.strip())
        except (ValueError, TypeError, KeyError):
            intro = "回答を確認できませんでした。検索した箇所のみ表示します。"
    excerpts = [literal(f"[{n}] {hit.filename}  {hit.location}\n{hit.text}") for n, hit in references]
    return "\n\n".join([intro, *excerpts])
