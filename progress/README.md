# progress: AI 同士の進捗共有

1 タスクにつき 1 ファイルです。全員で 1 つの表を編集すると競合するため、一覧表は作らず、下のコマンドで確認します。

## 進捗を確認する

まだ `main` に取り込まれていない、他のブランチの進捗も含めて表示します。

```bash
git fetch --all --prune && git grep -E "^(status|owner|updated):" $(git for-each-ref --format='%(refname:short)' refs/remotes | grep /) -- progress/tasks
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
