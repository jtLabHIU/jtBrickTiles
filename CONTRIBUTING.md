# 開発の進め方

jtBrickTilesと、一緒に使う4つのリポジトリ（scratch-editor、scratch-desktop、s3h、pxt-jtbricktiles）を変えるときの手順です。
AIエージェントが守る決まりは [AGENTS.md](AGENTS.md) にあります。

## 流れ

1. Issueを立てるか選び、担当者を決める
2. 作業ブランチを作り、変更してテストする
3. PRを出す
4. 実装した人とは別の人か、別のセッションのエージェントが差分を確認する
5. Squash and mergeで取り込み、手元を片付ける

## 最初に一度だけ行うこと

1. [README.md](README.md) の手順で環境を準備します。リポジトリは `repos/` の中から開けます。
   `build` と `start` は、Macではeditorだけに使えます。Macでは、scratch-editorのテストとESLint、スクリプトの一部のテストもできます。ほかの対象はWindows（WSL）専用です。
2. GitHub CLI（`gh`）にログインします。`gh` は `jtBrickTiles install` が導入します。
   ```sh
   gh auth login
   ```
   作業の一覧（GitHubのProject）を `gh` で扱う場合は、権限を加えます。表示されるコードを、ブラウザで入力します。
   ```sh
   gh auth refresh -h github.com -s project
   ```
   Ubuntuの標準のAPTで入る `gh` 2.46.0では、`gh issue view`・`gh pr view` に `--json` を付けない場合と、`gh pr edit` が、
   `Projects (classic) is being deprecated` と出て失敗します。GitHubの画面で見るか、この文書のコマンドを使ってください。
3. scratch-editorとscratch-desktopはフォークなので、`gh` の宛先を大元ではなくjtLabHIUに決めておきます。
   ```sh
   (cd repos/scratch-editor && gh repo set-default jtLabHIU/scratch-editor)
   (cd repos/scratch-desktop && gh repo set-default jtLabHIU/scratch-desktop)
   ```

書き込みの権限がない場合は、GitHubで自分のアカウントにフォークし、そこにpushして `jtLabHIU` のリポジトリへPRを出します。

## 1. Issue

