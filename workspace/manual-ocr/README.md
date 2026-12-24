# 画像入りマニュアルを Open WebUI で読む

Word・PDF・PowerPoint を添付すると、本文に加えて画像内の日本語と英数字を Tesseract で読み取ります。Open WebUI はブラウザの操作画面です。AI モデルは別に用意します。

読み取り例（合成した Word 文書）

```text
[Word 段落1 本文]
初期設定の手順

[Word 段落2 画像1 OCR・要照合]
電源ボタンを押す E102
```

**まずは公開しても問題のない短い資料で試してください。** 文字の読み取りは間違うことがあります。数値・警告・型番は必ず原本を確認してください。図の矢印、配線、アイコンの意味の解釈は対象外です。

## 2モデルの使い分け

| Open WebUI での選択 | 向いている作業 |
| --- | --- |
| `qwen3-vl:8b`（初期選択） | 画面の画像を添えて、操作位置や表示内容を尋ねる |
| `qwen3:14b` | 文章を貼り付け、説明文や Word の修正案を作る |

モデルは新しいチャットで1つずつ選びます。画像の説明を文章に仕上げる場合は、説明を自分で確認してから文章用のチャットへコピーします。Word や PDF の添付から自動で渡るのは文字です。図を見せるときは該当箇所の画像を別途添えてください。

## Windows での初回準備（保留中）

**利用者が明示的に指示するまで Windows PC には何もインストールしません。以下は将来の導入時に参照する手順です。**

クラウドの Linux で検証した試作版です。Windows 10 Enterprise での動作は未確認です。社内 PC では管理者の許可と更新状況を確認してください。

1. 専用ブランチ `codex/manual-search` のファイルを D ドライブに展開します。エクスプローラーで `workspace` → `manual-ocr` を開きます。
2. この PC に Python 3.12（64 ビット）、uv（Python のソフトを導入するツール）、Tesseract 5 が必要です。Tesseract は標準の `C:\Program Files\Tesseract-OCR\tesseract.exe` または PATH 上のものを使います。別の場所なら PowerShell で `$env:TESSERACT_EXE = '実際の実行ファイルのフルパス'` を設定します。
3. フォルダーのアドレス欄に `powershell` と入力して Enter キーを押し、次を1行ずつ実行します。初回はインターネットからソフトと OCR 用の言語データを取得します。既存の `.venv` がない新しいフォルダーを使います。

```powershell
uv venv --python 3.12 .venv
uv pip install --python .\.venv\Scripts\python.exe --torch-backend cpu -r requirements.txt
.\.venv\Scripts\python.exe prepare_languages.py
```

最後に `jpn.traineddata OK` と `eng.traineddata OK` が出れば言語データの照合は完了です。ここでの CPU 指定は画面側の依存ソフト用です。別のアプリで動かす AI の GPU 設定には影響しません。

## 最初の読み取り

同じ PowerShell で、引用符内を自分のファイルの場所に置き換えます。AI モデルやアカウントがなくても使えます。結果は画面に表示されます。

```powershell
.\.venv\Scripts\python.exe reader.py "D:\manual-LLM\documents\お試し.docx"
```

## 操作画面を開く

```powershell
.\.venv\Scripts\python.exe start_ui.py
```

- 起動後、同じ PC のブラウザのアドレス欄に `http://127.0.0.1:8080` と入力します。初回は自分専用の管理者アカウントを作ります。終了は PowerShell で Ctrl+C を押します。
- この起動方法ではモデルに接続しません。画面の確認用です。別途 Ollama でローカルモデルを用意した後は、一度終了して下のコマンドで起動します。接続先は同じ PC のポート 11434 に限定しています。Ollama 側でもクラウド機能を無効にし、ダウンロード済みのローカルモデルを選んでください。上記2モデルがそろっていないときは自動で取得せず、起動を中止します。模擬接続で検証しており、実モデルでは未検証です。

```powershell
.\.venv\Scripts\python.exe start_ui.py --ollama
```

モデルを選び、チャットの添付ボタンから短い Word または PDF を選択します。例えば「エラー E102 が載っている箇所を引用して、ページまたは段落と画像番号を教えて。見つからないときはそう答えて」と質問します。添付資料から渡すのは文字です。図の意味も質問したい場合は画像対応モデルに該当画像を別途渡す必要があります。

## フォルダー内の資料をまとめて探す

以下は導入承認後の Windows 向けの例です。画面を一度終了してから、どちらか一方で起動します。最初は機密情報を含まない少量の資料を、共有・同期されない専用フォルダーに置いてください。

### AI なしで原文を探す

```powershell
.\.venv\Scripts\python.exe start_ui.py --documents "D:\manual-LLM\documents"
```

