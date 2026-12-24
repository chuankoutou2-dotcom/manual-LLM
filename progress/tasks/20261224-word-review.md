---
status: in_progress
owner: codex
updated: 2026-12-24 01:34 UTC
branch: codex/word-review
---

# Word の変更前確認と別名保存

## 目的と完成条件

- 目的: 既存の画像入り Word 文書を、原本を上書きせずに修正する。
- [x] 本文・表内の段落を選び、手入力またはローカル AI で修正案を作れる。
- [x] 原本・変更前後・保存先を表示し、承認前とキャンセル時に書き込まない。
- [x] 承認時に原本を再確認し、バックアップと別名の編集済み文書を作成・検証する。
- [ ] 合成文書で画像・書式の保持、原本変更、二重承認などを検証し、使い方を記載する。

## 触る範囲

- `workspace/manual-ocr/`、`docs/references/manual-ocr-webui.md`、この進捗ファイル

## 記録

- 2026-12-24 01:25 UTC [codex] 手元・リモートで競合する作業がないことを確認。資料検索版 ea6afd6 から分岐。
- 2026-12-24 01:29 UTC [codex] 原本確認と別名保存を実装。.venv/bin/python -m unittest -v test_word で8件成功。差分確認中・取消時の無書き込み、原本変更時の中断、二重承認の拒否、画像・表・書式とバックアップの保持を検証。
- 2026-12-24 01:34 UTC [codex] Word 用の確認画面とローカル Qwen3 14B への修正依頼を実装。`node --check review/review.js`、`.venv/bin/python -m unittest -v`（28件）、`uv pip check --python .venv/bin/python` が成功。`check_review.py` は導入済み Playwright と Chromium で画面幅1280・390の両方で成功。手入力と模擬提案、確認の取消、再確認後の別名保存を確認。`.venv/bin/python check_search.py` も検索単独・模擬回答付き両方で成功。

## 連絡

- 2026-12-24 01:25 UTC [codex] 利用者の指示まで Windows PC への導入は保留。クラウドでは合成資料・模擬 AI だけで確認する。

## 引き継ぎ

- 残っていること: 画面例と手順書。
- 次にすること: 操作方法と検証範囲を文書化する。
- 注意点: Word 文書や認証情報を Git に入れない。
