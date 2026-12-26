---
status: done
owner: codex
updated: 2026-12-26 09:21 UTC
branch: codex/wsl-bundle
started: 2026-12-26 09:07 UTC
base: 0fc08b2c3e6a626dda1b43a4378ceef0e04e3f42
---

# WSL の Docker Engine 向け移行キット

## 目的と完成条件

- 目的: 実機に触れずに単独の Docker Engine で使う準備を進める。
- [x] アプリ・OCR・資料管理をコンテナから利用できる構成を用意する
- [x] CDI による GPU 指定と外部通信制限を設定しクラウドで可能な試験を行う
- [x] 移行用キットと日本語の手順を用意し、未検証範囲を明記する

## 触る範囲

- 対象ファイルと対象外: workspace/manual-ocr/、workspace/wsl-bundle/、outputs/wsl-bundle/。実機、モデル、実資料は対象外。
- 予定機能と工程: Docker 対応、分離、検証、配布用ファイル作成。
- 検証方法と期待結果: 回帰試験とクラウドの Docker で、分離と起動を確認。
- 依存タスク・前提・競合確認: 全枝取得・照合、作業中の競合なし。docker-first の続き。

## 記録

### 2026-12-26 09:07 UTC [codex] WSL 向け移行準備の担当範囲を宣言

- 完了・作業中・未着手: WSL 向け移行準備の担当範囲を宣言
- 機能別の実装済み／未実装、完成／未完成: 競合なし。開発は未着手
- 変更ファイルと理由・未保存範囲: 進捗ファイルで担当範囲を宣言。実機データなし。
- 試験名・実行場所・コマンド・対象版: クラウドで git fetch、git ls-remote、git grep
- 検証済みの結果（成功・失敗・スキップ）と未検証項目: 競合なし。開発は未着手。実機と実モデルは未検証。
- 発見した不具合・修正・未解決事項: 実機固有の動作確認は別工程。
- 次の具体的操作・再開時の注意: 既存の起動処理と Docker ビルドを確認
- 最後に確認したコミットID・リモート反映状況: 0fc08b2c3e6a626dda1b43a4378ceef0e04e3f42 を確認。本記録は同時に作業枝へ送信し照合する。
- 中断理由・再開条件・担当交代の承認根拠: 中断・交代なし。

### 2026-12-26 09:12 UTC [codex] コンテナ内で資料管理とOCRを動かし専用の通信経路を追加

- 完了・作業中・未着手: コンテナ内で資料管理とOCRを動かし専用の通信経路を追加
- 機能別の実装済み／未実装、完成／未完成: 111件成功。初回はクラウドのCPU上限で起動できず4に修正。統合検証中
- 変更ファイルと理由・未保存範囲: workspace/manual-ocr/browser_login.py workspace/manual-ocr/library/bridge.py workspace/manual-ocr/start_ui.py workspace/manual-ocr/test_shared_pc.py workspace/wsl-bundle/.dockerignore workspace/wsl-bundle/Dockerfile workspace/wsl-bundle/compose.yaml workspace/wsl-bundle/ai.yaml workspace/wsl-bundle/relay.py workspace/wsl-bundle/entry.py workspace/wsl-bundle/launch.py workspace/wsl-bundle/check_container.py。実機データなし。
- 試験名・実行場所・コマンド・対象版: クラウドで python -m unittest discover、Docker 29 で docker build、launch.py check の両構成
- 検証済みの結果（成功・失敗・スキップ）と未検証項目: 111件成功。初回はクラウドのCPU上限で起動できず4に修正。統合検証中。実機と実モデルは未検証。
- 発見した不具合・修正・未解決事項: 実機固有の動作確認は別工程。
- 次の具体的操作・再開時の注意: 実際のコンテナとブラウザーを使った確認、移行キットの作成
- 最後に確認したコミットID・リモート反映状況: 4edcad5cbe90443f1e1616b72cf10422bdf97c8e を確認。本記録は同時に作業枝へ送信し照合する。
- 中断理由・再開条件・担当交代の承認根拠: 中断・交代なし。

