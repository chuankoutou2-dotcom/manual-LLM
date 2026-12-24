---
status: in_progress
owner: codex
updated: 2026-12-24 00:28 UTC
branch: codex/manual-ocr-webui
---

# 画像入りマニュアルの読み取りと Open WebUI 連携

## 目的と完成条件

- 目的: 日本語と英数字を含む資料を端末内で読み取る。
- [ ] 確定した要件と未決定の項目を日本語で整理する。
- [ ] 合成した Word・PDF 資料で、本文と画像内の文字、出典位置が Open WebUI に入ることを検証する。
- [ ] 導入手順、制約、実機で必要な確認を記す。

## 触る範囲

- `docs/README.md`、`docs/decisions/20261224-manual-ocr-webui.md`、`docs/references/manual-ocr-webui.md`
- `workspace/manual-ocr/`、この進捗ファイル

## 記録

- 2026-12-24 00:28 UTC [codex] リモートと手元の進捗を確認。作業中の他タスクなし。クラウドの Tesseract 5.5.0 と日本語データで合成画像の「電源ボタンを押す E102」を確認。

## 連絡

- 2026-12-24 00:28 UTC [利用者 → codex] GitHub 専用ブランチへの送信を承認。main への反映は別途確認。

## 引き継ぎ

- 残っていること: 実装、検証、文書化
- 次にすること: ローカルの読み取り処理を Open WebUI に接続する。
- 注意点: 機密資料、モデル、利用者データは Git に含めない。
