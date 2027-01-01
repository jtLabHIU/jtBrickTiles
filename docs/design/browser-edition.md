# ブラウザ版（ヘルパーなし）と公開ページ

jtS3Hを使わずに、ブラウザだけで動くeditorについて決めたことです。時期を書いていないものは、2026-12-24に決めました。
Web Bluetoothの経緯は [#17](https://github.com/jtLabHIU/jtBrickTiles/issues/17) と
[scratch-editorのPR #2](https://github.com/jtLabHIU/scratch-editor/pull/2) にあります。

## 位置づけ

| | s3hと協調して使う（[バージョン4](chromebook-with-s3h.md)） | ヘルパーなしで使う（ブラウザ版） |
|---|---|---|
| 対象 | Tello、PC間のMesh、Wi-Fiの切り替え | micro:bit（Web Bluetooth・Web Serial） |
| editorの配信元 | ホスト役のPC（httpなら簡単。Web Serialなどと同じページで使うならhttps・wssと証明書） | 公開のhttpsのサーバー（GitHub Pagesなど） |
| ホスト役のPC・ホットスポット | 必要 | 不要 |
| 接続元の確認 | 必要 | 不要（ブラウザと手元のデバイスだけ） |
| 主な制約条件 | 任意のSSIDへの接続、httpのページ、Local Network Access | Chrome、Web Bluetooth・Web Serialの許可、公開サーバーへのアクセス |

- micro:bitは、ヘルパーなしで動かします。UART版は、Web SerialとWeb Bluetoothのどちらでもつながります。
- Tello（UDP）、PC間のMesh、Wi-Fiの切り替えはブラウザだけではできないため、s3hが担います。

## 使うための条件

- ブラウザはChrome（ChromeOSを含む）を使います。Web SerialとWeb Bluetoothに対応するのは、ChromeとEdgeだけのためです。
- editorをhttpsの公開サーバーで配信し、各端末からそこにアクセスできること。Web BluetoothとWeb Serialは、安全なコンテキスト（httpsかlocalhost）でしか使えません。
  開発中の `jtBrickTiles start`（localhost）は、そのまま使えます。
- Web Bluetooth（`DefaultWebBluetoothGuardSetting`）、Web Serial（`DefaultSerialGuardSetting`）、Bluetooth自体が、端末のポリシーで禁止されていないこと。

## 拡張機能の作り

- ヘルパーなし用の拡張機能は分けず、今の拡張機能（`scratch3_jtv2microbit`・`scratch3_jtmicrobituart`）の中で、通信の経路（s3h経由、Web Bluetooth、Web Serial）を切り替えます。
  拡張機能のIDが変わらないので作品の互換が保て、ブロックと教材も1組で済みます。
- s3h経由の経路も残します。Scratch Desktop（Electron）でWeb Bluetoothを使うには、scratch-desktopの変更が要るためです。
- 共通の部分と、差し替えられる経路（`Portal`）に分けます。共通の部分は次を持ちます。
  - UARTの行の扱い（番号、返答との対応付け、分割、長さの上限、タイムアウト）
  - 1台に1本の順番待ちのキュー。命令の順番と、V1の命令の間隔（30ミリ秒）を、同じ仕組みで扱うため
- バージョン3では、s3hの今の要求をそのまま使い、s3hは変更しません。
- 共通の部分、Web Serial、Web BluetoothのUART版は済んでいます。GATT版の扱いは [#30](https://github.com/jtLabHIU/jtBrickTiles/issues/30) にあります。
- テストは `navigator.serial`・`navigator.bluetooth` の模擬を作ってVMのテストで行い、最後に実機で確かめます。
- ブラウザの選択画面でmicro:bitを選ぶ必要があることは受け入れます。Web Bluetoothでは、ページを開くたびに選びます。つなぎ方の詳細は
  [microbit-uart.md](microbit-uart.md) の「Bluetoothでの接続」と「USBでの接続」にあります。

## GitHub Pagesでの配信

2026-12-27に決め、2026-12-28に配信を始めました。

- ワークフロー（`.github/workflows/pages.yml`）はjtBrickTilesに置き、scratch-editorの `jtBrickTiles` ブランチを取り出してビルドします。手動の実行で配信します。
- micro:bitに書き込むUART版のhexも、配信のときに `pxt-jtbricktiles` の `main` から取り込み、最初のページから直接ダウンロードできるようにします（2027-01-01）。
  GitHubのフォルダーへのリンクは慣れない人に難しく、Releasesはhexを変えるたびに作る手間があるため、選びませんでした。ライセンスの文書も一緒に載せます。
- scratch-editorのActionsは有効にしません。有効にすると大元のワークフロー10個が対象になり、プッシュのたびにビルドや配信が動くためです。
  大元のワークフローのファイルも、更新を取り込むときの衝突を避けるために変えません。
- 公開ページのeditorは、s3hに自動で接続しません。s3hは公開ページからの接続を断るため、失敗を繰り返すだけになるからです。
- 容量は約77MBで、Pagesの上限（1GB）に収まります。見本のページとソースマップは除いています。
- `github.io` を開けないネットワークのために、独自ドメインから公開ページを中継しています。独立の注記とソースへのリンクが見えるよう、最初のページから中継します。

editorの画面の注記、名前、ロゴについて決めたことは、[naming.md](naming.md) にあります。

## まだ決めていないこと

- 実運用でどこから配信するか。GitHub Pagesは、オープンに公開するための配信元として決めたものです。
