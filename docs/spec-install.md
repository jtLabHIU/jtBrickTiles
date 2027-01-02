# 環境の準備の仕様

> [AGENTS.md](../AGENTS.md) から分けた文書です。`scripts/install`・`scripts/activate` やWindows側の環境の準備を変える前に読みます。

## パスと環境変数

- アドオンの絶対パスは `$ETROBO_ADDON/$addon_name` または `$addon_dir` として扱います。
- `$NVM_DIR` は未設定時に `$HOME/.nvm` を使用します。Macでは、設定済みでも常に `$BEERHALL/.nvm` を使用します。
- Node.jsのバージョンは `repos/scratch-editor/.nvmrc` を正として扱います。
- `jtBrickTilesRepos` は実際のクローン先です。絶対パスで指定し、未指定時は、既存の `repos` リンクがあればそのリンク先を、なければ `$ETROBO_USERPROFILE/jtBrickTilesRepos` を使用します。Windows環境ではWindowsファイルシステムからアクセス可能な場所を指定します。
- WSLでは、Windows側のパス変換に `wslpath`、Node.jsのセットアップに `powershell.exe` を必要に応じて使用します。
- `repos` は実際のクローン先を指すシンボリックリンクとし、内部スクリプトからの固定された参照パスとして扱います。既存のリンク先を勝手に削除・変更しません。
- `ETROBO_ADDON_JTBRICKTILES_ACTIVATION` は有効化済みシェルでのみ `activated` を設定します。

## インストール仕様

- リポジトリ取得順は `scratch-editor`、`scratch-desktop`、`s3h`、`pxt-jtbricktiles` です。有効化時は4つのリポジトリをすべて必須とし、いずれかが不足している場合は `jtBrickTiles install` を案内します。
- `scripts/install` が実際のクローン先を準備し、`repos/` のシンボリックリンクを作成します。リンクを配置するファイルシステムはNTFSなどシンボリックリンクをサポートする必要があることをユーザーに案内します。
- `--no-clone` なしの `jtBrickTiles install` は、不足しているリポジトリをクローンします。`--no-clone` を指定した場合は、不足しているリポジトリをクローンしません。
- クローン先が指定されておらず `repos` のリンクが既にある場合は、`--no-clone` の有無にかかわらず、そのリンク先を利用します。
- クローン先の指定が既存のリンク先と異なる場合の扱いは、[spec-repos.md](spec-repos.md) の「クローン先の切り替えの仕様」に従います。
- `--no-clone` で既存の `repos` リンクがない場合、リポジトリの準備が完了するまで新しいリンクを作成しません。
- 対象ディレクトリが存在する場合は再cloneせず、Gitリポジトリとして利用します。
- 既存ディレクトリがGitリポジトリでない場合は、誤った上書きをせずエラーにします。
- 各リポジトリのログは別々に `logs/install_<repository-name>.log`へ保存します。
- `ETROBO_OS=win` ではs3h側の `scripts/install-external-apps.sh` を呼び出して外部アプリを準備します。他のOSでは呼び出しません。取得方法、依存コマンド、検証、ライセンスはs3h側で管理します。
- APTで `git`・`curl`・`build-essential`・`python3` と、開発用の `gh`・`shellcheck` を導入します。ビルドに必要なパッケージが増えた場合は、エージェントが判断して加えます。`gh` にログインしていない場合は、最後に `gh auth login` を案内します。ログインは人が行い、していなくても `install` は失敗にしません。
- WSLでは、Linux側のnvm/Node.js環境を準備し、そのインストール完了後、Windows側でのデバッグに必要なNode.js環境を`scripts/setup-windows-node.ps1` で準備します。Node.jsのバージョン管理にはnvmを使用します。
- WSLでは回帰テスト用のLinux PowerShell (`pwsh`) がない場合にAPTで準備します。パッケージが利用できなければMicrosoft公式のUbuntu向けAPTリポジトリ設定を登録します。既存のMicrosoft設定があるのに取得できない場合は上書きせずエラーにします。
- WindowsではWindows側のNode.jsを準備した後、各リポジトリの依存関係をWindows npmでインストールします。ネイティブパッケージのキャッシュ競合を防ぐため、`--foreground-scripts` でライフサイクルスクリプトを直列実行します。`.bin` に `.cmd` がない場合はLinux向け依存関係の可能性があるため、削除せずエラーにします。この判定では混在を完全には検出できません。
- pxt-jtbricktilesにはnpmの依存関係がないため、クローンだけを行います。
- s3hの依存関係は `--omit=optional` でインストールし、nobleのoptionalなHCI用依存関係を一切導入しません。npmは特定のoptional依存関係だけを除外できないため、s3hの他のoptional依存関係（Electronダウンロード時のプロキシ対応やSquirrel用の署名など）も導入されません。
- s3hのWindows npmインストール後にElectron実行ファイルがない場合は、Windows Node.jsでElectronのインストーラーを実行し、実行ファイルの生成を確認します。ダウンロードが必要になる場合があります。
- scratch-desktopのGUIが、Windows npmのグローバルリンクと同じローカルのGUIにリンクされている場合は、`npm install` の代わりに `npm link @scratch/scratch-gui --no-save` で依存関係をインストールし、リンクを保ちます。`npm install` ではリンクがレジストリ版のGUIに置き換わり、その依存関係を取得し直すためです。nvm-windowsのグローバルリンクはNode.jsのバージョンごとにあるため、Node.jsの更新後などリンクが一致しない場合は `npm install` を使い、次の `build desktop` でリンクし直します。
- `--no-clone` の場合も、システムパッケージやnvmなど、リポジトリがなくても準備できる環境はインストールします。既存リポジトリの依存関係も必要に応じて準備します。
- `scratch-editor/.nvmrc` がない場合など、必要なNode.jsバージョンを特定できない場合は、Node.jsをインストールしません。
- `--no-clone` でリポジトリが不足している場合や `.nvmrc` がない場合は、`jtBrickTiles install` を実行するようユーザーに案内します。既存の `repos` リンクがある場合はリンク先を指定したコマンドを示し、ない場合は引数なしのコマンドと別のクローン先を絶対パスで追加する方法を示します。両方に該当する場合も案内は1回だけにします。
- `--no-clone` でリポジトリやNode.jsバージョン情報が不足している場合は、準備可能な処理を終えた後に終了コード `10` を返し、他のインストールエラーと区別します。
- Windowsでは、Node.jsの準備とDesktopのビルドが完了したリポジトリの場所とバージョンを `logs/node-update.state` に記録します。記録がない場合や、今のバージョン・場所と違う場合だけ、
  インストールの最後にeditorとDesktopの `npm rebuild --foreground-scripts` と `build desktop --refresh` を実行し、記録し直します。比べる処理は `scripts/node-update-state.sh` にあります。
  - 途中で失敗した場合は記録せず、次のインストールでやり直します。リポジトリなどが不足している場合（終了コード `10`）は実行しません。
  - 作り直しが必要な場合は、最初にeditorとDesktopの操作のロックを取り、`build`・`start` の実行中なら何も変えずにエラーにします。ロックはビルドが終わるまで保ちます。
  - `build` は記録がないと止まるため、インストールから呼ぶときは `ETROBO_ADDON_JTBRICKTILES_PREPARING` を設定して例外にします。
  - `node_modules` は削除しませんが、内部の手動変更は上書きされる場合があります。フォーク元の取得・マージやjtS3Hのビルドは行いません。Node.jsの指定が変わらないソース更新を配布物へ反映する場合は `jtBrickTiles build dist` を実行します。
