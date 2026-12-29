# リポジトリ操作の仕様

> [AGENTS.md](../AGENTS.md) から分けた文書です。`scripts/repos`・`scripts/repository-checks.sh` やクローン先の切り替えを変える前に読みます。

## リポジトリ更新の仕様

- `jtBrickTiles repos pull` は、対象のリポジトリの現在のブランチで `git pull --ff-only` を実行します。対象の `build`・`start`・`flash` と同じロックを取り、実行中の場合は待たずにエラーにします。jtBrickTilesにはロックがありません。
- `jtBrickTiles repos push` は、追跡先をfetchし、追跡先が現在のブランチの祖先の場合だけ `git push <remote> HEAD:<追跡先>` を実行します。遅れや分岐がある場合はpushせず、`repos pull` を案内します。forceは使いません。
- 対象は `editor`（scratch-editor）、`desktop`（scratch-desktop）、`s3h`、`pxt`（pxt-jtbricktiles）、`jtBrickTiles`（アドオン自体。`records/` などを含む）で、省略時は5つすべてです。pullで実行中のスクリプト自体が書き換わる場合があるため、jtBrickTilesは最後に処理します。
- ブランチが外れている場合や追跡先がない場合はそのリポジトリをエラーにし、他のリポジトリの処理は続けます。1つでも失敗した場合は、失敗したリポジトリを示して終了コード1を返します。

## クローン先の切り替えの仕様

- クローン先の指定が既存のリンク先と異なる場合は、`--no-clone` ではエラーとし、既存のリンク先は変更しません。`--no-clone` なしでは、次の手順でクローン先を切り替えます。`jtBrickTiles repos switch` も同じ処理です。
  - 旧クローン先のリポジトリに未コミットの変更、未pushのコミット、stash、途中のGit操作がある場合は、その内容を表示してエラーにします。対象の `build`・`start` の実行中もエラーにします。
  - y/Nで確認します。端末がない場合はエラーにします。
  - 新しい場所に既存のリポジトリがある場合は、依存関係のインストール前に現在のブランチで `git pull --ff-only` を実行し、失敗した場合はエラーにします。切り替えでない通常のインストールではpullしません。
  - `--force-clean` を指定した場合は、確認のうえで、新しい場所にあるscratch-editor・scratch-desktop・s3h・pxt-jtbricktilesを未コミットなどの有無を調べずに削除し、クローンし直します。使用中のクローン先は削除せず、未コミットなどの確認も省きません。切り替えでない場合や、新しい場所が使用中のクローン先を含む場合はエラーにします。
  - 新しい場所でクローンと依存関係のインストールを終えてから、`node_modules/@scratch` のリンクが新しい場所を指すことを確認し、旧GUIを指すWindows npmのグローバルリンクを外して、最後に `repos` を張り替えます。途中で失敗した場合、`repos` は旧クローン先のままです。
  - Windowsでは、張り替えたあとに、操作のロックを保ったままDesktopを作り直します（[spec-install.md](spec-install.md) の `logs/node-update.state`）。失敗しても切り替えは元に戻さず、`jtBrickTiles install` でのやり直しを案内します。
  - 最後にすべてのロックを解放し、`scripts/activate` を実行して、有効化済みの対話シェルで終わります。
  - 旧クローン先は削除せず、生成物は引き継ぎません。

## クローン先の削除の仕様

- `jtBrickTiles repos delete` は、y/Nの確認のうえで、指定された場所のscratch-editor・scratch-desktop・s3h・pxt-jtbricktilesだけを削除します。生成物やGit管理外のファイルも含みます。それ以外のファイルは、配布フォルダー（`jtBrickTiles-win32-x64`）も含めて残し、空になった場合だけその場所自体も削除します。
- `repos` のリンク先と同じ場所、その上位、その配下を指定された場合はエラーにします。
- 未コミットの変更、未pushのコミット、stash、途中のGit操作、別のworktreeがある場合は、内容を表示してエラーにし、何も削除しません。未pushの判定は手元の追跡ブランチで行い、外部通信は行いません。
- `build`・`start` の実行中や、端末がない場合もエラーにします。
- Gitリポジトリとして使えないフォルダー（削除を中断した残りなど）は、未コミットなどを確認できないことを警告し、y/Nの確認のうえで削除します。
- 未コミットなどの確認は `scripts/repository-checks.sh` にあり、クローン先の切り替えでも使います。
