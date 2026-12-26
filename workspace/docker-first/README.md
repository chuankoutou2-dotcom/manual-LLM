# Docker だけを先に準備する手順書

**manual-LLM　｜　Windows 11 Enterprise 25H2　｜　アプリ導入前**

## 01　最初に Docker の動作を確認する

対象は EPSON Endeavor Pro9300、Windows 11 Enterprise 25H2、メモリ 128 GB、GeForce RTX 5070 Ti 16 GB の業務兼用 PC です。アプリや AI モデルを用意する前に、Docker Desktop だけが正常に動くところまで確認します。

> **最初は2ページの確認だけを行います。**　3ページ以降は導入の許可を得てから進めます。すでに Docker Desktop がある場合は再インストールを避け、設定と利用状況を確認して4ページへ進みます。

### 作業の順番

| 順番 | 何をするか | ページ |
| --- | --- | --- |
| 1　事前確認 | Windows・仮想化・WSL・Docker の導入状況を確認。設定は変えない。 | 2 |
| 2　環境の準備 | 必要な場合だけ WSL 2 と Docker Desktop を準備する。 | 3 |
| 3　単独試験 | この PC の Docker で一時コンテナを起動し、終了を確認する。 | 4 |
| 4　判定 | 業務への影響と結果を記録する。ここで一旦終了する。 | 5 |
| 5　後日 | 資料管理、OCR、AI、アプリを順番に用意する。 | 別冊 |

### Docker とアプリの関係

Docker Desktop はコンテナを動かすためのソフトです。イメージは起動に必要なファイルをまとめたものです。イメージから起動する個々の実行環境をコンテナと呼びます。

**空のコンテナを先に作る必要はありません。**　今回は Docker Desktop を準備します。後日、必要なイメージを用意し、Docker Compose というツールで設定ファイルを読み込んでアプリ用のコンテナを作ります。

> **他業務への配慮**　回線や社内 VPN は通常どおり使います。共用ソフトへの通信遮断や、既存コンテナの停止は行いません。導入や再起動は業務に支障のない時間に予定します。

## 02　今の状態を調べる

### 1　画面で確認する

| 操作 | 確認する場所 |
| --- | --- |
| Windows キー＋R → winver → Enter | Windows 11、バージョン 25H2 と OS ビルドを記録します。 |
| Windows キー＋I → システム → バージョン情報 | Windows の仕様で Enterprise を確認。システムの種類で x64 ベースの PC を確認します。 |
| Ctrl＋Shift＋Esc → パフォーマンス → CPU | 「仮想化」が「有効」か確認します。無効なら自分で BIOS を変更せず管理者に相談します。 |
| エクスプローラー → PC | システム用 SSD と D ドライブの空き容量を記録します。 |
| 設定 → アプリ → インストールされているアプリ | Docker Desktop を検索します。見つかったら重ねて導入しません。 |

### 2　通常の PowerShell で確認する

スタートメニューで「PowerShell」を検索して通常起動します。次の行を上から1行ずつ入力し、Enter を押します。インストールを促されたら、この段階では進めずに中止します。

```powershell
wsl --status
wsl --version
wsl --list --verbose
Get-Command docker -ErrorAction SilentlyContinue
```

| 結果 | 判断 |
| --- | --- |
| WSL のバージョンが表示される | 数字を5ページに控えます。既存の業務用 Linux は変換・削除しません。 |
| Linux の一覧が空 | それだけでは異常と判断しません。Docker 用に Ubuntu を別途入れる必要は通常ありません。 |
| コマンドが見つからない・未対応 | 表示を控えます。古い WSL や未導入、会社側の制限などを管理者と確認します。 |
| docker が見つかる | コマンドがあるだけでは起動確認はできません。4ページで接続先と動作を確認します。 |

> **導入前の確認**　5ページの公式情報で Windows の対象ビルド、WSL の必要バージョンと Docker Desktop の法人利用条件を確認します。Windows Enterprise の契約だけでは Docker の利用権は判定できません。

## 03　許可後に Docker Desktop を準備する

> **ここから PC に変更が入ります。**　会社の管理者が配布する場合は、その手順を優先します。作業中の文書を保存し、再起動が可能な時間を確保します。利用条件や権限が未確認ならここで止めます。

### 1　WSL 2 を準備する

WSL 2 は Windows 上で Linux の実行環境を使うための仕組みです。すでに会社の指定版があれば更新は不要です。未導入の場合は、管理者が許可した方法で導入します。

- コマンドで導入する場合は、スタートメニューで PowerShell を右クリックし「管理者として実行」を選びます。未導入の場合だけ、以下の1行を実行します。追加の Linux ディストリビューションを入れない例です。

```powershell
wsl --install --no-distribution
```

- 再起動を求められたら、業務を保存したうえで再起動します。通常の PowerShell で wsl --version と wsl --status を再確認します。オプションが使えない場合は、会社の WSL 配布手順を確認します。
- すでに WSL を使用中で更新が必要な場合は、他の業務への影響を管理者に確認します。WSL 全体の強制停止や登録解除は行いません。

### 2　Docker Desktop を導入する

