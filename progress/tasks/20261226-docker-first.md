---
status: done
owner: codex
updated: 2026-12-26 06:08 UTC
branch: codex/docker-first
started: 2026-12-26 06:03 UTC
base: 637c353dc3e807dfae5d09eed1bb8a95b942c4c9
---

# アプリ導入より先に実機の Docker を準備する手順

## 目的と完成条件

- [x] 兼用 PC の事前確認と企業向けの注意点、Docker 単独の準備と合否判定を示す。
- [x] 現行のコンテナと Windows 側の処理を区別し、次工程の範囲を明示する。
- [x] 初心者向け PDF、Word、原稿を照合する。
- [x] 利用者が実機 OS を Windows 11 Enterprise 25H2 と訂正。現行手順書と使用予定一覧を統一する。

## 触る範囲

- 対象ファイルと対象外: workspace/docker-first、outputs/docker-first、README.md と workspace/manual-ocr/README.md の対象 OS とリンク、workspace/network-guide と outputs/network-guide の現行資料改訂。アプリ変更や実機設定は対象外。
- 予定機能と工程: 現行構成・資料の照合、手順執筆と出力。
- 検証方法と期待結果: クラウドでの動作確認用コマンド、文書・レイアウトとリンク確認。
- 依存タスク・前提・競合確認: Docker 資料管理版を起点。全枝照合、競合なし。

## 記録

### 2026-12-26 06:03 UTC [codex] 未完成：アプリより先にDockerだけを準備する手順書の作成を宣言

- 完了・作業中・未着手: 実機の操作なし。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: 開始宣言のみ。一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの 637c353 からの変更を含む。git fetch、git ls-remote、git grep。
- 検証済みの結果と未検証項目: 競合なし。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 残件は次の操作を参照。
- 次の具体的操作・再開時の注意: 対応状況を確認して事前準備手順と確認票を作成。
- 最後に確認したコミットID・リモート反映状況: 637c353dc3e807dfae5d09eed1bb8a95b942c4c9 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-26 06:05 UTC [codex] 未完成：利用者が指定したWindows 11 Enterprise 25H2への現行資料の訂正を追加

- 完了・作業中・未着手: 利用者本人による OS の明示訂正を記録。
- 機能別の実装済み／未実装、完成／未完成: 未完成。残件は下記。
- 変更ファイルと理由・未保存範囲: 開始宣言のみ。一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの 4859e13 からの変更を含む。docker version、docker compose version、docker run --rm --pull=never --network none python:3.12-slim python -c による表示確認。
- 検証済みの結果と未検証項目: Linux で Docker OK。Microsoft と Docker 公式ページは再試行後も HTTP 403 で最新本文は未確認。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 残件は次の操作を参照。
- 次の具体的操作・再開時の注意: 現行版の OS とリンクを訂正し、導入前の手順書を出力。
- 最後に確認したコミットID・リモート反映状況: 4859e1324f806ea140dd3a889c14ee523e6adf3b 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

### 2026-12-26 06:08 UTC [codex] Windows 11 Enterprise 25H2向けにDocker単独の事前準備編を追加し現行資料を改訂

- 完了・作業中・未着手: アプリ導入前の手順と記録票、使用予定一覧と導入後の改訂版を保存。
- 機能別の実装済み／未実装、完成／未完成: 手順書の作成と出力確認を完了。
- 変更ファイルと理由・未保存範囲: README.md workspace/manual-ocr/README.md workspace/network-guide/README.md workspace/docker-first/README.md outputs/docker-first/docker-first.docx outputs/docker-first/docker-first.pdf outputs/network-guide/components.docx outputs/network-guide/components.pdf outputs/network-guide/network-guide.docx outputs/network-guide/network-guide.pdf。一時ファイルは対象外。
- 試験名・実行場所・コマンド・対象版: クラウドの 4497f0d からの変更を含む。docker context inspect、docker info、docker image inspect、docker run --rm --pull=never --network none python:3.12-slim python -V、LibreOffice の出力と python /workspace/scratch/first/verify.py。
- 検証済みの結果と未検証項目: Linux で Python 3.12.16 を表示し正常終了。5・14・1ページの各資料、OS 表記、リンクと試験用コマンドを原稿と照合。公式本文は HTTP 403 で未確認。Windows と実資料は未検証。
- 発見した不具合・修正・未解決事項: 実機での確認は導入許可後。
- 次の具体的操作・再開時の注意: 利用者の導入許可まで実機変更はしない。まず事前準備編2ページの確認。
- 最後に確認したコミットID・リモート反映状況: 4497f0d5be2a6d1cc18cae77e5ef894d69e09a9f 一致。今回分は送信後に照合。
- 中断理由・再開条件・担当交代の承認根拠: 交代・中断なし。

## 連絡

- Windows 実機のインストールは指示があるまで保留。

## 引き継ぎ

- 残っていること: 実機での動作確認。
- 次にすること: 利用者の導入許可まで実機変更はしない。まず事前準備編2ページの確認。
- 注意点: 指示までWindows導入禁止。mainへの統合は別途判断。
