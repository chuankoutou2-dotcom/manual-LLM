# WSL 移行キット第 1 版の検証記録

2026-12-26 UTC。対象のソースは 582dadf。利用者向けの説明は [移行手順書](README.md) を参照。Docker Desktop を使う旧手順とは併用しない。

## 配布範囲

- [配布物](../../outputs/wsl-bundle/) の manual-wsl-1.tar.gz と照合ファイルは起動用キット。個人設定・モデル・実資料・Docker イメージは含まない。
- Docker イメージの圧縮ファイル manual-local-ui-1.tar.gz は別保管。1,353,434,646 バイト。SHA-256 は 3ec775455ee24b69c1f92f9b6c12a652f80633814f7779a1581ecae2f72f06d1。
- Docker イメージ manual-local-ui:1 の ID は sha256:adfbca0b5f54d89d77b854279fe02c046e07490f2aa6c2467de5e793a1cf0ac0。アプリ本体を社外に配布する場合は依存ソフトのライセンスを別途確認する。[モデルの情報とライセンス](../../docs/references/manual-ocr-webui.md) も参照。
- クラウド検証環境は Linux x86-64、Docker Engine 29.9.2、Compose v2.40.3。Windows PC には未導入。

## 検証の再実行

他の利用者のデータがない専用環境で行う。リポジトリのルートから次を実行する。テスト側には manual-ocr のテスト用依存関係、Playwright と Chromium、日本語フォント、Tesseract が必要。配布版の起動にはテスト用依存関係は不要。

```bash
dest=$(mktemp -d)
python3 workspace/wsl-bundle/package.py "$dest"
tar -xzf "$dest/manual-wsl-1.tar.gz" -C "$dest"
(cd workspace/manual-ocr && python3 -m unittest discover)
PYTHONPATH="$PWD/workspace/manual-ocr" CHROMIUM_PATH=/usr/bin/chromium \
  python3 workspace/wsl-bundle/check_container.py "$dest/manual-wsl"
```

統合試験は上記のイメージを登録した環境で行う。検証版を登録する場合は、先に別保管の圧縮ファイルを dest 直下に置き、展開先の load_image.py を使う。

開発者が自分で再構築する場合は、既存の同名タグがない専用の Docker 環境を使う。展開先の manual-wsl で docker build -t manual-local-ui:1 . を実行する。ビルドは外部通信を伴う。今回のクラウドでは TLS 検証用に BuildKit の一時マウント --secret id=build_ca,src=/etc/ssl/certs/ca-certificates.crt を追加。配布時には組み込み不要。ベースイメージ・間接依存の更新で別の ID になりうる。再構築したイメージに検証版の照合値は流用しない。

## 確認結果

| 試験 | 結果 |
|---|---|
| 回帰試験 | 111 件成功 |
| 移行の確認 | docker image save から圧縮、照合、同じクラウドの Docker で image load。元と同一 ID。キット 41 ファイルと配布用ソースの一致も確認 |
| 画面操作 | Chromium と Open WebUI で管理者登録・認証、合成 Word の追加、変更前の承認、更新、旧版復元、検索に成功 |
| 文書・履歴 | 合成 Word の見出し範囲が LibreOffice で 2 ページから 1 ページへ変化。正常停止後にアカウント別のチャット・添付コピーと SQLite の整合性を確認 |
| 通信 | UI のネットワーク機器はループバックのみ。Docker 公開ポートなし。予約試験用アドレスへの接続は経路なし。ホスト側の中継は 127.0.0.1 に限定 |
| AI 構成 | CDI 指定を含む Compose 構成の解釈に成功。別の試験で GPU 指定を外し、Ollama を Python の模擬サーバーに置換。2 モデルへの情報照会、専用ネットワーク名前空間での起動、モデルの読取専用マウント、AI への資料マウントなしを確認 |
| 異常系 | ポート競合、存在しない資料先、資料・モデルの重複、版未固定の AI タグ、破損した圧縮ファイル、同名の異なるイメージを拒否。最後のケースは模擬応答 |

実機の WSL から Windows ブラウザーへの接続、D ドライブでのアプリ全体の動作、実機の電源断、Microsoft Word とのページ差、実モデルの推論と負荷は確認していない。ネットワーク制限はコンテナ単位。ホストのブラウザーや他のソフトを制限する機能は含まない。
