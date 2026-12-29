# jtBrickTiles Development Guide

> Copyright (c) 2026 jtLab, Hokkaido Information University  
> Contextualized by TANAHASHI, Jiro(aka jtFuruhata) <jt@do-johodai.ac.jp>  
> See LICENSE

このファイルは、`addon/jtBrickTiles` を対象とするAIエージェントおよび開発者向けの作業指針です。
`addon/jtBrickTiles` 自体が独立したGitリポジトリです。作業対象を変更する場合は、
リポジトリの境界を確認し、外側のetroboリポジトリと混同しないでください。

## 概要

`jtBrickTiles` は、etrobo環境に棚橋研究室版Scratch3関連のリポジトリとビルド環境を追加するアドオンです。

- `scripts/jtBrickTiles` はサブコマンドのディスパッチャーです。
- `scripts/jtbricktiles` は `jtBrickTiles` の小文字エイリアスです。
- `scripts/install` はリポジトリ、Node.js/nvm、OS依存パッケージを準備します。
- `scripts/activate` は `.nvmrc` に指定されたNode.jsを有効化し、対話シェルを起動します。
- `scripts/build` はeditor、s3h、Desktop、配布物、micro:bitのプログラムのhexを対象にビルドします。
- `scripts/build-editor.sh` はGUIと指定された関連workspaceをビルドし、必要に応じてDesktopにリンクします。
- `scripts/assemble-dist.sh` は、s3hが作ったjtS3Hのパッケージに、Desktopとmicro:bitのプログラムを加えて、配布フォルダー `repos/jtBrickTiles-win32-x64` を作ります。
- `scripts/flash` は、USBでつないだmicro:bitに、micro:bitのプログラムのhexを書き込みます。
- `scripts/start` はeditor、s3h、Desktopを対象に開発用の実行を開始します。
- `scripts/repos` はscratch-editor、scratch-desktop、s3h、pxt-jtbricktilesとjtBrickTiles自体を、それぞれの追跡先とfast-forwardだけでpull・pushします。クローン先の切り替え（`switch`）と、使っていないクローン先の削除（`delete`）も行います。
- `scripts/operation-locks.sh` は対象ごとの同時実行を制限します。
- `scripts/repository-checks.sh` は、クローン先の切り替えと削除の前に、未コミットの変更などを調べます。
- `scripts/rename-from-jtscratch.sh` は、jtScratchの環境をjtBrickTilesに移します。
- Windows側の起動、変更監視、プロセス停止には `scripts/` 内のPowerShellを使用します。
- `repos/` は、クローン先の場所にかかわらず内部スクリプトが同じパスで外部リポジトリを参照できるようにするシンボリックリンクです。リポジトリ本体はこのディレクトリにコミットしません。
- `logs/` はインストールおよびビルドのログ配置先です。
- `docs/` は、作業に応じて読む仕様と注意の配置先です（「作業に応じて読む文書」）。
- `tests/` は回帰テストの配置先です。`tests/device/` は、実機で確かめるためのsb3と、それを作るスクリプトの配置先です。
- `pages/` は、GitHub Pagesで公開する最初のページです。
- `.github/workflows/pages.yml` は、GitHub Pagesに配信するワークフローです。「Actions」の画面から手動で実行します。
- `records/` は開発記録の配置先です。`records/backlog.md` はこれから実施する事項、`records/worklog.md` は対応した事項の記録です。`records/handoff.md` は次のセッションへの引き継ぎで、ある場合だけ置かれます（「セッションの引き継ぎ」）。`records/archive/` は、以後は更新しない過去の記録の配置先です。`records/migration/` は旧版から現行版への移行段階の記録（アーカイブ）と移行用の素材で、以後は更新しません。

内部スクリプトは、外部リポジトリを次の固定パスから参照します。実際のクローン先は `repos/` のリンク先です。

- `repos/scratch-editor`: https://github.com/jtLabHIU/scratch-editor.git
- `repos/scratch-desktop`: https://github.com/jtLabHIU/scratch-desktop.git
- `repos/s3h`: https://github.com/jtLabHIU/s3h.git
- `repos/pxt-jtbricktiles`: https://github.com/jtLabHIU/pxt-jtbricktiles.git

