# ロードマップ

いつかやりたいことと、全体の流れを、1ページで見渡せるように書きます。

- 1項目は1〜2行を目安にします。超えるほうがよいときは、ユーザーに確認します。詳しい検討は [design/](design/README.md)、作業を始めるならIssueに書きます。
- 作業を始めるときにIssueを立て、項目にIssueへのリンクを付けます。終わったら項目を消します。
- 3か月動かないIssueは閉じ、ここに戻します。

## 今のバージョン（バージョン3）

ヘルパー（jtS3H）を使わずに、ブラウザだけでmicro:bitを使えるようにします。MakeCodeの拡張機能、USB（Web Serial）とBluetooth（Web Bluetooth）での接続、GitHub Pagesでの公開は済んでいます。
残りは、次の順に進めます。

1. 30台（5台1組、6グループ）で、micro:bitの無線を確かめる（[#38](https://github.com/jtLabHIU/jtBrickTiles/issues/38)）
2. READMEと説明書を整える（[#19](https://github.com/jtLabHIU/jtBrickTiles/issues/19)）
3. jtLabの拡張機能のESLintの指摘を直す（[#23](https://github.com/jtLabHIU/jtBrickTiles/issues/23)）
4. Bashのスクリプトを `shellcheck` で調べ、警告を直す（[#27](https://github.com/jtLabHIU/jtBrickTiles/issues/27)）

## バージョン4

- **Chromebookからs3hを使う**：別のPCのs3hにつなぎ、ブラウザだけでは扱えないデバイスを使えるようにする。接続元の確認も要る（[検討の内容](design/chromebook-with-s3h.md)）
- **s3hで、USBでつないだmicro:bitを使う**：Desktop版でもUSB接続とメッセージを使えるようにする
- **s3hで、複数台のmicro:bitを同時に使う**
- **s3hのmicro:bitの処理を、Bluetoothの中継だけに減らす**：ブラウザ版と共通の部分をScratchの側にまとめられるかを検討する

## 時期を決めていないもの

### 環境・ビルド
- **etroboのルートのインストール手順に、開発用のツールを含める**：`gh`・`shellcheck` などを、アドオンの `install` からルートの手順に移す
- **`build microbit` を汎用にする**：MakeCodeの任意のプロジェクトのフォルダーを指定できるようにする
- **etrobo環境のない利用者が、micro:bitに書き込めるようにする**：ターミナルを使わずに、editorやjtS3Hから書き込む方法を検討する
- **Macでの回帰テスト**：ブラウザ版に関わるものを、Macでもテストできるようにする。jtS3Hに関わるものは、Macで通らなくてよい。
  今の失敗の主な原因は、Windows用の `start`・`install` のテストが `/proc` や `/etc/os-release` を使うことで、一時フォルダーのパスの違い（`/var` と `/private/var`）による失敗もある

### micro:bit
- **GATT版を、ビルドのオプションで加えられるようにする**：拡張機能の一覧と配布フォルダーに、開発者の学習用として入れる（[標準から外した理由](design/microbit-uart.md)）
- **GATT版にWeb Bluetoothの経路を加える**：UART版の `BluetoothPortal` に、GATT版のサービスと特性を加え、jtS3Hなしでつなぐ
- **GATT版とUART版の速さを比べる**

### Tello・ネットワーク
- **Tello SDK 3.0への対応**：RoboMaster TTで使える命令（`motoron`・`throwfly`・`reboot`、映像の設定、`EXT` など）、状態の `mpry`、`go`・`curve` の `m-1`・`m-2` を加える
- **s3hのログを保存して集める**（[検討の内容](design/s3h-logs.md)）

### 名前
- **ロゴとキャラクターを見直す**：本格的に公開・紹介する前に行う（[今の決定](design/naming.md)）
- **Desktop版に残る「Scratch」の名前とロゴの扱いを決める**：独立したものであることの注記の出し方も、あわせて決める（[関係する場所](design/naming.md)）
- **古い名前（jtScratch）への対応を外す**：すべてのPCとmicro:bitが新しい名前になったら、`jtScratch-uart` の受け付け、`scripts/rename-from-jtscratch.sh`、READMEの移行の節を消す
