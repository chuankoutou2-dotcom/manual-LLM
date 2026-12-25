# 外部通信を制限する設定手順書

**manual-LLM　｜　Windows 10 Enterprise ・ Docker Desktop　｜　第1版**

## 01　最初に運用方法を選ぶ

画像入りマニュアルを扱う PC で、資料を外部へ送らずに検索・編集するための手順です。利用者自身が設定します。初回は機密情報を含まないテスト文書だけを使います。

> **最初は A を選びます。**　Windows で資料検索と Word 編集を試し、会社が許可した場合だけ B または C に進みます。Docker の導入は A の前提ではありません。

| 運用方法 | 何をするか | 読むページ |
| --- | --- | --- |
| A　オフライン | PC をネットワークから切り離す。Windows の送信規則も設定する。 | 2～5、10～11 |
| B　Docker 併用 | Ollama だけを隔離する試験。Word とアプリは Windows で動かす。 | A の後に 6～7 |
| C　承認制の検索 | 会社の検索窓口だけに通信を許可し、毎回送信を確認する。 | 2～5、8～11 |

### この PC の中で動くもの

| 機能 | 通信先・動作場所 |
| --- | --- |
| ブラウザー → Open WebUI | http://127.0.0.1:8080/　本人の PC で開く画面 |
| アプリ → Ollama | 127.0.0.1 の TCP 11434 番。ローカルの2モデルを使用 |
| 読み取り・資料検索 | 127.0.0.1 の空きポートを起動時に選択。Tesseract で文字認識 |
| Word のページ調整 | Windows にあるデスクトップ版 Word を使用 |
| 外部の Web 検索 | 初期状態では無効。C を設定した場合だけ使用 |

**127.0.0.1** は、そのプログラムが動いている環境自身を指す住所です。Windows とコンテナでは指す相手が違います。現行アプリ全体をそのままコンテナに入れると、Word との連携や接続先が変わります。

> **設定と試験の範囲**　対象は開発版 e661b51。Windows 実機での動作と会社のネットワークは未検証です。12ページに参考資料と確認範囲を載せています。

## 02　準備と中止条件を確認する

### 1　会社の管理状態を確認する

- Windows キーを押しながら R を押し、winver と入力して Enter を押します。エディション、バージョン、OS ビルドを11ページに控えます。
- Windows 10 Enterprise には通常版や LTSC などがあります。更新の提供状況、延長更新の対象、社内で利用できる期間を管理者に確認します。
- PC 本体の前で作業します。リモート操作中、社内 VPN の接続が必須、管理者権限がない、会社の規則で設定変更できない場合は、該当する操作を中止します。
- 会社の監視・更新・認証を止める可能性がある場合は、許可された専用端末や検証用ネットワークを使用します。全 PC 共通の規則を変更しません。

### 2　必要なものを先に用意する

| 確認項目 | 目安 |
| --- | --- |
| アプリ | 同じ版の start_ui.py、Web 画面一式、Python 仮想環境 |
| 文字認識・編集 | Tesseract、日本語・英語データ、デスクトップ版 Word |
| AI を使うとき | ローカル版 qwen3-vl:8b と qwen3:14b、対応する Ollama |
| テスト資料 | 架空の文字 E102 を入れた Word ファイルと画像。同期対象外に保存 |

本書は必要なソフトを導入した後の設定用です。導入・モデル取得・更新は通信を伴います。会社の手続きに従って別の時間帯に済ませ、社内資料を開いたまま行わないでください。

### 3　元の状態を記録する

Windows キー＋R で wf.msc を開きます。左の最上段の項目を選び、右の「ポリシーのエクスポート」から会社指定の保護された場所へ保存します。変更前の「送信の規則」と「プロパティ」も記録します。設定の控えは GitHub に保存しません。

> **設定を戻すとき**　10ページの手順で自分が追加した規則だけを戻します。ポリシー全体のインポートや初期化は、ほかの社内規則も上書きするため行いません。

## 03　オフラインで起動して対象を特定する

### 1　通信を切った状態を作る

