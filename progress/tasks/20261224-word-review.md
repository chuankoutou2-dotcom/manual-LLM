---
status: done
owner: codex
updated: 2026-12-24 01:36 UTC
branch: codex/word-review
---

# Word の変更前確認と別名保存

## 目的と完成条件

- 目的: 既存の画像入り Word 文書を、原本を上書きせずに修正する。
- [x] 本文・表内の段落を選び、手入力またはローカル AI で修正案を作れる。
- [x] 原本・変更前後・保存先を表示し、承認前とキャンセル時に書き込まない。
- [x] 承認時に原本を再確認し、バックアップと別名の編集済み文書を作成・検証する。
- [x] 合成文書で画像・書式の保持、原本変更、二重承認などを検証し、使い方を記載する。

## 触る範囲

- `workspace/manual-ocr/`、`docs/references/manual-ocr-webui.md`、この進捗ファイル

## 記録

- 2026-12-24 01:25 UTC [codex] 手元・リモートで競合する作業がないことを確認。資料検索版 ea6afd6 から分岐。
- 2026-12-24 01:29 UTC [codex] 原本確認と別名保存を実装。.venv/bin/python -m unittest -v test_word で8件成功。差分確認中・取消時の無書き込み、原本変更時の中断、二重承認の拒否、画像・表・書式とバックアップの保持を検証。
- 2026-12-24 01:34 UTC [codex] Word 用の確認画面とローカル Qwen3 14B への修正依頼を実装。`node --check review/review.js`、`.venv/bin/python -m unittest -v`（28件）、`uv pip check --python .venv/bin/python` が成功。`check_review.py` は導入済み Playwright と Chromium で画面幅1280・390の両方で成功。手入力と模擬提案、確認の取消、再確認後の別名保存を確認。`.venv/bin/python check_search.py` も検索単独・模擬回答付き両方で成功。
- 2026-12-24 01:36 UTC [codex] 一時フォルダーで `.venv/bin/python /tmp/word-with-ui.py` を実行し、実際の Open WebUI 0.14.3 と校正画面の同時起動、AI 無効時の修正依頼拒否を確認。使い方と検証範囲を記載し、合成文書の画面例2枚を追加。説明書と設計資料の相対リンク18件、`git diff --check` を確認。

## 連絡

- 2026-12-24 01:25 UTC [codex] 利用者の指示まで Windows PC への導入は保留。クラウドでは合成資料・模擬 AI だけで確認する。

## 引き継ぎ

- 残っていること: Windows 版 Word でのレイアウト確認、実モデルの提案品質と動作速度、通信遮断下での試験。
- 次にすること: 次の開発候補は Web 検索の送信先と検索語を毎回確認し、許可後だけ検索する処理。main への反映は利用者の承認待ち。
- 注意点: 利用者の明示的な指示があるまで Windows PC に導入しない。Word 文書や一時キーを Git に入れない。
