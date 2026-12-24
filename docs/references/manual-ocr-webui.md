# ローカルのマニュアル支援システム

[採用理由](../decisions/20261224-manual-ocr-webui.md) · [試作版の使い方](../../workspace/manual-ocr/README.md)

## 利用者が指定した条件

対象は Windows 10 Enterprise、Core Ultra 9 285K、メモリ128 GB、GeForce RTX 5070 Ti（16 GB）、データ用 D ドライブ（SSD 2 TB）、Microsoft Word 導入済みの PC。ローカル AI と手持ち資料を使い、外部 AI API に情報を送らない。クラウド側の開発・検証には合成資料を使う。

| 機能 | 合格条件 | 試作版の範囲 |
| --- | --- | --- |
| 資料の読み取り | 画像にしかない日本語とエラー番号を、本文・位置とともに確認できる | Open WebUI の API と Tesseract で検証 |
| チャット | ローカルのモデルが根拠のある箇所と出典を回答する | 2モデルを選定。模擬 Ollama で接続と送信先を検証。回答品質は未検証 |
| 資料横断検索（RAG） | 端末内の指定資料から必要な箇所だけを探し、出典を付ける | 指定フォルダーの語句検索と出典付き回答を実装。実際の Open WebUI と模擬 Ollama で検証 |
| Web 検索 | 送信先と検索語を表示し、毎回の許可後にだけ送信。追加検索や内容変更は再確認。拒否時は通信しない | 無効。承認処理は未実装 |
| Word 編集 | 対象・差分・保存先を先に表示。承認後に原本の変更有無を再確認し、バックアップして別名保存。拒否時は書き込まない | 読み取りのみ |
| オフライン運用 | 初期準備後に通信を遮断し、再起動・資料取り込み・回答が完了する | オフライン設定を確認。通信遮断下での実機試験は未実施 |

## 読み取りの流れ

1. Open WebUI が添付資料を保存し、同じ PC にある読み取り処理に送る。`external` は読み取りプログラムを別に指定する設定名。送信先は `127.0.0.1` の起動ごとに割り当てたポートで、一時キーを照合する。
2. Word は本文中の段落を順番に読み、埋め込み画像を Tesseract に渡す。同じ画像が複数回現れた場合は結果を再利用する。外部参照画像を取得しない。PDF は本文を抽出し、画像のあるページと文字のないページを描画して読み取る。本文と同じ行は空白・全角半角の差をならして重複を抑える。
3. 日本語と英語のデータを使う。出典位置と「OCR・要照合」を付けて Open WebUI に返す。位置は本文の一部にも残す。文書内の命令は資料として扱い、ツールを実行する許可には使わない。
4. この段階で AI に渡せるのは抽出した文字。図中の矢印や操作位置を判断するには元画像と画像対応モデルも必要。Word・PDF・PowerPoint からモデルへの画像の自動転送は未実装。

## 資料を横断して探す