会社が許可した PC で作業を保存し、リモート接続を終了します。有線 LAN ケーブルを抜き、Wi-Fi をオフにします。携帯回線、USB テザリング、別の LAN アダプターも確認します。VPN を切るだけではネットワークから切り離せません。

### 2　通常の PowerShell で起動する

エクスプローラーでアプリのフォルダーを開き、アドレス欄に powershell と入力して Enter を押します。下の例では D ドライブに展開済みで、documents は作成済みのテスト用の親フォルダーです。実際の場所に読み替えます。

```powershell
Set-Location 'D:\manual-LLM\workspace\manual-ocr'
$docs = 'D:\manual-LLM\documents'
.\.venv\Scripts\python.exe start_ui.py --documents $docs
```

ブラウザーに http://127.0.0.1:8080/ と直接入力します。「自分の資料」を開き、表示された自分のフォルダーにテスト資料を置きます。タブを閉じてもサーバーは終了しません。

### 3　実際に動くプログラムの場所を控える

タスク マネージャーを Ctrl＋Shift＋Esc で開き、「詳細」タブの列見出しを右クリックします。「列の選択」で「イメージ パス名」と「コマンド ライン」を表示します。短時間で消える処理は、別の PowerShell でも場所を確認します。

```powershell
Get-Process python,ollama,tesseract,WINWORD -ErrorAction SilentlyContinue |
  Select-Object Id,ProcessName,Path
```

| 対象 | 見落としやすい点 |
| --- | --- |
| Python | 仮想環境の起動用 exe と、実際に動く本体の両方を確認 |
| Ollama | アプリ本体と推論用の子プロセス。モデルを使う場合に確認 |
| Tesseract | 画像の読み取り中に動作。例は C:\Program Files\Tesseract-OCR\tesseract.exe |
| Word・ブラウザー | ほかの業務も同じ exe を使用。4ページの注意を確認 |

作業後は起動した PowerShell で Ctrl＋C を1回押し、終了処理が終わるまで待ちます。ネットワークは切ったままにします。

## 04　Windows の送信をブロックする

「送信の規則」はプログラムが PC から通信を開始するときの制限です。Windows Defender ファイアウォールの有効状態を確認し、対象の実行ファイルごとに規則を作ります。

> **影響を先に確認**　同じ exe を使う全作業に影響します。Python 本体、ブラウザー、Word を共用している場合、通常業務やライセンス認証にも影響します。専用環境を用意できない場合は、接続を切った A のままにし、管理者と範囲を決めます。

### 1　規則を1本作る

| 順番 | 画面で選ぶもの |
| --- | --- |
| ① 開く | Windows キー＋R → wf.msc → Enter。必要に応じて管理者の承認を受ける。 |
| ② 作成 | 左の「送信の規則」→ 右の「新しい規則」→「プログラム」→「次へ」。 |
| ③ 対象 | 「このプログラムのパス」→「参照」。3ページで控えた Python の実行ファイルを選ぶ。 |
| ④ 操作 | 「接続をブロックする」を選ぶ。「すべてのプログラム」は選ばない。 |
| ⑤ 適用 | 「ドメイン」「プライベート」「パブリック」の3つにチェックする。 |
| ⑥ 名前 | MLLM-01-Python と入力。説明に作成日と目的を記入して「完了」。 |

### 2　対象ごとに繰り返す

実際に使用する別の Python 本体、Ollama、推論用プロセス、Tesseract にも同じ手順を使います。名前は MLLM-02-Ollama など、規則ごとに重複しないものにします。専用環境で Word やブラウザーも対象にする場合は、業務への影響を承認済みの範囲に限定します。

### 3　登録内容を確認する

「送信の規則」で MLLM- から始まる規則をダブルクリックし、有効、ブロック、対象 exe、適用プロファイルを見直します。受信許可は追加しません。PC 内の通信が動かなくなったら、外部回線を切ったまま10ページへ進みます。

> **ここでは再接続しません。**　プログラム別の規則だけでは、OS の DNS 処理、別のサービス、同期ソフト、Docker の通信までは保証できません。遮断を確実にしたい運用 A では切断を維持します。

## 05　PC 内の動作と送信規則を確認する

