# progress: AI 同士の進捗共有

1 タスクにつき 1 ファイルです。全員で 1 つの表を編集すると競合するため、一覧表は作らず、下のコマンドで確認します。

## 進捗を確認する

まだ `main` に取り込まれていない、他のブランチの進捗も含めて表示します。

```bash
git fetch --all --prune && git fetch --prune origin "refs/heads/*:refs/remotes/origin/*" &&
git grep -E "^(status|owner|updated|branch):" $(git for-each-ref --format="%(refname)" refs/remotes/origin) -- progress/tasks
```

手元の、まだコミットされていない分も含めて見るとき:

```bash
grep -rE "^(status|owner|updated):" progress/tasks
```

同じタスクが複数のブランチにある場合は、`updated` が新しいものを正とします。

## タスクを始める

```bash
cp progress/TEMPLATE.md progress/tasks/YYYYMMDD-task-name.md
```

記入したら、**作業を始める前に**コミットしてプッシュします。プッシュするまで、別の環境にいる AI からは見えません。

## status の値

| 値 | 意味 |
| --- | --- |
| `todo` | 未着手。誰でも担当してよい |
| `in_progress` | 作業中。触る範囲は担当者のもの |
| `blocked` | 止まっている。理由と、誰の何を待っているかを「連絡」に書く |
| `review` | 作業は終わり、確認待ち |
| `done` | 完了 |

## 更新のルール

- 区切りごと、中断するとき、終えるときに更新する。
- 「記録」と「連絡」は末尾に追記し、過去の行は書き換えない。
- 他の AI のタスクファイルでは、「連絡」への追記だけができる。
- 担当を引き継ぐときは、前の担当者が引き継ぎを書いているか、人間の指示があることを確認してから `owner` を変える。

## 開始と保存

取得失敗時は判断を保留する。git ls-remote --heads origin と取得した枝を比較し、進行中の担当範囲と重なる場合は連絡欄で調整する。開始元と差分を確認し、専用枝でテンプレートの開始項目をすべて埋める。開始宣言を以下の手順で保存してから着手する。

調査完了、設計完了、各機能の実装完了、テスト完了、不具合発見、修正完了、大変更の前、長時間処理の前、中断時、終了時に保存する。突然の切断に備え、残量が見えなくても5〜10分ごとに確認し、進展があれば途中でも保存する。変化のない空コミットは不要。

1. git status --short --branch、git diff、git diff --cached で未追跡を含む対象を確認する。記録にテンプレートの工程欄を毎回追記し updated と status を更新する。空欄は「なし」「未実行」と理由を記す。
2. APIキー、パスワード、トークン、個人情報、社内資料、業務マニュアル、機密画像・ログ、モデル本体は GitHub に保存しない。未追跡ファイルや画像の中身も確認し、安全な自分の変更だけを個別に追加する。除外した差分は内容を漏らさず未保存と記す。
3. 下記の例を対象に合わせて置換する。既に他者の変更がステージされていれば停止する。未完成なら記録にもコミットにも「未完成」と書く。未確認のものは完成扱いせず outputs に置かない。

```sh
b=codex/example
git add -- progress/tasks/YYYYMMDD-example.md workspace/example/file.py
git diff --cached --check
git diff --cached
# 内容と送信先を確認してから実行
test "$(git branch --show-current)" = "$b" && test "$b" != main &&
git commit -m '未完成：入力処理まで。次は保存テスト' &&
git push origin "HEAD:refs/heads/$b" &&
remote=$(git ls-remote --exit-code origin "refs/heads/$b") &&
test "$(git rev-parse HEAD)" = "$(printf '%s' "$remote" | cut -f1)" &&
git rev-parse HEAD
```

4. 失敗や照合不能なら保存成功と報告しない。ローカル ID と失敗理由を手元に残し、接続・権限・枝名を確認する。先行変更なら再取得し git log --left-right --oneline HEAD...origin/$b で比較して担当者と調整する。強制 push はしない。解消後に未送信分を通常 push し再照合する。
5. 自分自身の ID は記録に埋め込めない。直前に確認した ID と反映状態を記載し、今回分は照合後の報告と次の記録で示す。最終分は GitHub の履歴と先端で確認する。

## 中断時

新規作業を止め、差分を確認し、記録と引き継ぎに未完了項目・次の一手・中断理由・再開条件を追記する。待ちがあれば blocked とする。安全な変更をコミット、作業枝へ push、照合し、理由と条件が残ったことを確認する。突然停止なら最後に届いた地点から調べる。

## 別の担当者が再開するとき

1. 共通ルールと関連資料を読む。手元の変更を保護し、上記の全枝取得を行う。
2. git show "origin/$b:progress/tasks/$task" で対象記録を読む（b は枝名、task はファイル名）。git log -1 "origin/$b" で先端を確認する。
3. 記録の基点からの差分を git diff "$base" "origin/$b" で読み、既存実装・テスト・実行結果と照合する。base は開始 ID。実装不足と検証不足を分け、既存部分を作り直さない。
4. 元環境、別枝、PR、パッチにしかない変更を調べる。取得不能なら範囲を人間に報告し、復元・再実装の許可を得る。
5. 人間の指示または既存の引き継ぎ承認を確認する。未承認なら担当を変えない。承認後、クリーンな対象枝で先端一致を確認し、owner・updated・status を更新、旧担当・承認根拠・再開点を追記して保存し、残作業から再開する。
