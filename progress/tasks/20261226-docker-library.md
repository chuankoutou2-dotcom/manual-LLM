---
status: done
owner: codex
updated: 2026-12-26 05:56 UTC
branch: codex/docker-library
started: 2026-12-26 05:45 UTC
base: 2b40d68eca95d942d8799535edb6ee81ca8c70a8
---

# Docker 経由の閲覧資料管理

## 目的と完成条件

- [x] 専用コンテナで外部フォルダーの資料を参照・更新し、Ollama と分離する。
- [x] 画面で本人の資料を追加、更新、退避、復元。権限と変更前の確認を実装。
- [x] 更新時の差分読み取り、試験、Windows での使用説明。

## 触る範囲

- 対象ファイルと対象外: workspace/manual-ocr の資料管理、起動、画面、検索、OCR、操作履歴、テストと説明。実機と本物の資料は対象外。
- 予定機能と工程: バインドマウント、資料管理処理、承認、ブラウザー画面、試験。
- 検証方法と期待結果: 合成文書を用いた権限分離、競合・復元試験、Compose と画面の確認。
- 依存タスク・前提・競合確認: 兼用 PC 対応版を起点。全枝照合、競合なし。

## 記録

### 2026-12-26 05:45 UTC [codex] 未完成：Dockerからの閲覧資料管理と画面統合を宣言

- 完了・作業中・未着手: 対象と担当確認。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: 開始宣言のみ。一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの 2b40d68 からの変更を含む。git fetch、git ls-remote、git grep、docker image ls。
- 検証済みの結果と未検証項目: 競合なし。ローカルのコンテナイメージなし。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 残件は次の操作を参照。
- 次の具体的操作・再開時の注意: 資料の保存処理、Docker 連携とテストを追加。
- 最後に確認したコミットID・リモート反映状況: 2b40d68eca95d942d8799535edb6ee81ca8c70a8 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-26 05:50 UTC [codex] 未完成：ネットワークを持たない資料管理・OCRコンテナと本人承認APIを実装

- 完了・作業中・未着手: 管理処理・権限・差分読み取り・OCR・Docker の単体確認を完了。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: workspace/manual-ocr/library/.dockerignore workspace/manual-ocr/library/Dockerfile workspace/manual-ocr/library/compose.yaml workspace/manual-ocr/library/__init__.py workspace/manual-ocr/library/store.py workspace/manual-ocr/library/bridge.py workspace/manual-ocr/library/routes.py workspace/manual-ocr/account_folders.py workspace/manual-ocr/browser_login.py workspace/manual-ocr/folder_access.py workspace/manual-ocr/manual_search.py workspace/manual-ocr/operations.py workspace/manual-ocr/reader.py workspace/manual-ocr/start_ui.py workspace/manual-ocr/test_library.py。一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの cb485ef からの変更を含む。manual-ocr で docker compose -f library/compose.yaml up -d --build、python -m unittest test_library test_account_folders test_models test_operations test_shared_pc test_search test_web_search test_retention、合成資料で bridge.call を実行。
- 検証済みの結果と未検証項目: 47件合格。コンテナ内でのファイル読み取り権限を修正。日本語 OCR、追加・更新・退避・復元の原本一致を確認。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 残件は次の操作を参照。
- 次の具体的操作・再開時の注意: 自分の資料の操作画面を実装して試験。
- 最後に確認したコミットID・リモート反映状況: cb485ef3ea19f5b48f89cd08994307e9780d71c3 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-26 05:56 UTC [codex] Docker経由の資料管理画面と承認・復元の操作手順を追加し、3種類の権限を検証

- 完了・作業中・未着手: 本人別の資料管理、確認画面、ドラッグ＆ドロップ、旧版保管、合成資料の画面例と手順を作成。
- 機能別の実装済み／未実装、完成／未完成: 実装と試験、説明を完了。
- 変更ファイルと理由・未保存範囲: workspace/manual-ocr/.gitignore workspace/manual-ocr/README.md workspace/manual-ocr/account/account.css workspace/manual-ocr/account/account.html workspace/manual-ocr/account/files.js workspace/manual-ocr/account/library.js workspace/manual-ocr/browser_login.py workspace/manual-ocr/library/routes.py workspace/manual-ocr/test_library.py workspace/manual-ocr/check_library.py workspace/manual-ocr/guide/library.png workspace/manual-ocr/library/README.md。一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの a5dbcea からの変更を含む。manual-ocr で MANUAL_DOCKER_LIBRARY=1、試験用 MANUAL_LIBRARY と Chromium を使用。python -m unittest discover、python check_library.py、python check_personal_files.py、docker compose -f library/compose.yaml config --quiet。
- 検証済みの結果と未検証項目: 110件合格。ドロップ試験は画面の読み込みを待つよう修正し成功。管理者の取消・更新・復元・退避、保存用の追加と検索、自動削除用の拒否、Word 編集と画像整理を確認。別途 Docker 経由で64 MiB の Word の一致とマウント不一致の拒否を確認。試験用コンテナ2個のみ停止済み。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 実機での確認は導入許可後。
- 次の具体的操作・再開時の注意: 導入指示後に Windows の Docker Desktop と非機密テスト用フォルダーで実機確認。
- 最後に確認したコミットID・リモート反映状況: a5dbcea099ac6a732b2edf1f1a8cd4b1ad0253a8 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

## 連絡

- 他業務と共用、Windows 導入保留。業務資料の送信禁止。

## 引き継ぎ

- 残っていること: 実機での動作確認。
- 次にすること: 導入指示後に Windows の Docker Desktop と非機密テスト用フォルダーで実機確認。
- 注意点: 指示までWindows導入禁止。mainへの統合は別途判断。
