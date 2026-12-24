---
status: done
owner: codex
updated: 2026-12-24 00:36 UTC
branch: codex/manual-ocr-webui
---

# 画像入りマニュアルの読み取りと Open WebUI 連携

## 目的と完成条件

- 目的: 日本語と英数字を含む資料を端末内で読み取る。
- [x] 確定した要件と未決定の項目を日本語で整理する。
- [x] 合成した Word・PDF 資料で、本文と画像内の文字、出典位置が Open WebUI に入ることを検証する。
- [x] 導入手順、制約、実機で必要な確認を記す。

## 触る範囲

- `docs/README.md`、`docs/decisions/20261224-manual-ocr-webui.md`、`docs/references/manual-ocr-webui.md`
- `workspace/manual-ocr/`、この進捗ファイル

## 記録

- 2026-12-24 00:28 UTC [codex] リモートと手元の進捗を確認。作業中の他タスクなし。クラウドの Tesseract 5.5.0 と日本語データで合成画像の「電源ボタンを押す E102」を確認。

- 2026-12-24 00:32 UTC [codex] 最初の確認用 UI がポート 8080 を使用していたため、自分で起動したプロセスを終了。専用の一時環境で起動し、ログインと資料取り込みを API で確認。
- 2026-12-24 00:36 UTC [codex] クラウド Linux、Python 3.12.14。workspace/manual-ocr で README の uv venv、uv pip install を新しい仮想環境で実行。uv pip check で不整合なし。prepare_languages.py は初回と再実行で両方の言語の照合に成功。
- 2026-12-24 00:36 UTC [codex] `python -m unittest -v test_reader` は5件すべて成功。`python check_webui.py` は合成した DOCX・PDF・PNG 全3形式で Open WebUI の保存内容を確認。設定上のオフラインモード有効、Web 検索とコード実行無効を確認。文書の相対リンクを確認。
- 2026-12-24 00:36 UTC [codex] uv pip compile で Windows 向けの依存関係を解決。Windows 上での起動・操作、実資料、AI の回答、通信遮断下の挙動は未検証。

## 連絡

- 2026-12-24 00:28 UTC [利用者 → codex] GitHub 専用ブランチへの送信を承認。main への反映は別途確認。

## 引き継ぎ

- 残っていること: 実機での確認、利用者によるモデル選定、main への反映判断
- 次にすること: Windows で非機密の短い資料を使って読み取りを確認する。
- 注意点: 機密資料、モデル、利用者データは Git に含めない。
