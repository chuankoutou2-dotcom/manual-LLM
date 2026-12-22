# ローカルで動かすモデルと実行ソフトの候補

確認日: 2026-12-22

## 実行ソフト: Ollama

公式ドキュメントで確認した内容です。

- Windows 10 22H2 以降。NVIDIA GPU の場合はドライバー 551.61 以降([出典](https://github.com/ollama/ollama/blob/main/docs/windows.mdx))
- PC 内で動かす限り、質問や資料は Ollama 社に送られない。クラウド機能は `OLLAMA_NO_CLOUD=1` で無効にできる([出典](https://github.com/ollama/ollama/blob/main/docs/faq.mdx))
- 既定の待ち受けは `127.0.0.1:11434` で、他の PC からは接続できない(出典は同上)
- **VRAM 24 GiB 未満では、一度に扱える長さの既定値が 4k トークンと短い。** 検索した資料を渡すと足りなくなりやすいため、明示的に設定する([出典](https://github.com/ollama/ollama/blob/main/docs/context-length.mdx))

## 回答用モデルの候補

モデル名・サイズ・ライセンスは、Ollama の公式ページで確認しました。どの VRAM 容量に割り当てるかは、サイズからの**推測**です。日本語の回答品質と実際の VRAM 使用量は**未検証**です。

| VRAM | 第一候補 | サイズ | 比較用 | サイズ |
| --- | --- | --- | --- | --- |
| 8 GB | `gemma4:e4b-it-qat` | 6.1 GB | `qwen3.5:4b-q4_K_M` | 3.3 GB |
| 12 GB | `gemma4:12b-it-qat` | 7.2 GB | `qwen3.5:9b-q4_K_M` | 6.6 GB |
| 16 GB | `gemma4:12b-it-qat` | 7.2 GB | `qwen3.5:9b-q8_0` | 10 GB |
| 24 GB 以上 | `gemma4:26b-a4b-it-qat` | 16 GB | `qwen3.6:27b-q4_K_M` | 17 GB |

- サイズはダウンロード量。実際には、会話や資料を扱う分と検索用モデルの分の VRAM が追加で必要になる。
- ライセンスは、ページで確認した `gemma4` の 4 種(e4b・12b・12b-qat・26b)と `qwen3.5:9b` が Apache License 2.0。ほかは使う前に確認する。
- 第一候補と比較用のどちらがよいかは、実際の資料と日本語の質問で比べて決める。

出典: [gemma4](https://ollama.com/library/gemma4/tags)、[qwen3.5](https://ollama.com/library/qwen3.5/tags)、[qwen3.6](https://ollama.com/library/qwen3.6/tags)

## 検索用(埋め込み)モデルの候補

| モデル | サイズ | 一度に扱える長さ |
| --- | --- | --- |
| `qwen3-embedding:0.6b` | 639 MB | 32K |
| `bge-m3` | 1.2 GB | 8K |
| `embeddinggemma` | 622 MB | 2K |

- 同じ条件で日本語の性能を比べた資料は見つからなかった。実際の資料と質問で比べて決める。
- ライセンスは未確認。使う前に確認する。

出典: [qwen3-embedding](https://ollama.com/library/qwen3-embedding/tags)、[bge-m3](https://ollama.com/library/bge-m3/tags)、[embeddinggemma](https://ollama.com/library/embeddinggemma/tags)
