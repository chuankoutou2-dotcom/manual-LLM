---
status: done
owner: codex
updated: 2026-12-26 02:46 UTC
branch: codex/network-guide
started: 2026-12-25 18:11 UTC
base: e661b5109557220a99b7e3765458c22f88c90088
---

# 外部通信制限の設定手順書

## 目的と完成条件

- [x] 現行構成での Windows 設定と Docker 側の隔離例を区別する。
- [x] 都度承認の検索、検証、復旧、制限を初心者向けに示す。
- [x] 編集用 Word と印刷用 PDF を作成して照合する。
- [x] 追加依頼の資料別置きについて保存先の継続設定、本人範囲の試験、手順の追記を行う。

## 触る範囲

- 対象ファイルと対象外: workspace/network-guide、outputs/network-guide、本記録と workspace/manual-ocr の README.md、start_ui.py、account_folders.py、test_account_folders.py。追加依頼により起動時の資料設定を含める。PC、Docker、実機設定は変更しない。
- 予定機能と工程: 仕様・資料の確認、執筆、書き出し、検証。
- 検証方法と期待結果: 実装と手順の照合、Word と PDF の再読込、ページ・配置の確認。
- 依存タスク・前提・競合確認: 本人フォルダー版を起点とする。18枝の照合完了、競合なし。

## 記録

### 2026-12-25 18:11 UTC [codex] 未完成：外部通信の設定マニュアル作成を宣言

- 完了・作業中・未着手: 開始記録のみ。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: 開始記録のみ。当枝で除外した差分なし。
- 試験名・実行場所・コマンド・対象版: クラウドの e661b51 からの変更を含む。git fetch、git ls-remote、git grep
- 検証済みの結果と未検証項目: 競合なし。現行版に Docker 構成の同梱なし。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 競合なし。現行版に Docker 構成の同梱なし
- 次の具体的操作・再開時の注意: 現行コードの通信先と公式の設定項目を確認して手順を執筆する。
- 最後に確認したコミットID・リモート反映状況: e661b5109557220a99b7e3765458c22f88c90088 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-25 18:15 UTC [codex] 未完成：Windows 送信規則と Docker 併用例、検索設定を作成

- 完了・作業中・未着手: 本文1～8ページ分の草稿と検証用Compose設定を作成。試験票と出力は未完成。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: workspace/network-guide/README.md workspace/network-guide/compose.yaml。当枝で除外した差分なし。
- 試験名・実行場所・コマンド・対象版: クラウドの 22ea56f からの変更を含む。アプリの起動・モデル・検索コード、docker compose config --quiet、docker compose config --format json、docker run --help。
- 検証済みの結果と未検証項目: Compose v2.40.3 の構文確認に成功。Docker や PC の設定を変更せず。公式サイトは HTTP 403 のため最新情報未確認。。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: Compose v2.40.3 の構文確認に成功。Docker や PC の設定を変更せず。公式サイトは HTTP 403 のため最新情報未確認。
- 次の具体的操作・再開時の注意: 運用確認・復旧・検証票・参考リンクを追加して書き出す。
- 最後に確認したコミットID・リモート反映状況: 22ea56f6b057f377c19fb0c0be23393325eddf8d 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-25 18:19 UTC [codex] 未完成：閲覧資料の別置き設定を手順書の作業範囲に追加

- 完了・作業中・未着手: 通信の確認・復旧・出典を追記。利用者の追加依頼を受け、既存の --documents と併用できる任意の設定ファイルを計画。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: workspace/network-guide/README.md。当枝で除外した差分なし。
- 試験名・実行場所・コマンド・対象版: クラウドの 5e41345 からの変更を含む。git fetch と git ls-remote で再照合。起動処理、本人別フォルダーを確認。
- 検証済みの結果と未検証項目: 他枝で進行中の担当範囲と競合なし。標準 Python は defusedxml がないため試験用仮想環境を使用。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 他枝で進行中の担当範囲と競合なし。標準 Python は defusedxml がないため試験用仮想環境を使用
- 次の具体的操作・再開時の注意: 資料フォルダーの設定機能と試験を追加して手順書に反映。
- 最後に確認したコミットID・リモート反映状況: 5e41345bc1624c119d9f2b0df0f26228679a02bd 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-26 02:45 UTC [codex] 未完成：閲覧資料の保存先を次回も使えるようにし、アカウント別の検索を検証

- 完了・作業中・未着手: 資料の設定と単体・連携試験を完了。手順書出力は作業中。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: workspace/manual-ocr/README.md workspace/manual-ocr/account_folders.py workspace/manual-ocr/start_ui.py workspace/manual-ocr/test_account_folders.py。当枝の作業分のみ。試験用の一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの 504b3b0 からの変更を含む。manual-ocr で python -m unittest test_account_folders test_search test_web_search と python check_account_search.py、再開後は後者に設定ファイル経由でフォルダーを渡して再試験。
- 検証済みの結果と未検証項目: 21件合格。Open WebUI で自動削除用・保存用・管理者の分離、親の資料除外を確認。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 空フォルダー時は資料なしの例外が正しく試験を修正。試験用 Python に既存の pptx を追加指定。
- 次の具体的操作・再開時の注意: 資料の配置と使用予定の構成を手順書に追加。
- 最後に確認したコミットID・リモート反映状況: 504b3b0e3529f2b866aee52219e4376e50baeb3e 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 利用者の再開指示に基づく。交代なし。

### 2026-12-26 02:46 UTC [codex] 使用予定一覧と閲覧資料の別置き・外部通信の設定手順書を納品

- 完了・作業中・未着手: 設定手順書、使用予定一覧、付属する設定例の確認を完了。
- 機能別の実装済み／未実装、完成／未完成: 閲覧資料の別置き設定と手順書、使用予定一覧を完成。
- 変更ファイルと理由・未保存範囲: workspace/network-guide/README.md outputs/network-guide/components.docx outputs/network-guide/components.pdf outputs/network-guide/network-guide.docx outputs/network-guide/network-guide.pdf outputs/network-guide/compose.yaml。当枝の作業分のみ。試験用の一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの 7b6e28e からの変更を含む。docker compose -f workspace/network-guide/compose.yaml config --quiet と config --format json、LibreOffice で PDF 化後に python /workspace/scratch/netguide/validate.py で Word・PDF の構成と設定を照合。
- 検証済みの結果と未検証項目: 手順書14ページと一覧1ページ、リンク11件、設定例の本文一致と内部ネットワーク・公開先・読み取り専用の指定を確認。。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 公式本文の取得不可。実機検証は別途。
- 次の具体的操作・再開時の注意: 利用者が Windows への導入を指示するまで実機への変更はしない。企業利用条件と試験環境の確認を行う。
- 最後に確認したコミットID・リモート反映状況: 7b6e28e086e2b2f448e92d26eeb73e7989fbb72d 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 利用者の再開指示に基づく。交代なし。

## 連絡

- 設定は利用者自身が行う。今回の依頼は手順書のみ。
- 追加依頼で閲覧資料の別置き機能と使用予定構成の一覧を含める。PC 設定は利用者が実施。

## 引き継ぎ

- 残っていること: Windows 実機・Docker・検索先での動作確認。
- 次にすること: 利用者が Windows への導入を指示するまで実機への変更はしない。企業利用条件と試験環境の確認を行う。
- 注意点: 指示までWindows導入禁止。mainへの統合は別途判断。
