# docs: 資料

- `references/`: 仕様、調査結果、参考情報。1 テーマ 1 ファイル。
- `decisions/`: 決定事項。`YYYYMMDD-<内容>.md` の名前で、「決定」「理由」「見送った案」を書く。決定を変えるときは古いファイルを消さず、新しいファイルを作って互いにリンクする。

外部の情報には、出典 URL と確認日を必ず書きます。著作物は全文を転載せず、要約とリンクにします。

## 資料一覧

資料を追加したら、ここに 1 行追記します。

| ファイル | 内容 |
| --- | --- |
| [Tesseract と Open WebUI の採用](decisions/20261224-manual-ocr-webui.md) | 決定と理由 |
| [マニュアル支援システム](references/manual-ocr-webui.md) | 要件、試作版の構成、検証範囲と出典 |
| [2モデルの使い分け](decisions/20261224-qwen-models.md) | 画像の確認と文章の校正、導入保留 |
| [作業者の引き継ぎ](references/worker-handover.md) | 保存確認と再開の手順 |
