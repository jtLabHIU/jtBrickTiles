# ビルドと起動の仕様

> [AGENTS.md](../AGENTS.md) から分けた文書です。`scripts/build`・`scripts/build-editor.sh`・`scripts/flash`・`scripts/start` や、監視・停止の処理を変える前に読みます。
> 検証の経緯は [build-start-verification.md](../records/archive/build-start-verification.md) にあります。

## 共通

- Windows専用です。`ETROBO_OS` が `win` でない場合は、エラーにします。例外は、Macでの `build [editor]` と `start [editor]` です（「Macでのビルドと起動」）。
- 対象を省略した場合はeditorを対象とします。
- 変更の有無は調べず、コマンドとオプションに従ってビルドします。
- VMや関連workspaceの成果物が不足・古い場合も、確認や追加のビルドをせずにそのまま使います。必要に応じて `--rebuild` か `--refresh` を使います。
- 失敗した場合は、失敗した対象、原因、確認先を示します。
- editorかDesktopを使う `build [editor]`・`build desktop`・`build dist`・`start [editor]`・`start desktop` は、最初に `logs/node-update.state` の記録と今のNode.jsのバージョン・クローン先を比べ、
  違えば `jtBrickTiles install` を案内して止めます。有効化は準備ができていなくてもシェルを開くためです。
- Node.jsのバージョンは、いつでもプロジェクト全体で統一します。`build` と `start` のすべての対象で、実際に有効なバージョンを `scratch-editor/.nvmrc` と比べ、違えば止めます。自動では切り替えません。
  - ロックの取得、ログの上書き、ほかのプロセスの停止より前に、一度だけ確かめます。途中で切り替えられた場合は見つけられません。
  - `build microbit` ではWSLの `node` を、それ以外ではWindowsの `node.exe` を調べます。Windowsでは、`windows-npm.ps1` が使うもの（`NVM_SYMLINK` を優先）と、
    s3hの `build.command` などが使うPATHの先頭のものの両方を調べます。
  - バージョンが違えば `jtBrickTiles activate`、PATHの先頭に別のNode.jsがあればPATHの見直し、`.nvmrc` を読めなければ `jtBrickTiles install` を案内します。調べられなかった場合は、違う場合と区別して示します。
  - 先頭の `v` と改行コードの違いは無視します。`install` から呼ばれる `build` では確かめません。
- 同時実行は `scripts/operation-locks.sh` のロックで防ぎます。取るロックは次のとおりです。

| コマンド | editor | desktop | s3h | pxt |
|---|---|---|---|---|
| `build editor`・`start editor` | ○ | | | |
| `build desktop`・`start desktop` | ○ | ○ | | |
| `build s3h` | | ○ | ○ | ○ |
| `build dist` | ○ | ○ | ○ | ○ |
| `build microbit`・`flash` | | | | ○ |
| `start s3h` | | | ○ | |

## build

- `build [editor]`：GUIをビルドします。
  - `--rebuild`：VMもビルドします。
  - `--refresh`：`task-herder`、`scratch-storage`、`scratch-svg-renderer`、`scratch-paint`、`scratch-render`、`scratch-vm`、GUIの順にビルドします。
    `scratch-media-lib-scripts` は含めません。依存パッケージの再インストールや `node_modules` の削除は行いません。
- `build desktop`：VMとGUIを必ずビルドし、GUIをDesktopにリンクして、Desktopをコンパイルします。配布パッケージは作りません。
  `--refresh` では、editorの `--refresh` と同じworkspaceをビルドします。`--rebuild` は受け付けません。
