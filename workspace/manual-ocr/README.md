# 画像入りマニュアルを Open WebUI で読む

Word や PDF を添付すると、本文に加えて画像内の日本語と英数字を Tesseract で読み取ります。Open WebUI はブラウザの操作画面です。AI モデルは別に用意します。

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

1. 専用ブランチ `codex/manual-ocr-webui` のファイルを D ドライブに展開します。エクスプローラーで `workspace` → `manual-ocr` を開きます。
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

## 取り扱いと制限

- 対象は信頼できる通常の `.docx`、`.pdf`、`.png`、`.jpg`、`.jpeg` です。50 MiB まで、PDF は100ページ、Word は画像300箇所まで。大きな資料は章ごとに分けます。検索用データベースは未接続で、AI が一度に読める量にも上限があります。
- Word 本文と表内の段落、標準形式の埋め込み画像が対象です。段落番号は空段落・表を含む内部の通し番号です。ヘッダーや旧形式の図、複雑な配置には未対応です。PDF のページ番号は先頭を1とします。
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
```

未対応の拡張子を拒否するテストでは「読み取り失敗 ValueError」が出ます。`check_webui.py` は一時環境に Open WebUI を起動し、合成した3形式の資料を API で取り込んで内容と設定を検証し、終了します。`check_models.py` ではさらに模擬 Ollama でモデルの初期選択・一覧と画像・文章の転送先を確認します。どちらも実機の Word 操作や AI の回答精度は対象外です。

[要件・設計・出典](../../docs/references/manual-ocr-webui.md)