- 同時に2つのインストールは実行できません。`logs/node-update.lock` をファイル記述子5でロックします（6〜9は `scripts/operation-locks.sh` が使います）。
- インストール中に外部通信や管理者権限が必要な処理を行う場合は、その目的をユーザーに示します。失敗した場合は、原因と対処方法、または確認すべきログを案内します。

## Macでのインストール仕様

`ETROBO_OS=mac` では、クローン先を決めたあとの処理をすべて `scripts/install-mac.sh` が行います。上の仕様のうち、APT・Windows・Desktopの準備に関するものは当てはまりません。

- ツールはBeerHallのHomebrewで、Node.jsはBeerHallの中のnvmで入れます。Mac本体には入れません。BeerHallの外では、何も変えずにエラーにします。
- `flock`・`gh`・`shellcheck` のうち、ないものだけを入れます。ログは `logs/install_homebrew.log` です。
- 4つのリポジトリをクローンしますが、npmの依存関係を入れるのはscratch-editorだけです。jtS3HとDesktopはWindowsで動かすためです。
- クローン先の切り替えと `--force-clean` には対応していません。今のリンクを残してエラーにします。

## 環境有効化の仕様

- `scripts/activate` は主に `addonman open jtBrickTiles` から呼び出され、ビルドや実行に必要な環境を有効化します。行うのは、PATH・Node.jsの切り替え・別名の設定だけです。`install` と `build` は呼び出しません。
- 不足や失敗があっても、有効化済みの対話シェルを必ず開きます。`ETROBO_ADDON_JTBRICKTILES_ACTIVATION` は `activated` に設定します。有効化されていない場合は未設定にします。
- 不足や失敗は、シェルを開く前に1回だけ、理由と実行するコマンドを目立つ形で示します。

| 状況 | 案内 |
|---|---|
| リポジトリ、`.nvmrc`、nvm、Node.js（WSL・Windows）の不足 | `jtBrickTiles install` のあとに `jtBrickTiles activate` |
| Node.jsのバージョンかクローン先が `logs/node-update.state` の記録と違う（Windowsのみ） | 同上。Node.jsの切り替えまでは行う |
| Windows PowerShellを起動できない | 2秒おきに2回まで試し直し、だめなら時間をおいて `jtBrickTiles activate`。`install` は勧めない |
| Windowsのnvmの切り替えなどに失敗 | エラーを確かめて `jtBrickTiles activate` |

- 問題が重なった場合は、Windowsを起動できないことを先に案内します（Windowsが動かないと `install` も失敗するため）。その次に `install` を案内します。
- Windows側のNode.jsの切り替えには `scripts/setup-windows-node.ps1` を使います。終了コードは、未インストールが `10`、切り替えの失敗が `11`、スクリプトが動いたうえでのほかの失敗が `12` です。それ以外のコードは、PowerShellを起動できなかったとみなします。
- Node.jsのバージョンを特定できない場合は切り替えません。
- `addonman` が渡す `ETROBO_ADDON_ACTIVATION_SOURCE` は使いません。
- `jtBrickTiles activate deactivate` または `jtBrickTiles activate --deactivate` では、Linux側のNode.jsをnvmのデフォルトバージョンに戻します。Windows側のNode.jsバージョンは変更しなくても構いません。
- 有効化または無効化の最後に対話Bashを起動し、カレントディレクトリをアドオンディレクトリにします。
- Macでは、対話Bashが `scripts/activate-mac.bashrc` を読みます。etroboの端末と同じプロンプトにするため、ログインシェルの設定を読んだあと、有効化で用意したPATHに戻します。