- `build dist`：`build desktop --refresh` と同じ処理のあと、Desktopの `dist/win-unpacked` を作り、s3hと合わせて配布フォルダーを作ります。
- `build s3h`：既存のDesktopの `dist/win-unpacked` とs3hを合わせて、配布フォルダーを作ります。Desktopはビルドしません。
- `build microbit [uart|gatt]`：`pxt-jtbricktiles` の `microbit/build.sh` で、UART版・GATT版のV1用とV2用のhexを作ります。省略すると両方です。
  - WSL側のNode.jsで、コマンドライン版のMakeCodeを動かします。
  - 指定した分がすべてできたときだけ、リポジトリのhexを置き換えます。コミットはしません。
  - 使ったMakeCodeの版が各プログラムの `THIRD_PARTY_NOTICES.md` の表と違う場合は、置き換えずにエラーにします。
  - 実機で確かめていないhexが配布物に入らないように、`build dist`・`build s3h` からは呼び出しません。
  - 確認用の `jtbricktiles-gatt-check` は対象にしません。
- 配布フォルダーは `repos/jtBrickTiles-win32-x64`（クローン先の直下）で、既存のものは置き換えます。その中のアプリが実行中の場合は、ビルドを始める前にエラーにします。
  - 入り口は `jtBrickTiles.exe` です。中身はjtS3Hで、Desktopを起動します。s3hのアプリの名前は `jtS3H` のままで、組み立てるときにファイル名だけを変えます。
  - jtBrickTilesのリポジトリの中には置きません。WSL側のファイルシステムで、Windowsの `cmd.exe` が作業フォルダーにできないためです。
- 配布フォルダーは、次の順に作ります。
  1. `scripts/assemble-dist.sh --check` で、既存の配布フォルダーが実行中でないことと、同梱するもの（Desktopの `dist/win-unpacked` と、`pxt-jtbricktiles` の `microbit/` のプログラム）がそろっていることを確かめます。
     問題があれば、何もビルドせずにエラーにします。`build dist` では、時間のかかるビルドの前にも、実行中でないことと `microbit/` を確かめます（`--check-start`）。
  2. s3hの `scripts/build.command --overwrite` で、jtS3Hのアプリと外部アプリの検証とパッケージ作りを行います（`s3h/jtS3H-win32-x64`）。
  3. `scripts/assemble-dist.sh` で、s3hのパッケージを `repos/` の一時フォルダーに移し、`microbit/` のUART版・GATT版（確認用の `jtbricktiles-gatt-check` は除く）と
     Desktopを加えます。完成してから既存の配布フォルダーと入れ替えるため、途中で失敗しても前の配布フォルダーが残ります。
  他者への再配布時には、別途ライセンスと対応ソースの条件を確認します。

## flash

- `flash [uart|gatt]`：リポジトリにあるhexを、USBでつないだmicro:bitに書き込みます。省略すると `uart` です。hexは作りません。
- `flash <hex> [<V2用のhex>]`：指定したhexを書き込みます。2つ指定すると、V1用とV2用です。1つのときは、つないだ台で動かないhexなら書き込みません。
  両方の版に対応するhexは種類 `0A` のレコードで、V2専用のhexはV1の容量（256KB）を超える番地で見分けます。
- `scripts/windows-flash.ps1` が、MICROBITドライブの `DETAILS.TXT` からV1かV2かを調べ、合うhexを選びます。
  1台もない場合（5秒待ちます）、2台以上ある場合、版が分からない場合は、書き込まずにエラーにします。
- コピーのあと、ドライブがつなぎ直されるまで待ち、`FAIL.TXT` があればその内容を示してエラーにします。
  書き込みが終わるとドライブが外れるため、コピーのエラーだけでは失敗としません。
- `--repeat`：1台ずつつなぎ替えて、続けて書き込みます。micro:bitが書き込みに失敗したとき（`FAIL.TXT`）は、つないだまま3秒待って、1回だけ書き直します。MakeCodeのタブが開いていると、挿したmicro:bitに自動でつながり、書き込みが失敗しやすくなるためです。書き終わった台には、つないだままではもう一度書き込みません。失敗しても続けます。
  Ctrl+CではPowerShellがすぐに終わり、後始末をできないため、台数の集計と最後の表示は `scripts/flash` が行います。

## start