### 1　規則が有効か調べる

ネットワークを切ったまま、確認用の PowerShell を別に開きます。以下は表示だけを行います。アクセスが拒否されたら管理者に確認を依頼してください。

```powershell
Get-NetFirewallProfile -PolicyStore ActiveStore |
  Select-Object Name,Enabled,DefaultOutboundAction
Get-NetFirewallRule -PolicyStore ActiveStore -DisplayName 'MLLM-*' |
  Select-Object DisplayName,Enabled,Direction,Action,Profile
```

使用中のプロファイルが有効で、自分の規則が Enabled=True、Direction=Outbound、Action=Block であることを確認します。規則が見えない場合は、会社の管理ポリシーでローカル規則が採用されているか確認します。

### 2　アプリと待ち受け先を調べる

3ページと同じ手順でアプリを再起動します。AI も試すときは、ローカルの Ollama と2モデルの準備を確認し、起動コマンドの末尾に --ollama を付けます。Web 検索用のオプションは付けません。

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8080,11434 |
  Select-Object LocalAddress,LocalPort,OwningProcess
```

| 画面や結果 | 判定 |
| --- | --- |
| 127.0.0.1 | 想定する PC 内の待ち受け。8080 が表示されることを確認 |
| 11434 がない | Ollama 未起動なら正常。AI を使う場合は起動を確認 |
| 0.0.0.0、::、LAN の IP | 広い範囲で待ち受けている可能性あり。接続前に停止して確認 |

### 3　実際の操作で試す

- 「自分の資料」で E102 を検索し、正しいテスト文書から抜粋が出ることを確認します。
- Word の修正案を一度取り消し、再度承認して別名保存します。原本が変わらないことを確認します。
- 「Web 検索」を押し、無効の案内が出ることを確認します。AI 利用時は両モデルを順番に試します。

> **判定の限界**　この試験で分かるのはオフラインで使えることです。回線接続中の送信規則の効果は9ページで別に検証します。

## 06　Docker を併用する場合の準備

B は任意の検証用構成です。Ollama を1つのコンテナで動かし、Windows のアプリから従来の 127.0.0.1:11434 で接続します。コンテナにはモデルのコピーだけを渡します。

> **対応条件を先に確認**　Windows 10 Enterprise という名称だけでは Docker Desktop の対応可否を判断できません。12ページの公式要件と実際のビルド、WSL 2、GPU ドライバー、法人利用契約を確認します。条件を満たさない場合は A を継続します。

### 1　既に導入済みの環境を確認する

```powershell
wsl --version
docker version
docker compose version
docker context show
docker image ls --digests
```

- Docker の接続先がこの PC の Linux コンテナ用エンジンであることを確認します。リモートの接続先では実行しません。Docker Desktop の WSL 2 バックエンドと GPU 対応が必要です。
- 会社が承認した Ollama イメージの識別値を照合します。ローカルに manual-ollama:approved の名前で準備されている前提です。名前だけに頼らず、社内の配布記録と照合します。
- Docker の自動更新やイメージの取得は、コンテナの内部ネットワーク設定の対象外です。本書の試験中はインターネットに接続しません。

### 2　検証用フォルダーを用意する

エクスプローラーで D:\manual-LLM\docker-lab を作成します。このフォルダーに付属の compose.yaml と models フォルダーを置きます。拡張子を表示して .txt が付いていないことを確認します。

```text
D:\manual-LLM\docker-lab\
    compose.yaml
    models\
        blobs\
        manifests\
```

Ollama を終了してから、準備済みの2モデルに必要なデータをコピーします。元の保存先は変更しません。認証鍵、個人のホームフォルダー、資料、操作履歴、Docker ソケットをコンテナに渡しません。

## 07　Docker の隔離設定を試す

### 1　設定ファイルの内容

付属ファイルと同じ設定です。モデルは読み取り専用でマウントし、コンテナを外部へ直接出られない内部ネットワークだけに接続します。Windows 側の公開先は 127.0.0.1 のみに指定します。

```yaml
name: manual-llm-lab
services:
  ollama:
    image: manual-ollama:approved
    pull_policy: never
    gpus: all
    environment:
      OLLAMA_HOST: "0.0.0.0:11434"
      OLLAMA_NO_CLOUD: "1"
      OLLAMA_MODELS: "/models"
    ports:
      - "127.0.0.1:11434:11434"
    volumes:
      - type: bind
        source: ./models
        target: /models
        read_only: true
        bind:
          create_host_path: false
    networks: [isolated]