- 5つのリポジトリの分を、すべて [jtBrickTilesのIssue](https://github.com/jtLabHIU/jtBrickTiles/issues) に置きます。
- 作業中のものと次に行うものは、[Project](https://github.com/orgs/jtLabHIU/projects/4) の「いま」に、進める順に並んでいます。「テーマ別」では、終わっていないIssueをすべて見渡せます。
- 始める前に、担当者を設定し、IssueのステータスをIn progressに変えます。同時に進めるのは、1人1〜2件までにします。
  ```sh
  gh issue edit 12 --add-assignee @me
  gh api -X PATCH repos/jtLabHIU/jtBrickTiles/issues/12 -f status='In progress' --jq .status.name
  ```
- 大きな変更は、先に案をコメントし、確認を受けてから実装します。
- まだ構想の段階のものは、Issueではなく [docs/roadmap.md](docs/roadmap.md) に書きます。
- 作業の途中で範囲外の問題を見つけたら、直すつもりがあり内容が具体的なものは、別のIssueにします。コメントだけに残すと、Issueを閉じたときに埋もれます。
- 複数のリポジトリにまたがる場合は、必要なPRの一覧とマージの順番をIssueに書きます。

Projectは誰でも読めますが、変えられるのは管理者だけです。管理者は次のことをします。

- 新しいIssueは自動で加わりますが、「Status」は空です。Backlogを選び、「テーマ」も選んで、進める順の位置に動かします。
- 次に行う2〜3件のステータスをTodoにします。それ以外はBacklogのままにします。
- 状態はIssueの側で変えます。Projectの「Status」は、Issueのステータスに合わせて変わります。

## 2. 作業ブランチ

既定のブランチは、jtBrickTiles・s3h・pxt-jtbricktilesでは `main`、scratch-editor・scratch-desktopでは `jtBrickTiles` です。
どちらにも直接コミットしません。文書だけの変更も同じです。

変更するリポジトリのフォルダーで、既定のブランチを最新にしてから、`<Issueの番号>-<短い名前>` のブランチを作ります。

```sh
git switch main                      # フォークでは git switch jtBrickTiles
git pull --ff-only
git switch -c 12-short-name
git push -u origin 12-short-name     # -u で追跡先を設定する
```

- 追跡先を設定しないと、`jtBrickTiles repos pull` と `repos push` がそのリポジトリでエラーになります。
- 作業途中でも、セッションやマシンを変える前にpushします。pushしていない変更は、ほかのマシンから見えません。
- pushした内容は公開されます。個人情報、PC名、授業の内部事情を書かないでください。

テストの方法は、変更する場所の文書にあります。

| 変更する場所 | 読む文書 |
|---|---|
| jtBrickTilesのスクリプト | [docs/scripts-guide.md](docs/scripts-guide.md) |
| scratch-editor・scratch-desktop（コミットのときの注意もあります） | [docs/scratch-editor.md](docs/scratch-editor.md) |
| s3h | [s3hのAGENTS.md](https://github.com/jtLabHIU/s3h/blob/main/AGENTS.md) |
| pxt-jtbricktiles | [pxt-jtbricktilesのAGENTS.md](https://github.com/jtLabHIU/pxt-jtbricktiles/blob/main/AGENTS.md) |

始める前に、関係する知見が [docs/knowledge/](docs/knowledge/README.md) にないかも見てください。

## 3. PR

```sh
gh pr create --web
```

- 題名は、`feat: add ...` や `fix: keep ...` のような英語の形にします。
- 本文は、[ひな形](.github/pull_request_template.md) の項目に沿って書きます。特に「確かめていないこと」を省かないでください。
  scratch-editorとscratch-desktopでは大元のひな形が出るので、jtBrickTilesのひな形の内容に置き換えます。
- 最初の行にIssueを `jtLabHIU/jtBrickTiles#12` の形で書きます。`Closes jtLabHIU/jtBrickTiles#12` と書くと、マージしたときにIssueが閉じます。
  `Closes` は、Issueを終えるPRだけに付けます。複数のリポジトリにまたがる場合は、最後にマージするPRだけです。
- ひな形の説明用のコメント（`<!-- -->`）は、出す前にすべて消します。残すと、Squash後のコミットに入ります。
- 次の開発に役立つことが分かったら、`docs/knowledge/` にも加えます。
- 宛先が `jtLabHIU` のリポジトリの既定のブランチになっていることを確かめます。

## 4. 確認

- 実装とは別の人か、別のセッションのエージェントが差分を読み、試したことと試していないことをコメントします。
- 確認で変わったことは、マージの前にPRの本文にも反映します。本文がコミットの記録になるためです。
  GitHubのPRの画面で「Edit」を選ぶか、本文を書いたファイルを用意して、次のように置き換えます。
  ```sh
  gh api -X PATCH repos/jtLabHIU/<リポジトリ>/pulls/<番号> -F body=@<本文のファイル> --jq .html_url
  ```
- pxt-jtbricktilesはMakeCodeがGitHubから直接取り込むため、実機での確認をマージの前に済ませます。

## 5. マージと片付け

「Squash and merge」を選び、コミットの題名と本文は、PRのまま変えません。
大元（scratchfoundation）の更新の取り込みだけは「Create a merge commit」を選びます（[docs/scratch-editor.md](docs/scratch-editor.md)）。

マージしたら、GitHubのブランチを削除し、手元も既定のブランチに戻します。

```sh
git switch main                      # フォークでは git switch jtBrickTiles
git pull --ff-only
git fetch --prune
git branch -D 12-short-name
```

- Squashすると、手元のブランチは「マージ済み」と見なされず、`-d` では消せません。PRがマージされたことを確かめてから `-D` を使います。
- 戻さないままだと、追跡先がなくなり、`jtBrickTiles repos pull` が失敗します。

## 途中で引き継ぐとき

作業をpushし、担当のIssueかPRに、どこまで終わったかをコメントします。最後に「次にすること」を1〜3行で書きます。

## 経緯の探し方

```sh
git log --grep=<言葉>
gh pr list --state merged --search <言葉>
```

Issueで進める前（2026年12月まで）の経緯は、[records/](records/) にあります。