実際のクローン先は `jtBrickTiles install` の引数、または既定の `$ETROBO_USERPROFILE/jtBrickTilesRepos` で決まり、`jtBrickTiles repos switch` で切り替えられます。Windows側からもリポジトリを使う処理があるため、Windows環境ではクローン先をWindowsファイルシステムからアクセスできる場所にします。

## 今後の開発方針

Windows側での実行を優先し、Ubuntu側での実行方法や依存関係の扱いは後で検討します。

- Windows側のNode.jsでの動作を基本とし、Ubuntu側での動作も将来的に可能にします。
- Scratch Desktopとs3hは、同じバージョンのElectronとelectron-builderを使用します。バージョンは大元のScratch（scratchfoundation/scratch-desktop）に合わせ、独自には更新しません。依存関係の更新時には両方の指定と動作を確認します。
- Telloの実機の確認は、Tello（無印、SDK 1.3）とRoboMaster TT（SDK 3.0）で行います。Tello EDU（SDK 2.0）は手元にないため試験せず、
  未確認の事項として `records/backlog.md` にも残しません。
- scratch-editorとscratch-desktopにもともと存在する不具合は修正せず、大元（scratchfoundationの各リポジトリ）の更新を待ちます。
- Node.js（npm）の更新時には、インストールのログで `allowScripts` の警告を確認します。npm 11.21.3では未承認のインストールスクリプトは警告を出して実行されますが、既定が厳格（エラーやスキップ）に変わった場合は、各リポジトリの `package.json` への `allowScripts` の設定やインストール手順を見直します。
- 基本的な処理は極力Bashで行い、Windows PowerShellは必要な場合に限って使用します。

## 作業前の確認

1. 変更対象がアドオン本体か、`repos/` のリンク先のリポジトリ（scratch-editor、scratch-desktop、s3h、pxt-jtbricktiles）かを確認する。リンク先のリポジトリも作業対象として変更してよいが、各リポジトリの責務を踏まえて変更を置くリポジトリを判断し、分担が不明な場合は変更前にユーザーに確認する。それ以外の、これらのリポジトリが管理する範囲外のファイルを変更する場合は、変更前に都度ユーザーに確認する。
2. `README.md`、対象スクリプト、および `jtBrickTiles.code-workspace` の動作を確認する。
3. 不要な変更、生成物、各リポジトリの既存の未コミットの変更を上書きしない。
4. 作業前後で `git status --short` を確認する。
5. `records/handoff.md` があれば、最初に「セッションの引き継ぎ」の手順で引き継ぐ。
6. 作業前に `records/backlog.md` と `records/worklog.md` を読み、これから実施する事項と最近の対処を把握する。作業後は、対応した事項をworklog.mdに記録してbacklog.mdから外し、新たに見つかった未検証・未実装の事項をbacklog.mdに加える。

各リポジトリの責務は次のとおりです。

- jtBrickTiles: 環境の準備・有効化、build・startの制御、配布フォルダーの組み立て、公開ページ、実機で確かめるためのプロジェクト。
- scratch-editor: GUI・VMと、拡張機能（jtMesh、jtTello、jtHTTP、micro:bit (GATT)、micro:bit (UART)）。デバイスから受け取った値の意味の解釈も、拡張機能で行います。
  s3hを使わずにブラウザからデバイスへ直接つなぐ場合（Web Serialなど）は、行の区切りや命令と返答の対応付け、送り直しなど、通信の都合による処理も行います。
- scratch-desktop: Desktopアプリ。よほどのことがない限り変更せず、変更が必要と考える場合はまずユーザーに提案する。
- s3h: jtS3H本体（micro:bitのBluetooth、Tello、Mesh、Wi-Fiなどの通信）と外部アプリの、準備とパッケージ作り。
  拡張機能との分担の詳細は、s3hの `AGENTS.md` にあります。
- pxt-jtbricktiles: micro:bitの中で動くもの。使う人のプログラムに取り込むMakeCodeの拡張機能（命令の実行と、Scratchとのメッセージのやりとり）と、
  Bluetoothで使うmicro:bitのプログラムとhex（`microbit/`）です。
  拡張機能はMakeCodeがGitHubから直接取り込むため、jtBrickTilesの `build`・`start` の対象にはしません。hexは `build microbit` で作り、`flash` で書き込みます。

`AGENTS.md` と `docs/` の文書を、あわせて「AGENTS.md群」と呼びます。s3hとpxt-jtbricktilesの `AGENTS.md` も含みます。AGENTS.md群は必要に応じて更新してよいが、更新する前に方針をユーザーに確認する。

