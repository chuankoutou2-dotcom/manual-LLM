---
status: done
owner: codex
updated: 2026-12-24 01:22 UTC
branch: codex/manual-search
---

# Open WebUI から手元の複数資料を検索する

## 目的と完成条件

- 目的: 画像入り資料の読み取り試作に、指定フォルダーの資料を根拠に回答する機能を追加する。
- [x] 資料名とページ・段落・スライド番号を示し、該当なしも扱う。
- [x] モデルなしで検索でき、接続時は関連箇所と質問をローカルの文章用モデルに渡せる。
- [x] 合成資料と模擬 Ollama を使い、実際の Open WebUI 経由で検証する。
- [x] 使い方、制約、未検証の事項を引き継ぐ。

## 触る範囲

- `workspace/manual-ocr/`、`docs/references/manual-ocr-webui.md`、この進捗ファイル

## 記録

- 2026-12-24 01:15 UTC [codex] 手元とリモートの進捗を確認。競合する作業なし。既存の codex/manual-ocr-webui の 897be3c から分岐。
- 2026-12-24 01:21 UTC [codex] workspace/manual-ocr で `.venv/bin/python -m unittest -v` は16件すべて成功。範囲外リンク、壊れたファイル、誤った出典、型番の部分一致、再読み込みを含む。`uv pip check --python .venv/bin/python` は依存関係に不整合なし。
- 2026-12-24 01:21 UTC [codex] `.venv/bin/python check_search.py` は検索のみと模擬回答ありの両方で成功。Open WebUI 0.14.3 のチャット API で「Ｅ１０２ の対処方法を教えて」に対し、合成 Word 段落2・PowerPoint スライド1・PDF 1ページの画像内から「電源ボタンを押す E102」を取得。「エラー E999 の手順を教えて」は該当なし。模擬 Ollama にはヒット時だけ質問と関連本文を渡した。
- 2026-12-24 01:21 UTC [codex] `.venv/bin/python check_webui.py` と `.venv/bin/python check_models.py` も成功。DOCX・PDF・PNG・PPTX を取り込み、模擬接続時の2モデルの選択と転送を確認。
- 2026-12-24 01:22 UTC [codex] 使い方、検索手法、履歴の注意、実機未検証を文書化。相対リンクと git diff --check を確認。

## 連絡

- 2026-12-24 01:15 UTC [codex] Windows PC への導入は利用者の指示まで保留。クラウドでは合成資料のみ使用。

## 引き継ぎ

- 残っていること: 実モデルの回答品質・速度、Windows での動作、通信を遮断した状態での検証。
- 次にすること: 次の開発候補は Word の差分表示と事前承認後の別名保存。main への反映は利用者の承認待ち。
- 注意点: 資料・索引・モデル・認証情報は Git に含めない。
