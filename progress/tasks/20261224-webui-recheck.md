---
owner: codex
status: done
branch: codex/webui-recheck
started: 2026-12-24 04:44 UTC
updated: 2026-12-24 04:46 UTC
base: e0a8a587c15f3da8b31a50be450448c79dda1a4f
---

# 統合後の Open WebUI 再検証

## 目的と完成条件
main の workspace/manual-ocr で実サーバーを起動し check_webui.py、check_models.py、check_search.py の取り込み・モデル転送・検索の結果を確認する。Word 校正との同時起動も調べる。

## 触る範囲
当記録と一時環境のみ。既存の Python 3.12、Tesseract、固定依存を使う。実モデル、実資料、Windows、アプリ変更、main への反映は対象外。

## 記録
- 2026-12-24 04:44 UTC [codex] 全枝の競合なし。基点は origin/main 一致。未検証。次は依存導入、合成データ試験、結果照合。

- 2026-12-24 04:45 UTC [codex] workspace/manual-ocr で Python 3.12 一時環境に uv pip install --torch-backend cpu -r requirements-test.txt。Open WebUI 0.14.3、uv pip check 229件整合。python check_webui.py は認証、オフライン設定、DOCX・PDF・PNG・PPTX の OCR 成功。次はモデル転送・検索・Word 同時起動。 前回 2082ff1 はリモート一致。今回も送信後に照合。

- 2026-12-24 04:46 UTC [codex] python check_models.py と python check_search.py が正常終了。模擬 Ollama の初期選択・画像と本文の振り分け、検索のみと模擬回答ありの両方で出典・該当なし・候補本文限定を確認。次は Word 同時起動と編集後再取込。 前回 8dc3f6d はリモート一致。今回も送信後に照合。

- 2026-12-24 04:46 UTC [codex] 一時試験 PYTHONPATH=. python /tmp/ui-verify/combined.py 成功。review_server と check_webui.main を同時起動し、合成 DOCX の段落1と2枚目を変更、承認前未保存と原本・バックアップ一致を確認。編集済みを files API に再投入し、段落1の新本文、段落2の E102、段落3の A37、段落4の E305 を確認。試験用スクリプトは一時環境限定。全予定試験完了、未解決なし。実機・実モデル・ブラウザ操作は今回未検証。 前回 22482ef はリモート一致。今回も送信後に照合。

## 連絡
- AI は模擬応答を使用する。

## 引き継ぎ
- 作業枝の最新記録とリモートを照合し、残った試験から再開。
