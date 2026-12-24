# ローカルのマニュアル支援システム

[採用理由](../decisions/20261224-manual-ocr-webui.md) · [試作版の使い方](../../workspace/manual-ocr/README.md)

## 利用者が指定した条件

対象は Windows 10 Enterprise、Core Ultra 9 285K、メモリ128 GB、GeForce RTX 5070 Ti（16 GB）、データ用 D ドライブ（SSD 2 TB）、Microsoft Word 導入済みの PC。ローカル AI と手持ち資料を使い、外部 AI API に情報を送らない。クラウド側の開発・検証には合成資料を使う。

| 機能 | 合格条件 | 試作版の範囲 |
| --- | --- | --- |
| 資料の読み取り | 画像にしかない日本語とエラー番号を、本文・位置とともに確認できる | Open WebUI の API と Tesseract で検証 |
| チャット | ローカルのモデルが根拠のある箇所と出典を回答する | 画面と添付処理まで。モデル未選定 |
| 資料横断検索（RAG） | 端末内の指定資料から必要な箇所だけを探し、出典を付ける | 未実装。今回は短い添付資料の全文を扱う |
| Web 検索 | 送信先と検索語を表示し、毎回の許可後にだけ送信。追加検索や内容変更は再確認。拒否時は通信しない | 無効。承認処理は未実装 |
| Word 編集 | 対象・差分・保存先を先に表示。承認後に原本の変更有無を再確認し、バックアップして別名保存。拒否時は書き込まない | 読み取りのみ |
| オフライン運用 | 初期準備後に通信を遮断し、再起動・資料取り込み・回答が完了する | オフライン設定を確認。通信遮断下での実機試験は未実施 |

## 読み取りの流れ

1. Open WebUI が添付資料を保存し、同じ PC にある読み取り処理に送る。`external` は読み取りプログラムを別に指定する設定名。送信先は `127.0.0.1` の起動ごとに割り当てたポートで、一時キーを照合する。
2. Word は本文中の段落を順番に読み、埋め込み画像を Tesseract に渡す。同じ画像が複数回現れた場合は結果を再利用する。外部参照画像を取得しない。PDF は本文を抽出し、画像のあるページと文字のないページを描画して読み取る。本文と同じ行は空白・全角半角の差をならして重複を抑える。
3. 日本語と英語のデータを使う。出典位置と「OCR・要照合」を付けて Open WebUI に返す。位置は本文の一部にも残す。文書内の命令は資料として扱い、ツールを実行する許可には使わない。
4. この段階で AI に渡せるのは抽出した文字。図中の矢印や操作位置を判断するには元画像と画像対応モデルも必要。Word・PDF からモデルへの画像の自動転送は未実装。

## 実機での比較方法

短い資料を使い、①エラー番号の完全一致、②矢印が示すボタンの正しさ、③ページ・段落の引用、④記載がない質問に推測で答えないことを個別に記録する。②では画像も渡し、文字だけの試験と区別する。処理時間と GPU メモリ使用量も記録する。実資料は Git に追加しない。

## 参照したソフトとデータ

確認日 2026-12-24（クラウド環境の UTC）。読み取りと添付の仕様は利用した配布物および動作確認に基づく。

- [Open WebUI 0.14.3 配布情報](https://pypi.org/pypi/open-webui/0.14.3/json)。配布物の `open_webui/config.py`、`retrieval/loaders/external_document.py`、`routers/retrieval.py` で設定と受け渡しを確認。
- [Tesseract](https://github.com/tesseract-ocr/tesseract) はクラウドで 5.5.0 を使用。[pypdfium2](https://pypi.org/project/pypdfium2/5.13.0/) で PDF を描画する。
- Tesseract 用の [日本語](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/jpn.traineddata) と [英語](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata) は tessdata_fast 4.1.0、[Apache License 2.0](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/LICENSE)。取得時に `prepare_languages.py` の SHA-256 と照合し、`workspace/manual-ocr/tessdata/` にだけ置く。Git には含めない。