| 順番 | 操作 |
| --- | --- |
| ① 入手 | 社内のソフト配布画面または5ページの公式サイトから、Windows 用の x86_64（AMD64）版を選びます。Intel CPU でもこの版です。 |
| ② 実行 | 配布元と署名を確認し、許可されたインストーラーを開きます。WSL 2 と Hyper-V の選択肢があれば WSL 2 を選びます。 |
| ③ 初回起動 | 必要な再起動後にスタートから Docker Desktop を開きます。契約の同意やサインインは会社が指定した方法で行います。 |
| ④ 確認 | エンジンの起動完了を待ちます。Linux コンテナ用であることを4ページで確認します。共用環境の動作モードは無断で切り替えません。 |

**D ドライブの扱い**　閲覧資料の予定先は D:\閲覧資料 です。Docker の内部データの場所は別設定です。必要なら初回の大きなイメージ取得前に設定の Resources → Advanced → Disk image location の有無を確認します。すでに他業務で使用中なら移動しません。

## 04　アプリを入れずに動作を試す

### 1　Docker の接続先を確認する

通常の PowerShell を開き直し、次を実行します。見慣れない接続先やエラーが出たら、そのまま先に進めず管理者に確認します。

```powershell
docker context show
docker context inspect --format '{{.Endpoints.docker.Host}}'
```

この PC の Windows 名前付きパイプ（npipe で始まる接続先）であることを確認します。Docker Desktop では desktop-linux と表示される場合があります。外部 PC の SSH や TCP 接続先では試験を行いません。

```powershell
docker version
docker info --format '{{.OSType}}'
docker compose version
```

- docker version に Client と Server の両方があり、OS の種類が linux、Compose が利用可能なら次に進みます。権限エラー時にファイアウォールの例外は作りません。

### 2　確認用の一時コンテナを起動する

会社が承認した確認用イメージを使います。例は python:3.12-slim です。Windows に Python をインストールする操作はありません。まず、この PC にイメージがあるか確認します。

```powershell
docker image inspect python:3.12-slim --format '{{.Os}}/{{.Architecture}}'
```

linux/amd64 と表示されたら下の取得操作は省略します。イメージがなく、会社が外部からの取得を許可した場合だけ次の1行を実行します。外部取得を禁止している場合は社内配布を待ちます。

```powershell
docker pull python:3.12-slim
```

次の2行を実行します。1行目は途中で改行せず貼り付けます。業務フォルダーの接続やポートの公開は行いません。

```powershell
docker run --rm --pull=never --network none python:3.12-slim python -V
$LASTEXITCODE
```

> **合格の目安**　Python 3.12.x と表示され、次の行で 0 が返れば成功です。一時コンテナは終了時に削除されます。確認用イメージは残ります。通信の制限は試験コンテナだけに適用されます。

## 05　確認結果を記録し、ここで一旦終了する

### 作業記録

| 項目 | 記入欄 |
| --- | --- |
| 作業日・担当者 | 　　　　　年　　　月　　　日　　／ |
| OS・ビルド | Windows 11 Enterprise 25H2　／ |
| 仮想化・WSL の版 | □ 有効　　□ 要確認　／ |
| Docker Desktop・Compose の版 | 　　　　　　　　　　／ |
| システム用・D ドライブ空き | 　　　　　 GB　　　　／　　　　　 GB |

- □　会社の導入許可とライセンス条件を確認した。
- □　この PC の Linux エンジンに接続でき、テスト用のコンテナが正常終了した。
- □　普段使う VPN、社内システム、ブラウザーや Word に支障がない。
- □　業務資料の接続、AI モデルやアプリの導入はまだ行っていない。

### 合格した後の見通し

| 後日準備するもの | 現行版で動かす場所 |
| --- | --- |
| 資料管理・Tesseract OCR | [専用の2コンテナの設定手順](https://github.com/chuankoutou2-dotcom/manual-LLM/blob/637c353dc3e807dfae5d09eed1bb8a95b942c4c9/workspace/manual-ocr/library/README.md)を使用。資料は D ドライブに残す設計 |
| Ollama・AI モデル | 必要な場合に別途準備。GPU の利用可否は別試験 |
| Open WebUI・アプリ本体・Word 連携 | [アプリの説明書](https://github.com/chuankoutou2-dotcom/manual-LLM/blob/codex/docker-first/workspace/manual-ocr/README.md)を参照。現行版では Windows 側で実行。全機能の一括移行には追加開発が必要 |

### 会社の担当者と確認する公式情報

- Microsoft　[Windows 11 のリリース情報](https://learn.microsoft.com/ja-jp/windows/release-health/windows11-release-information)　／　[WSL のインストール](https://learn.microsoft.com/ja-jp/windows/wsl/install)
- Docker　[Windows の導入条件とダウンロード](https://docs.docker.com/desktop/setup/install/windows-install/)　／　[法人利用とライセンス](https://docs.docker.com/subscription/desktop-license/)
- Docker　[データ保存先などの設定](https://docs.docker.com/desktop/settings-and-maintenance/settings/)　／　[GPU の利用条件](https://docs.docker.com/desktop/features/gpu/)

2026年12月26日時点の確認先です。執筆環境で公式ページの取得が HTTP 403 となり、最新要件の本文は未確認です。クラウドの Linux で Docker の基本動作を確認しました。Windows 実機での作業、GPU 試験およびアプリの移行は本書の作成時には行っていません。