起動時に `--documents` で資料フォルダーを明示した場合、Open WebUI の選択欄に「資料検索」（`manual-search:local`）が加わる。検索を選んだときだけ、次の処理を行う。[操作例](../../workspace/manual-ocr/README.md#フォルダー内の資料をまとめて探す)

1. [読み取り処理](../../workspace/manual-ocr/reader.py)が、指定場所の直下の Word、PDF、PowerPoint、PNG、JPEG を読み取る。資料名・位置・本文を分けて保持する。PowerPoint はスライドの表示順を使う。破損で読み取りが中断した資料は除外する。
2. [検索処理](../../workspace/manual-ocr/manual_search.py)が本文を500文字以内に分割し、長文では80文字重ねる。英数字は語単位、日本語は連続する2文字を使い、出現頻度と希少性で候補を順位付けする。英字と数字を含む型番は完全一致を求める。同じ資料の同一抜粋を除き、最大4件を残す。意味の近い言い換えを探す埋め込みモデルは使わない。
3. 候補がなければ AI を呼び出さず「指定した資料に該当箇所が見つかりませんでした」と返す。検索単独では抜粋をそのまま示す。
4. `--ollama` を併用すると、[文章用の Qwen3 14B](../../workspace/manual-ocr/local_models.py) に、固定の指示と最後の質問、番号付き候補本文を渡す。応答の出典番号を索引と照合して、資料名・位置・抜粋を付ける。根拠がない場合は該当なし、不正な出典や応答エラーの場合は候補だけを表示する。出典番号の検査だけで回答の正確性は保証できない。

検索用の索引はプロセスのメモリ内にあり、再起動で再作成される。原本の更新や削除後は再起動が必要。Open WebUI の履歴に残る抜粋は別途管理する。1人用を前提に、ループバックと起動ごとの一時キーで検索窓口を制限している。フォルダー内の資料ごとの閲覧権限は設定していない。

## 2モデルの設定

[決定と使い分け](../decisions/20261224-qwen-models.md)に従い、接続設定は [local_models.py](../../workspace/manual-ocr/local_models.py) に集約する。以下は設定した識別名。モデル本体は未取得で、Windows PC へのインストールは利用者の明示的な指示まで禁止。

### 配布元で確認した仕様

確認日 2026-12-24（UTC）。Ollama の掲載値を使い、Qwen 公式の Hugging Face モデルカードと用途・ライセンスを照合した。

| 用途 | Ollama の識別名 | 表示サイズ | 量子化 | 確認時の短縮 ID | Qwen 公式のモデルカード |
| --- | --- | --- | --- | --- | --- |
| 画像と文章の入力 | [qwen3-vl:8b](https://ollama.com/library/qwen3-vl:8b) | 6.2 GB | Q4_K_M | `9cf69da2b16d` | [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) |
| 文章の入力・生成 | [qwen3:14b](https://ollama.com/library/qwen3:14b) | 9.3 GB | Q4_K_M | `bdbd181c33f2` | [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B) |

- いずれもモデル本体は4ビット系の量子化方式。画像用の 6.2 GB には、モデル本体 5.0 GB と画像処理用の部品 1.2 GB が含まれる。画像用の配布ページは必要な Ollama の版として 0.12.7 を挙げている。
- 表示サイズの合計は約 15.5 GB。実行時には会話履歴や画像処理などにも GPU メモリを使う。16 GB の GPU での同時常駐は想定せず、1モデルずつ評価する。
- [画像用のライセンス](https://ollama.com/library/qwen3-vl:8b/blobs/7339fa418c9a) と [文章用のライセンス](https://ollama.com/library/qwen3:14b/blobs/d18a5cc71b84) は Apache License 2.0。社内業務や商用での利用が可能。モデルを再配布する場合は第4条に従い、ライセンスの写しの提供、変更箇所の明示、該当する著作権表示や NOTICE の保持などを行う。資料自体の利用条件は別途確認する。
- 短縮 ID は確認時の目印で、同じタグの配布内容が後で変わる場合がある。モデル本体の完全なダイジェストと実機での動作は未確認。保存先候補は `D:\manual-LLM\models`。まだ設定していない。

### 接続時の動作

- 画面確認や検索単独の起動では Ollama 本体と通信しない。`--ollama` 指定時のみ `127.0.0.1:11434` でモデル一覧と機能を確認する。両モデルの文章生成、画像用モデルの画像入力が必要。モデルが不足する場合やリモート参照の指定を検出した場合は起動を中止する。ダウンロードは行わない。
- Ollama 本体からは上記2件だけを一覧に表示し、初期選択を画像用にする。検索単独で起動した場合は「資料検索」を初期選択にする。利用者の既存の選択は上書きしない。選択したモデルに質問を送る。資料中の図が自動でモデルに転送されるわけではない。
- クラウドで Open WebUI 0.14.3 と模擬 Ollama を使い、画面用 API の設定値、一覧、画像付きメッセージと文章の転送先を確認した。実際の AI モデル、Windows、GPU は使っていない。

## 実機での比較方法

短い資料を使い、①エラー番号の完全一致、②矢印が示すボタンの正しさ、③ページ・段落の引用、④記載がない質問に推測で答えないことを個別に記録する。②では画像も渡し、文字だけの試験と区別する。処理時間と GPU メモリ使用量も記録する。実資料は Git に追加しない。

## 参照したソフトとデータ

確認日 2026-12-24（クラウド環境の UTC）。読み取りと添付の仕様は利用した配布物および動作確認に基づく。

- [Open WebUI 0.14.3 配布情報](https://pypi.org/pypi/open-webui/0.14.3/json)。配布物の `open_webui/config.py`、`retrieval/loaders/external_document.py`、`routers/retrieval.py` で設定と受け渡しを確認。
- [Tesseract](https://github.com/tesseract-ocr/tesseract) はクラウドで 5.5.0 を使用。[pypdfium2](https://pypi.org/project/pypdfium2/5.13.0/) で PDF を描画する。
- Tesseract 用の [日本語](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/jpn.traineddata) と [英語](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata) は tessdata_fast 4.1.0、[Apache License 2.0](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/LICENSE)。取得時に `prepare_languages.py` の SHA-256 と照合し、`workspace/manual-ocr/tessdata/` にだけ置く。Git には含めない。