### 文章用 AI で回答案も作る

ローカルの Ollama と前述の2モデルが準備済みの場合に使います。追加の検索モデルは不要です。

```powershell
.\.venv\Scripts\python.exe start_ui.py --documents "D:\manual-LLM\documents" --ollama
```

1. 起動時にフォルダー直下の対応ファイルを読み取ります。PowerShell で対象件数と除外された資料を確認します。画像が多いほど時間がかかります。
2. ブラウザで Open WebUI を開き、新しいチャットのモデル選択欄で **資料検索**（`manual-search:local`）を選びます。これは検索機能の入口です。通常の Qwen を直接選んだ場合はフォルダーを検索しません。
3. ファイルを添付せず「E102 の対処方法を教えて」などと入力します。毎回最後の質問だけを使うため、続けて質問する場合も型番などを明記します。
4. 原文の抜粋と、資料名・位置を確認します。`OCR・要照合` と表示された箇所は画像から読み取った文字です。原本の画像と照合してください。

合成資料を使った検索例

```text
[1] あんない.docx  Word 段落2 画像1 OCR・要照合
電源ボタンを押す E102

[2] 点検.pptx  PowerPoint スライド1 画像1 OCR・要照合
電源ボタンを押す E102

[3] 説明書.pdf  PDF p.1 OCR・要照合
電源ボタンを押す E102
```

- **検索の範囲**　起動時の資料が対象です。追加・修正・削除後は再起動して更新します。サブフォルダー、シンボリックリンク、Office の一時ファイルは除外します。
- **探し方**　日本語の隣り合う2文字や英数字で探します。全角・半角、大文字・小文字をそろえます。英字と数字の混じる型番は同じ表記で指定してください。言い換え、ひらがなだけの語、読み取りミスは見落とす場合があります。
- **回答案**　検索結果がある場合だけ、質問と最大4箇所の抜粋を同じ PC の Qwen3 14B に渡します。出典番号が不正な場合や接続に失敗した場合は原文候補だけを示します。該当なしの表示は、資料に記載がないことの証明にはなりません。
- **保存場所**　検索用の索引はメモリ内だけに保持します。抜粋や回答は Open WebUI のチャット履歴に残ります。利用者別に資料の閲覧制限は設けていないため、自分専用の環境で使ってください。

## 取り扱いと制限

- 対象は信頼できる通常の `.docx`、`.pdf`、`.pptx`、`.png`、`.jpg`、`.jpeg` です。1件50 MiB まで、PDF は100ページ、PowerPoint は100スライド、Word・PowerPoint は各ファイル画像300箇所まで。大きな資料は章ごとに分けます。
- Word 本文と表内の段落、標準形式の埋め込み画像が対象です。段落番号は空段落・表を含む内部の通し番号です。ヘッダーや旧形式の図、複雑な配置には未対応です。PDF のページ番号は先頭を1とします。PowerPoint はスライド上の文字、表、埋め込み画像が対象で、発表者ノートやマスターは対象外です。
- 原本の編集、Web 検索、外部 AI 接続は提供しません。設定による通信制限は OS の通信遮断を保証しません。機密資料の利用前に、ネットワーク切断下での動作と通信先を確認してください。
- 画面の利用者情報・添付資料のコピー・履歴は `private/ui/` に残ります。Git の対象外です。共有・同期フォルダーには置かず、フォルダーごと人に渡さないでください。
- `8080` が使用中と表示された場合は、すでに起動した自分の画面がないか確認してください。ほかのサービスは停止しないでください。

## 開発者向けの検証

Python 3.12、uv、Tesseract 5、日本語フォント（Windows のメイリオ、Linux の Noto Sans CJK または環境変数 `TEST_FONT` で指定したフォント）が必要です。下記は Linux でこのフォルダーから実行する例です。Windows では `.venv/bin/python` を `.\.venv\Scripts\python.exe` に置き換えます。

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --torch-backend cpu -r requirements-test.txt
.venv/bin/python prepare_languages.py
.venv/bin/python -m unittest -v
.venv/bin/python check_webui.py
.venv/bin/python check_models.py
.venv/bin/python check_search.py
```

未対応の拡張子を拒否するテストでは「読み取り失敗 ValueError」が出ます。`check_webui.py` は一時環境に Open WebUI を起動し、合成した4形式の資料を API で取り込んで内容と設定を検証し、終了します。`check_models.py` ではさらに模擬 Ollama でモデルの初期選択・一覧と画像・文章の転送先を確認します。`check_search.py` は検索のみと模擬回答ありの2回、資料横断検索と該当なしの動作を確認します。実機の Word 操作や AI の回答精度は対象外です。

[要件・設計・出典](../../docs/references/manual-ocr-webui.md)