### 2026-12-26 09:18 UTC [codex] 起動時の権限と静的ファイル保存先を修正し移行キットの照合と手順を追加

- 完了・作業中・未着手: 起動時の権限と静的ファイル保存先を修正し移行キットの照合と手順を追加
- 機能別の実装済み／未実装、完成／未完成: UID・読取専用領域・ログ圧縮設定を修正。画面操作、外部経路なし、履歴整理、Word計測2→1、読戻しID一致、AI構成の解釈成功。画像本体はクラウドに別保管
- 変更ファイルと理由・未保存範囲: workspace/manual-ocr/start_ui.py workspace/wsl-bundle/Dockerfile workspace/wsl-bundle/README.md workspace/wsl-bundle/ai.yaml workspace/wsl-bundle/check_container.py workspace/wsl-bundle/compose.yaml workspace/wsl-bundle/launch.py workspace/wsl-bundle/load_image.py workspace/wsl-bundle/package.py。実機データなし。
- 試験名・実行場所・コマンド・対象版: クラウドで docker build、check_container.py、docker image save と load、package.py、load_image.py、launch.py check
- 検証済みの結果（成功・失敗・スキップ）と未検証項目: UID・読取専用領域・ログ圧縮設定を修正。画面操作、外部経路なし、履歴整理、Word計測2→1、読戻しID一致、AI構成の解釈成功。画像本体はクラウドに別保管。実機と実モデルは未検証。
- 発見した不具合・修正・未解決事項: 実機固有の動作確認は別工程。
- 次の具体的操作・再開時の注意: 配布版での再試験、手順書のレイアウト確認、納品
- 最後に確認したコミットID・リモート反映状況: ecea2fa8e13244bca8a1b305e491174da8b36034 を確認。本記録は同時に作業枝へ送信し照合する。
- 中断理由・再開条件・担当交代の承認根拠: 中断・交代なし。

### 2026-12-26 09:21 UTC [codex] WSL移行キットと5ページの手順書を納品しクラウド検証結果を記録

- 完了・作業中・未着手: WSL移行キットと5ページの手順書を納品しクラウド検証結果を記録
- 機能別の実装済み／未実装、完成／未完成: クラウド移行準備完了。111件・配布版統合試験・模擬AI・異常系成功。1.35GBのアプリ本体はGitHubに含めずクラウドで個別保管
- 変更ファイルと理由・未保存範囲: workspace/wsl-bundle/VERIFY.md outputs/wsl-bundle/manual-wsl-1.tar.gz outputs/wsl-bundle/manual-wsl-1.tar.gz.sha256 outputs/wsl-bundle/wsl-guide.docx outputs/wsl-bundle/wsl-guide.pdf。実機データなし。
- 試験名・実行場所・コマンド・対象版: クラウドで python -m unittest discover、package.py、sha256sum -c、配布版 check_container.py、模擬AI接続、PDFとWordの全5頁確認。詳細は workspace/wsl-bundle/VERIFY.md
- 検証済みの結果（成功・失敗・スキップ）と未検証項目: クラウド移行準備完了。111件・配布版統合試験・模擬AI・異常系成功。1.35GBのアプリ本体はGitHubに含めずクラウドで個別保管。実機と実モデルは未検証。
- 発見した不具合・修正・未解決事項: 実機固有の動作確認は別工程。
- 次の具体的操作・再開時の注意: 実機への導入は利用者の指示後に別工程として実施。実モデル・GPUと実資料を検証する
- 最後に確認したコミットID・リモート反映状況: 582dadfcaba2de972dfa10ad75a44bf65e1ae4d4 を確認。本記録は同時に作業枝へ送信し照合する。
- 中断理由・再開条件・担当交代の承認根拠: 中断・交代なし。

## 連絡

- 実機を使わない作業のみ許可済み。

## 引き継ぎ

- 残っていること: 実機への導入は利用者の指示後に別工程として実施。実モデル・GPUと実資料を検証する
- 次にすること: 実機への導入は利用者の指示後に別工程として実施。実モデル・GPUと実資料を検証する
- 注意点: 実機への操作・インストールは明示指示まで禁止。
