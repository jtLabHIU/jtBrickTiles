# scratch-editorを変えるときの注意

> [AGENTS.md](../AGENTS.md) から分けた文書です。jtLabのコード（拡張機能など）の変更・テスト・コミットの前に読みます。scratch-editorのAGENTS.mdは
> 大元のもので、更新を取り込むときの衝突を避けるため、jtLabの注意はここに書きます。

## テストとESLint

- 依存関係はWindowsのnpmで導入されているため、VMのテストとESLintはWindows側のNode.jsで実行します。
  - VMの例（WSLから、scratch-vmのディレクトリで）:
    `cmd.exe /c "node ..\..\node_modules\tap\dist\esm\run.mjs --disable-coverage test\unit\test_extension_jtv2microbit.js test\integration\internal-extension.js"`
- Macでは、`jtBrickTiles activate` のあと、scratch-vmのディレクトリで `node ../../node_modules/tap/dist/esm/run.mjs --disable-coverage <テスト>` と
  `node ../../node_modules/eslint/bin/eslint.js <ファイル>` を実行します。統合テストの前に、関連するパッケージ（`.github/workflows/pages.yml` と同じ順）をビルドします。
- VMの統合テストは、s3hが起動中だとポート5963に接続して終了せずタイムアウトします。s3hを止めてから実行します。
- scratch-editorのjtLabのファイル（`scratch3_jt*`・`jtmicrobit/`・`src/io/helper.js` と、それらのテスト）を変更するときは、
  そのファイルがESLintのエラーなしで通るようにします。変更した部分には警告を残さず、そのファイルにもともとある警告も、
  できる範囲で直します。`@license` は `MIT` と書き、`@version` はセマンティックバージョニングの形にして、
  日付の印を `+` のあとに残します（例：`0.2.0+261213a`）。ESLintは、WSLからscratch-vmのディレクトリで
  `cmd.exe /c "node ..\..\node_modules\eslint\bin\eslint.js <ファイル>"` のように実行します。

## コミット

- etrobo環境の `git` は、etroboのPATHを外して実行するラッパーです。nvmのNode.jsもPATHから外れるため、
  scratch-editorのコミット時のフック（commitlint）がシステムのNode.js v12で動いて失敗します。
  nvmで `.nvmrc` のNode.jsを有効にし、`/usr/bin/git` でコミットします。

## 大元の取り込み（scratch-editor・scratch-desktop）

- 取り込みは、jtBrickTilesのメジャーアップデートのときを基本とし、頻繁には行いません。
- 取り込みだけは、Squashせずマージコミットで入れます。どこまで取り込んだかをGitに残し、次の取り込みで同じ衝突を繰り返さないためです。
- 取り込みのPRには、ほかの変更を混ぜません。題名は `chore: merge upstream ...` の形にし、本文の最初に「Squashしない」と書きます。
- 作業ブランチへのコミットとpushも、ユーザーに確認します。
- リポジトリの設定で、マージコミットを禁止しません。

## 拡張機能の一覧

- GUIの拡張機能の一覧（`scratch-gui/src/lib/libraries/extensions/index.jsx`）は、名前が `FormattedMessage` の項目を
  アイコン画像のURL（`iconURL`）で見分けます。同じ画像を使う項目が2つあると、どちらを選んでも先の項目が追加されます
  （ブラウザのConsoleに `Encountered two children with the same key` が出ます）。同じ画像を使う場合は、
  別のファイル名で複製して使います（例：`microbit/microbit-uart.png`）。