## 作業に応じて読む文書

次の作業では、変更を始める前に対応する文書の全文を読み、その内容に従います。このファイルと同じ効力を持ちます。
分割の効果がなくなるため、`CLAUDE.md` などから `@` で取り込みません。

| 作業 | 読む文書 |
|---|---|
| `scripts/install`・`scripts/activate`、Node.jsや依存関係の準備、パスと環境変数 | [docs/spec-install.md](docs/spec-install.md) |
| `scripts/repos`・`scripts/repository-checks.sh`、クローン先の切り替え・削除 | [docs/spec-repos.md](docs/spec-repos.md) |
| `scripts/build`・`scripts/build-editor.sh`・`scripts/flash`・`scripts/start`・`scripts/operation-locks.sh`、変更の監視、プロセスの停止 | [docs/spec-build-start.md](docs/spec-build-start.md) |
| `scripts/`・`tests/` のすべての変更（上の文書とあわせて読む）、サブコマンドや仕様の追加 | [docs/scripts-guide.md](docs/scripts-guide.md) |
| scratch-editorの変更・テスト・コミット | [docs/scratch-editor.md](docs/scratch-editor.md) |
| s3hの変更・テスト・コミット | [repos/s3h/AGENTS.md](repos/s3h/AGENTS.md) |
| pxt-jtbricktilesの変更・テスト・コミット | [repos/pxt-jtbricktiles/AGENTS.md](repos/pxt-jtbricktiles/AGENTS.md) |

`build`・`start` の過去の検証の経緯は [records/archive/build-start-verification.md](records/archive/build-start-verification.md) にあります。

## セッションの引き継ぎ

次のセッションへの引き継ぎは `records/handoff.md` に書きます。次のセッションは、別のマシンで始まる場合があります。

引き継ぎを残すとき（ユーザーがセッションを切り替えるとき）：

1. `records/handoff.md` に、日付、次に行うこと、未完了の作業と未コミット・未pushの変更、機材や環境の状態を書く。
   `records/backlog.md`・`records/worklog.md`・READMEに書くべきことは先にそちらへ書き、ここには重ねて書かない。
2. 続けて守る約束や注意は、`records/handoff.md` ではなくAGENTS.md群に書く（ユーザーに確認してから）。
3. 前の引き継ぎで受け取った機材や環境の状態は、今も当てはまるものを今の状態に直して書く。
4. そのマシンにしかないもの（一時フォルダーのスクリプトなど）は、そのことが分かるように書く。
   ユーザー名やPC名などの個人情報は書かない。
5. 別のマシンでも読めるように、ユーザーに確認してからコミットし、pushする。文書だけの変更でも、引き継ぎはコミットする。

引き継ぎを受けるとき（セッションの開始時に `records/handoff.md` がある場合）：

1. ユーザーの最初の依頼に取りかかる前に全文を読み、引き継いだ内容と次に行うことをユーザーに短く伝える。
   ユーザーの依頼が引き継ぎと異なる場合は、依頼を優先する。
2. 日付と `git log` を見比べ、すでに済んだ内容でないかを確かめる。
3. 内容を次のように振り分け、振り分けた結果と、どこにも移さない項目をユーザーに伝える。
   - これから実施する事項：`records/backlog.md`
   - 続けて守る約束や注意：AGENTS.md群（ユーザーに確認してから）
   - 機材や環境の状態：どこにも移さない。セッションの間は会話の中で把握し、次の引き継ぎに今の状態を書く
4. `records/handoff.md` を削除する（空のファイルとしては残さない。ファイルがあることが、引き継ぎがある印になる）。削除は次のコミットに含め、それまでに別のマシンへ移る場合はコミットとpushを確認する。削除した引き継ぎは、Gitの履歴で確かめられる。

別のマシンで始めるときは、ユーザーが先に `jtBrickTiles repos pull` を実行します。

## エージェントが作業するときの注意

作業の中で新しい注意点が分かった場合は、エージェントが次のように振り分けます。
AGENTS.md群へ追記する場合は、`records/backlog.md` を経由せず、チャットでユーザーに確認してから記載します。

- 主にユーザーの操作に関わるもの: `README.md`
- 主にエージェントの操作に関わるもの: この節。特定の作業だけに関わるものは、「作業に応じて読む文書」の対応する文書

現在の注意は次のとおりです。

