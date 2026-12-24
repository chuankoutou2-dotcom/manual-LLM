"""合成資料と実際の Open WebUI で、検索と模擬回答を確認する。"""
import json
from pathlib import Path
import tempfile

import check_models
import check_webui
from manual_search import Index, NOT_FOUND
from test_reader import sample_docx, sample_image, sample_pdf
from test_search import sample_slides


def ask(client, base, question, stream=False):
    payload = {"model": "manual-search:local", "stream": stream,
               "messages": [{"role": "user", "content": "サンプル以外の過去の会話"},
                            {"role": "assistant", "content": "こんにちは"},
                            {"role": "user", "content": question}]}
    res = client.post(base + "/api/chat/completions", json=payload, timeout=30)
    res.raise_for_status()
    if not stream:
        return res.json()["choices"][0]["message"]["content"]
    chunks = []
    for line in res.iter_lines():
        if line.startswith(b"data: ") and line != b"data: [DONE]":
            choices = json.loads(line[6:]).get("choices")
            if choices:
                chunks.append(choices[0]["delta"].get("content") or "")
    return "".join(chunks)


def check(client, base, generate):
    ids = [item["id"] for item in client.get(base + "/api/models", timeout=10).json()["data"]]
    if not generate and ids != ["manual-search:local"]:
        raise ValueError("検索単独時のモデル一覧が異なります。")
    missing = ask(client, base, "エラー E999 の手順を教えて")
    if NOT_FOUND not in missing:
        raise ValueError("資料にないエラー番号に回答しました。")
    result = ask(client, base, "Ｅ１０２ の対処方法を教えて", stream=True)
    if "E102" not in result or "OCR・要照合" not in result:
        raise ValueError(f"画像の文字または位置が見つかりません。{result!r}")
    if generate:
        if "電源ボタンを押してください。" not in result:
            raise ValueError("模擬回答が正しくありません。")
    elif not all(name in result for name in ("あんない.docx", "説明書.pdf", "点検.pptx")):
        raise ValueError("複数資料からの検索結果が正しくありません。")
    print("資料横断検索、出典、該当なし OK", "模擬回答あり" if generate else "検索のみ")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        image = sample_image()
        (folder / "あんない.docx").write_bytes(sample_docx(image))
        (folder / "説明書.pdf").write_bytes(sample_pdf(image))
        (folder / "点検.pptx").write_bytes(sample_slides(image))
        index = Index(folder)
        check_webui.main(index=index, check_search=lambda client, base: check(client, base, False))
        check_models.main(index, lambda client, base: check(client, base, True))