- `start [editor]`：GUIの開発サーバーを起動します。GUIのコンパイルはwebpackに任せ、`build editor` は呼び出しません。
  `--rebuild` と `--refresh` では、起動前にVMまたは関連workspaceをビルドします。
  ブラウザは自動で開かず、URLを表示します。コンパイル後に手動で開き、既存のeditorのタブがあればそれを使います。
- `start s3h`：`build s3h` を呼び出さず、Electronでソースを直接実行します。
- `start desktop`：毎回 `build desktop` を実行してから起動します。配布前などのDesktopの確認に使います。
- editorとs3hは別々に起動し、互いに起動・再起動しません。どの順で起動・再起動しても接続できるようにします。
  s3hとの切断後、WebSocketは自動でつなぎ直します。Meshのホスト・参加状態と受信済みのセンサー値は破棄するため、ホスト・参加のブロックは実行し直します。

### ポートと起動中の処理

- editorとDesktopは8601（`PORT` で変更可）、s3hは5963を使います。
- ポートが使われている場合は、使っているプロセスを表示し、y/Nの確認で承認された場合だけ停止します。
- 同じ対象を起動中の場合は、安全に特定できれば、y/Nの確認のうえで停止して置き換えます。ビルド中の処理は停止しません。
- 端末がない場合や、プロセスを特定できない場合は、起動を中止します。

### 変更の反映

- editor：GUIとVMのソースの変更を自動で反映します。コンパイルエラーは表示し、監視を続けます。
  再読み込みで、保存していないプロジェクトが失われることは許容します。
- storage・render・svg-rendererの成果物は、普段の開発では変わらない前提です。変更した場合は `--refresh` でビルドします。
- s3h：`src`・`asset`・`package.json` の変更で自動的に再起動します。正常終了時は監視も終え、異常終了時はソースの変更を待って再起動します。
- Desktop：自動では反映しません。起動し直します。

### 停止

- Ctrl+Cでは、その起動に属するWindows側のプロセス（サーバー、Electron、監視）だけを停止します。別に起動したeditor・s3hやブラウザは停止しません。
- 停止の対象は、起動ごとの `jtBrickTiles-start-…` のトークンで見分け、親のプロセスから順に止めます。
- Scratchのウィンドウは保存確認なしで閉じる場合があるため、事前にプロジェクトを保存します。

## Macでのビルドと起動

`ETROBO_OS=mac` では、`build [editor]` と `start [editor]` を `scripts/editor-mac.sh` が行います。`--rebuild` と `--refresh` の意味、editorのロック、ログの場所は、Windowsと同じです。違いは次のとおりです。

- npmは、`activate` で有効にしたNode.jsのものを使います。版が `.nvmrc` と違えば止めます。`logs/node-update.state` は使いません。
- `build` は、公開ページと同じ形のページを `packages/scratch-gui/build` に作ります。Desktop用の `dist` は作りません。
- 一度もビルドしていない関連workspaceがあれば、オプションにかかわらず、先に全部をビルドします。Macの `install` はビルドをしないためです。
- ポートが使われている場合や、同じ対象を起動中の場合は、止めるかを尋ねずにエラーにします。
- `NODE_OPTIONS` が未設定なら、ビルドでも起動でも、Node.jsのメモリの上限を4GBにします。

## 副作用

- GUIのリンクは残ります。生成物、Windows npmのグローバルリンク、scratch-desktopの依存関係を変更し、外部通信を行う場合があります。
- 各workspaceのビルドは、`dist/` などの生成物を削除・再生成する場合があります。
- 配布物の生成では、electron-builderがネイティブ依存関係を再ビルドし、`node_modules` を変更する場合があります。
- s3hの依存関係は事前に準備しておきます。

## ログ

- ビルドは `logs/build_<repository-name>.log`、起動は `logs/start_<repository-name>.log` に保存し、実行のたびに上書きします。
- `start` の出力は、Electronのものも含めてターミナルにも表示します。
