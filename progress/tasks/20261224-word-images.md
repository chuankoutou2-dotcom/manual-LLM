---
status: done
owner: codex
updated: 2026-12-24 04:38 UTC
branch: codex/word-images
---

# Word の画像差し替え

## 目的と完成条件

- 目的: マニュアルで選んだ箇所の画像だけを、利用者が確認後に差し替える。
- [x] 画像を一覧から選べる。Tesseract で画像内の文字を検索し、必要に応じてローカルの画像用 AI で候補を確認できる。
- [x] 新旧の画像と対象位置、保存先を表示し、既存の承認・バックアップ・別名保存に統合する。
- [x] 同一画像の別の出現箇所を変えず、元の表示枠を保持する。取消、承認、再確認と本文の同時編集を合成文書で検証する。
- [x] 操作方法、制限と検証結果を記録する。

## 触る範囲

- `workspace/manual-ocr/`、`docs/references/manual-ocr-webui.md`、この進捗ファイル

## 記録

- 2026-12-24 01:40 UTC [codex] 手元とリモート各ブランチで競合する作業がないことを確認。Word の校正版 a848b41 から分岐。
- 2026-12-24 04:22 UTC [codex] 再実装開始。人間の指示で同じ担当・範囲を継続。旧差分は回収不能。本文校正に依存。次は保存処理調査→配置別編集→画面→合成文書の単体・ブラウザ試験。未実装・未検証。Windows、実資料、main は対象外。 前回 c255a3f はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:22 UTC [codex] 調査・設計完了。word_document の承認案に配置別 PNG を保持し、既存の画像部品を残して新しい関連を選択箇所だけに設定する。reader と local_models を再利用。次は保存と API、画面・試験は未着手。 前回 01e18a4 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:24 UTC [codex] 未完成・配置別保存。word_images.py で配置と余白処理、word_document.py で承認と関連追加。workspace/manual-ocr で .venv/bin/python -m unittest test_word test_review は依存不足を解消後12件成功。次は API と画面。画像保存は未検証。 前回 a6ccda3 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:24 UTC [codex] 未完成・画像APIと試験。word_review と local_models に OCR・質問・プレビューを追加。test_word_images を追加し .venv/bin/python -m unittest test_word_images test_word test_review は16成功1失敗。RGB と RGBA の符号化比較が原因。次は画素と承認済みPNGの照合に修正。UI未着手。 前回 fbeaf77 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:24 UTC [codex] 未完成・画素照合修正。test_word_images で全画素と確認案を照合。前記17件再実行成功。次は画面実装、OCR・画面操作未検証。 前回 fb6219a はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:26 UTC [codex] 未完成・画像画面。review/ の HTML・CSS・JS と word_review に画像タブ、検索、比較、拡大、取消と質問を追加。node --check review/review.js と CHROMIUM_PATH=/usr/bin/chromium .venv/bin/python check_review.py で既存本文操作2幅成功。次は画像ブラウザ試験。 前回 ead6ec8 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:26 UTC [codex] 画像画面の検証成功。check_word_images.py を追加。workspace/manual-ocr で CHROMIUM_PATH=/usr/bin/chromium .venv/bin/python check_word_images.py は1280・390幅とも OCR「電源ボタンを押す E102」、模擬質問、比較拡大、取消再確認、本文同時保存と画素照合成功。次は回帰試験・説明。実機と実モデルは未検証。 前回 042aa2e はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:27 UTC [codex] 回帰試験と上限確認。workspace/manual-ocr で .venv/bin/python -m unittest discover は33件成功。確認で追加PNGにより50 MiBを超えた出力が再読込不能になる可能性を発見。次は保存前の拒否と境界試験、手順書。 前回 0f05e27 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:27 UTC [codex] 出力上限の修正。word_document.py に編集後のサイズ確認、test_word_images.py に保存前拒否の境界試験を追加。word_images.py の関連参照も確認。 .venv/bin/python -m unittest discover は34件成功。次は操作案内と最終照合。 前回 6a37f25 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:28 UTC [codex] 操作手順を整備。workspace/manual-ocr/README.md と docs/references/manual-ocr-webui.md に手順・対応形式・元画像残存の注意を追加。画像のみの合成文書を .venv/bin/python の Playwright で390幅・AIなしで別名保存成功。次は最終ブラウザ再試験。 前回 483b022 はリモート一致。今回分は送信後に照合。
- 2026-12-24 04:28 UTC [codex] 再実装完了・レビュー待ち。最終版で workspace/manual-ocr から CHROMIUM_PATH=/usr/bin/chromium を設定し .venv/bin/python check_review.py と .venv/bin/python check_word_images.py が各1280・390幅で成功。進捗のみ更新。未検証は引き継ぎ欄参照。 前回 2a96f83 はリモート一致。今回分は送信後に照合。

- 2026-12-24 04:38 UTC [codex] 依頼者の main 統合指示に基づき統合版 7fb6c89（リモート一致）を検証。詳細は 20261224-integration.md。

## 連絡

- 2026-12-24 01:40 UTC [codex] Windows PC への導入は利用者の指示まで保留。クラウドで合成資料と模擬 AI を使う。

## 引き継ぎ

- 残っていること: 実装、検証、手順書。
- 次にすること: 原本の画像を配置ごとに特定し、差し替え時の保存処理を実装する。
- 注意点: 実資料、鍵、モデル本体を Git に含めない。

### 再実装後の引き継ぎ（上記開始時の残作業は完了）

- クラウドで合成文書の実装・検証と操作説明を完了。担当者の指示による再実装で、旧環境のコードは未回収。
- 次は人間のレビュー。許可後に Windows 版 Word で改ページや枠を確認し、実モデルで質問を検証する。未承認の導入や main 統合はしない。
- 元画像の部品は編集後も残る。機密情報の消去用途には使えない。

- 2026-12-24 04:38 UTC 統合試験完了。従来の承認待ちは解除。main 反映は git merge-base --is-ancestor 7fb6c89 origin/main で取得後に確認。Windows と実モデルは別途許可後。