networks:
  isolated:
    internal: true
```

### 2　検証用に起動する

Windows 版 Ollama を終了して 11434 番を空けます。ほかのプロジェクトと名前が重ならないことを確認します。下記は1行ずつ実行し、途中でエラーが出たら次に進みません。

```powershell
Set-Location 'D:\manual-LLM\docker-lab'
docker compose config --quiet
docker compose up -d --no-build --pull never
docker compose ps
docker compose exec ollama ollama list
```

両モデルが表示されたら9ページで隔離状態を確認し、Windows のアプリを --ollama 付きで起動します。0.0.0.0 はコンテナ内だけの指定です。Windows 側には設定しません。

> **接続できない場合**　内部ネットワークからのポート公開は環境により使えない場合があります。internal を外す、外部ネットワークを追加する、全端末に公開するなどの変更をせず、10ページで B を終了して A に戻ります。

## 08　会社が許可した Web 検索だけを使う

### 1　接続する前に通信経路を決める

C は会社が許可した検索窓口と通信制御が用意できたときだけ使用します。現行版では検索を送信するのは Windows 側の Python です。Docker の Ollama にインターネット接続は必要ありません。

> **重要**　Windows の明示的なブロック規則は、競合する許可規則より優先されます。4ページの Python 全面ブロックを残して許可規則を追加しても検索できません。ブロックを外す前に、次の制限を管理者と確認します。

| 管理者との確認事項 | 必要な条件 |
| --- | --- |
| 送信先 | 社内の専用検索窓口を推奨。固定の宛先 IP と HTTPS の TCP 443 番を使用 |
| ほかの経路 | 外向き通信は原則拒否。IPv4・IPv6、社内 DNS、VPN、プロキシや別回線も確認 |
| 許可の単位 | 専用 Python と宛先を限定。共有 IP や URL パスの制限は社内ゲートウェイ側で実施 |

管理済みの送信既定拒否と既存の許可規則を確認した専用環境で、wf.msc →「送信の規則」→「新しい規則」→「カスタム」を選びます。対象 Python、TCP、リモートポート 443、「スコープ」のリモート IP に許可先だけを指定し、「接続を許可する」を選びます。対象の社内プロファイルだけを選び、MLLM-Web-Allow とします。オフラインで該当 Python の競合規則だけを無効化します。代替の拒否設定がなければ中止します。

### 2　検索先を設定する

アプリの private フォルダーに web-search.json を UTF-8 で保存します。下記は通信できない例です。実際は会社が指定した HTTPS の API に置き換え、変更権限を管理者に限定します。

```json
{"endpoint":"https://example.invalid/search"}
```

起動コマンドの末尾に --web-search を付けます。9ページの管理下の試験だけを行います。「Web 検索」→「送信内容を確認」で検索語と宛先を読み、必要な場合だけ「今回だけ送信する」を押します。2分経過、取消、再検索、失敗後は再確認が必要です。

**窓口の仕様**　HTTPS のフォーム POST で q と format=json を受信。JSON の results 配列に title、url、content を返す方式です。通常の検索ページ、手動の API キー指定、自動転送には対応しません。

## 09　通信の可否を確認する

### B　Docker の接続範囲

7ページの PowerShell で次を実行します。Docker の既定の接続先が変わっていないことを確認してください。

```powershell
$id = docker compose ps -q ollama
docker inspect $id --format '{{json .NetworkSettings.Networks}}'
docker network inspect manual-llm-lab_isolated --format '{{.Internal}}'
docker compose port ollama 11434
curl.exe --noproxy "*" http://127.0.0.1:11434/api/tags
```

ネットワーク名が manual-llm-lab_isolated の1つだけで、Internal が true、公開先が 127.0.0.1:11434、最後の応答に2モデルが含まれることを確認します。いずれかが違えば停止します。内部ネットワークでもホストへの経路が残る場合があるため、これだけで外部遮断の証明にはなりません。

### C　管理された試験回線での確認

会社の許可を得た検証用ネットワークで、テスト用アカウントと架空の語句だけを使います。送信先の受付記録と会社の通信ログを照合できない場合、結果は「未確認」とします。

| 操作 | 検索窓口の受付件数と合格条件 |
| --- | --- |
| 起動・資料検索・Word 編集 | 検索要求は0件。許可外の宛先への通信成功も0件 |
| 検索語を入力して確認画面を開く | 0件。宛先が会社の承認した URL と一致 |
| 「送信しない」または2分以上待つ | 0件。期限切れ後は再確認が必要 |
| 「今回だけ送信する」を1回押す | 1件だけ。結果が画面内に表示され、追加のページ取得なし |
| 語句の変更、再検索、送信失敗 | 新しく承認するまでは追加の送信が0件 |

**ログの見方**　wf.msc の最上段を右クリック →「プロパティ」→ 使用中のプロファイル →「ログ」の「カスタマイズ」。会社の許可があれば変更前の値を控え、破棄パケットと成功した接続の記録を有効にします。表示されたログの場所で試験時刻・宛先・ポートを確認します。

Windows の通信記録と HTTPS の検索要求件数は一致するとは限りません。許可外への拒否試験は社内の検証先で実施し、接続元のプロセスと遮断理由を管理者が照合します。アプリの操作履歴だけでは通信を証明できません。

## 10　問題が起きたときに戻す

### 1　外部への送信を止める

機密資料を閉じ、会社の手順に従って通信を切り離します。アプリを起動した PowerShell で Ctrl＋C を1回押し、終了処理を待ちます。異常な送信が疑われる場合は試験時刻と状況を記録し、ログを消さずに社内の担当者へ連絡します。

### 2　変更した部分だけを戻す

| 変更したもの | 戻し方 |
| --- | --- |
| C　Web 検索 | 先に Python のブロック規則を再度有効化。MLLM-Web-Allow を無効化し、次回起動から --web-search を外す。 |
| B　Docker | 下のコマンドで対象を確認して検証用の構成だけを終了。必要なら元の Windows 版 Ollama を起動。 |
| A　送信規則 | wf.msc →「送信の規則」で11ページの控えと一致する自作の規則だけを選び「規則の無効化」。会社の規則には触れない。 |
| ログ | 変更したプロファイルの記録設定を元の値に戻す。保存済みログは社内規程に従って管理。 |

```powershell
Set-Location 'D:\manual-LLM\docker-lab'
docker compose ps
docker compose down
```

対象が自分の検証用プロジェクトだけであることを確認した場合に限り、最後の行を実行します。コンテナと専用ネットワークが削除されます。ボリュームやモデルの削除オプションは付けません。

### 3　原因を切り分ける

- **画面が開かない**　アプリの起動エラー、8080 番の使用状況、入力したアドレスを確認します。外部向けの受信許可を追加しません。
- **AI だけ動かない**　11434 番の重複、2モデルの有無、Ollama の起動状態を確認します。まず --ollama を外して資料検索を試します。
- **検索だけ失敗する**　会社の許可、設定ファイルの場所、証明書、競合する規則を確認します。HTTPS の証明書検証は無効化しません。

> **回線の復帰**　元の運用に必要な保護が戻り、資料や保留中の同期が意図せず送信されないことを確認してから、会社の手順で再接続します。

## 11　作業記録と合否チェック

このページを印刷して、該当する項目にチェックを付けます。利用しない構成には「対象外」と記入します。記入後の用紙とファイルは社内で保管し、GitHub へ送らないでください。

| 記録項目 | 記入欄 |
| --- | --- |
| 作業日・担当者 | 　　　　　年　　　月　　　日　　／ |
| OS ビルド・更新状況 | 　　　　　　　　　　　　　　　 |
| 運用方法 | □ A　切断運用　　□ B　Docker 併用　　□ C　Web 検索 |
| 変更前の記録の保管先 | 　　　　　　　　　　　　　　　 |
| 規則名と対象プログラム | 　　　　　　　　　　　　　　　 |
| 追加・変更した規則名 | 　　　　　　　　　　　　　　　 |

### 基本確認

- □　自分が変更してよい範囲、対応する OS とソフト、復旧方法を確認した。
- □　起動時の待ち受け先と MLLM- で始まる規則が想定どおりだった。
- □　切断中に本人の資料検索、文字認識、Word の承認と別名保存ができた。
- □　使用する両モデルがローカルで動いた。実行時に追加取得はなかった。
- □　通常起動では Web 検索が無効だった。承認前の送信はなかった。

### B または C を使う場合の追加確認

- □　B のネットワークは内部専用の1つだけ。Windows 側は PC 内に限定した。
- □　C の接続先と通信制御を管理者と確認した。承認1回の検索要求は1件だった。
- □　許可外への通信を管理下で試験した。IPv4・IPv6 と DNS の扱いを確認した。
- □　再起動後も同じ結果になった。回線・VPN の変更後も確認した。

| 判定 | 記入欄 |
| --- | --- |
| 結果 | □ 合格　　□ 保留　　□ 復旧済み |
| 未確認項目と次の確認日 | 　　　　　　　　　　　　　　　 |

**更新後の再試験**　Python、Ollama、ブラウザー、Docker の更新で exe の場所や通信経路が変わることがあります。更新のたびに3～5ページと該当する追加試験を見直します。

## 12　仕様と確認先

### この手順書の前提

対象は EPSON Endeavor Pro9300、Windows 10 Enterprise、メモリ 128 GB、GeForce RTX 5070 Ti 16 GB、D ドライブに保存する構成です。Docker Desktop の導入と利用権、Windows の更新状況、社内規程への適合は個別の確認が必要です。

| 項目 | 作成時に確認した範囲 |
| --- | --- |
| アプリ | 開発版 e661b51 の起動引数、待ち受け、モデル、検索先の設定、送信前の確認処理 |
| Docker | クラウドの Docker Compose v2.40.3 で設定ファイルの構文と展開後の値を確認 |
| 未検証 | 実機の Windows 規則、GPU、コンテナの起動とポート公開、実モデル、検索先、実資料 |

### 会社の担当者と確認する公式ページ

以下は導入前の確認先です。2026年12月25日の執筆時点では公式サイトの取得が HTTP 403 となり、最新版の本文は未確認です。各製品の現行要件を確認してから設定してください。

| 発行元 | 参照項目 |
| --- | --- |
| Microsoft | [Windows 10 Enterprise のライフサイクル](https://learn.microsoft.com/ja-jp/lifecycle/products/windows-10-enterprise-and-education) |
| Microsoft | [ファイアウォールの規則](https://learn.microsoft.com/ja-jp/windows/security/operating-system-security/network-security/windows-firewall/rules) |
| Microsoft | [ファイアウォールのログ設定](https://learn.microsoft.com/ja-jp/windows/security/operating-system-security/network-security/windows-firewall/configure-logging) |
| Docker | [Windows の導入条件と契約](https://docs.docker.com/desktop/setup/install/windows-install/) |
| Docker | [GPU の利用条件](https://docs.docker.com/desktop/features/gpu/) ・ [内部ネットワーク](https://docs.docker.com/reference/cli/docker/network/create/) |
| Docker | [ポートの公開先](https://docs.docker.com/engine/network/port-publishing/) ・ [Docker Desktop の通信](https://docs.docker.com/desktop/features/networking/) |
| Ollama | [Docker での実行](https://docs.ollama.com/docker) ・ [ローカル利用の設定](https://docs.ollama.com/faq) |

### 関連ファイル

- [対象版のアプリの説明書](https://github.com/chuankoutou2-dotcom/manual-LLM/blob/e661b5109557220a99b7e3765458c22f88c90088/workspace/manual-ocr/README.md)
- 設定例は compose.yaml です。手順書を読むだけでは PC やネットワークの設定は変わりません。
