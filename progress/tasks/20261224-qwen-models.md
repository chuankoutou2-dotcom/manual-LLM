---
status: done
owner: codex
updated: 2026-12-24 01:05 UTC
branch: codex/manual-ocr-webui
---

# 画像用と文章用の2モデルを Open WebUI に設定する

## 目的と完成条件

- 目的: 既存の読み取り試作で Qwen3-VL 8B と Qwen3 14B を切り替えられるようにする。
- [x] モデルの役割と識別名を設定し、未配置時に自動取得しない。
- [x] クラウドで Open WebUI のモデル一覧と振り分けを検証する。
- [x] 仕様、未検証事項、Windows への導入保留を明記する。

- [x] 公式ページで配布情報を照合し、設計書の未確認事項を更新する。

## 触る範囲

- `workspace/manual-ocr/`、`README.md` の前提表、`docs/` の関連文書、この進捗ファイル

## 記録

- 2026-12-24 00:40 UTC [codex] リモートの各ブランチと手元を確認。作業中の他タスクなし。既存の試作と同じ専用ブランチで継続。

- 2026-12-24 00:42 UTC [codex] 配布情報の取得は中継時の HTTP 403 で未完了。配布物の版・ライセンスは未照合。モデル本体は未取得。
- 2026-12-24 00:44 UTC [codex] クラウドの workspace/manual-ocr で `.venv/bin/python -m unittest -v` は8件成功。`.venv/bin/python check_models.py` で Open WebUI 0.14.3 と模擬 Ollama の間のモデル一覧、初期選択、画像と文章の送信先を確認。実モデルによる推論は未検証。
- 2026-12-24 00:46 UTC [codex] `.venv/bin/python check_webui.py` でモデル接続なしでも DOCX・PDF・PNG の取り込みを確認。文書の相対リンクと git diff --check を確認。

- 2026-12-24 01:04 UTC [codex] 利用者による通信設定の適用後、保留していた公式配布情報の確認を再開。今回の更新は `docs/references/manual-ocr-webui.md` とこの記録に限定。

- 2026-12-24 01:05 UTC [codex] クラウドの curl で Ollama と Hugging Face の4ページおよびリンク先のライセンス2件が HTTP 200。Python でページのモデル名、容量、量子化、短縮 ID、用途、Apache License 2.0 の表記と設定・設計書の一致を確認。git diff --check 成功。モデル本体は取得せず、Windows PC の操作なし。

## 連絡

- 2026-12-24 00:40 UTC [利用者 → codex] 2モデルの構成を採用。次の明示的な指示まで Windows PC へのインストールは禁止。

## 引き継ぎ

- 残っていること: モデル本体の完全なダイジェスト、AI の回答・速度、Windows 上の動作は未確認。
- 次にすること: 実機への導入は利用者の明示的な指示があるまで保留。main への反映も未承認。
- 注意点: Windows PC にアクセスしない。モデル本体は取得しない。