- コミットは変更ごとに分け、コードの変更はコミットのたびにユーザーに確認します。文書だけの変更では、コミットも確認もせず次へ進み、
  次のコードの変更のコミットに含めます（引き継ぎの `records/handoff.md` は例外）。pushは、ユーザーに頼まれたときだけ行います。
  テストが通ったらコミットする、のような予定を述べていても承認とはせず、条件が満たされたら結果を示して改めて確認します。
- 確認して問題がなかった項目は `records/backlog.md` から外します。「問題が報告されたら見直す」のような項目は残しません。
- `records/backlog.md` と `records/worklog.md` には、`build dist` などでのビルドし直しを促す項目を書きません。
- 開発環境の準備は `jtBrickTiles install` に一本化しています。
- 依存関係はWindowsのnpmで導入されているため、VM・s3hのテストとESLintはWindows側のNode.jsで実行します。
- VMの統合テストのように、ユーザーのターミナルで起動中のs3hやeditorを止める必要がある作業は、
  エージェントが自分で止めたり止めずに実行したりせず、Ctrl+Cで止めるようユーザーに頼み、止まったと聞いてから実行します。
- 実機などでの確認をユーザーに頼むときは、以前に示した手順を参照させず、準備から期待する結果までの手順を毎回すべて示します。
  確認の途中で修正などをはさんで続ける場合も、「前の手順の○から」とはせず、残りの項目をすべて書き直して示します。
  手順が多い場合は、全体の流れを先に短く示し、操作は1つか2つずつ頼みます。
- ユーザーへの操作のお願いは、一度に1つか2つにします。コミットやpushの確認と同じメッセージには入れません。
- `jtBrickTiles start` をバックグラウンドで起動して止めると、Ctrl+Cの処理が走らずWindows側のプロセスが残ります。
  editorとs3hは、ユーザーのターミナルで起動してもらうのが確実です。残った場合は、コマンドラインの
  `jtBrickTiles-start-…` のトークンを指定して `scripts/windows-stop.ps1` で止めます。
- `records/backlog.md` から項目を外して見出しの下が空になっても、見出しは消さずに残します。
  新しい見出しが必要な場合は、ユーザーに確認してから追加します。
- 環境準備や実ビルドは副作用が大きいため、リポジトリ取得、sudoによるAPT、nvm、npmを自動実行しません。
  動作確認が必要な場合は、既に準備済みのシェルとリポジトリを使用し、実行内容と副作用を事前に説明します。
  実行した場合も、外部リポジトリのソースや依存関係をこのアドオンの作業ディレクトリへ無断で変更しません。

## コマンド

コマンドは通常、etrobo環境で初期化されたシェルから実行します。

```sh
# リポジトリとNode.js環境をインストール
jtBrickTiles install [--no-clone|--force-clean] [<absolute-path-to-jtBrickTilesRepos>]

# 環境を有効化し、アドオンディレクトリで対話シェルを開く
jtBrickTiles activate

# editor、Desktop、s3hと配布物のビルド
jtBrickTiles build [editor] [--rebuild|--refresh]
jtBrickTiles build desktop [--refresh]
jtBrickTiles build s3h
jtBrickTiles build dist

# micro:bitのプログラムのhexを作る・USBでつないだmicro:bitに書き込む
jtBrickTiles build microbit [uart|gatt]
jtBrickTiles flash [uart|gatt]

# editor、s3h、Desktopの起動
jtBrickTiles start [editor] [--rebuild|--refresh]
jtBrickTiles start s3h
jtBrickTiles start desktop

# リポジトリをfast-forwardだけで更新・送信
jtBrickTiles repos pull [editor|desktop|s3h|pxt|jtBrickTiles ...]
jtBrickTiles repos push [editor|desktop|s3h|pxt|jtBrickTiles ...]

# クローン先を切り替え（なければ用意する）
jtBrickTiles repos switch [--force-clean] <absolute-path-to-jtBrickTilesRepos>

# 使っていないクローン先を削除
jtBrickTiles repos delete <absolute-path-to-jtBrickTilesRepos>

# 環境の無効化
jtBrickTiles activate deactivate
```

VS Codeでは、`jtBrickTiles.code-workspace` を開くと自動タスクによって環境が有効化されます。
この自動タスクによる有効化では、`addonman` を経由せずにワークスペースを開いた場合もクローンを行いません。
