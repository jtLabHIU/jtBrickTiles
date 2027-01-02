# 実機で確かめるためのプロジェクト

jtS3Hを動かし、デバイスを使って手で確かめるためのScratchのプロジェクトと、スクリプトです。自動のテストでは使いません。

sb3は直接編集せず、同じフォルダーのスクリプトを直して作り直します。

| プロジェクト | 確かめるもの | 作り直すコマンド |
|---|---|---|
| `jtMesh-host-test.sb3`・`jtMesh-peer-test.sb3` | Mesh | `python3 -I tests/device/make_mesh_sb3.py tests/device` |
| `jtV2microbit-test.sb3` | micro:bit (GATT) のボタンとコンパス | `python3 -I tests/device/make_microbit_sb3.py tests/device` |
| `jtV2microbit-gatt-check.sb3` | micro:bit (GATT) のすべてのブロック | `python3 -I tests/device/make_microbit_gatt_sb3.py tests/device` |
| `jtmicrobit-check.sb3` | micro:bit (jtUART) のすべてのブロック | `python3 -I tests/device/make_microbit_uart_sb3.py tests/device` |

micro:bit (GATT) は、拡張機能の一覧にはありません。プロジェクトを開けば使えます。

## Mesh

2台のPCで、それぞれjtS3Hを動かし、1台で `jtMesh-host-test.sb3`、もう1台で `jtMesh-peer-test.sb3` を開きます。
Meshのサーバーはほかの参加者だけにメッセージを中継し、jtS3HのMeshの接続は1つだけなので、1台では両方を試せません。

- 緑の旗：ホストを始める。参加する側では、ホストのIPアドレスを聞いて参加する。
- スペースキー：プロジェクトの変数を変え、ブロードキャストを送る。相手には、届いたブロードキャストと、jtMeshのセンサーの値としての変数が出る。
- `h`（ホスト）・`j`（参加する側）：ホストや参加をやり直す。`s`：やめる。

## micro:bit (GATT) のボタンとコンパス

緑の旗でmicro:bitの5文字の名前を聞いて接続し、方角と最後の返答を表示します。`countA`・`countB` はボタンA・Bを押した回数です。

- `k`：コンパスが校正されているか。`c`：校正する。`r`：回数を0に戻す。`d`：接続を切る。

## micro:bit (GATT) のすべてのブロック

micro:bit V2に、`pxt-jtbricktiles` の [microbit/jtbricktiles-gatt-check](https://github.com/jtLabHIU/pxt-jtbricktiles/tree/main/microbit/jtbricktiles-gatt-check) のプログラムを書き込みます。
標準のBluetoothサービスをすべて開始し、micro:bit自身の読み取りをイベントで送るプログラムです。

- 緑の旗：名前を聞いて接続する。`m`：値の読み取りを始め、モニターに表示する。
- ほかのキー：それぞれのブロックを実行する（プロジェクトの中のコメントを参照）。
- リスト `記録`：ハット、イベント、押したキー、新しい返答が、起きた順に並ぶ。

## micro:bit (jtUART) のすべてのブロック

micro:bit V1またはV2に、`pxt-jtbricktiles` の [microbit/jtbricktiles-uart](https://github.com/jtLabHIU/pxt-jtbricktiles/tree/main/microbit/jtbricktiles-uart) の、版に合ったhexを書き込みます。

- 緑の旗：名前を聞いて接続する。`m`：値の読み取りを始める。`j`：端子の読み取りを始める（P0は出力、P1・P2は読み取り）。
- ほかのキー：それぞれのブロックを実行する（プロジェクトの中のコメントを参照）。リスト `記録` は、GATT版と同じ。
- V1では、V2だけの値は空のままで、そのキーを押すと「V2だけ」という返答が記録される。
- 端子のタッチを試す前に、端子の読み取りを止める。端子を読むと、タッチを調べる状態でなくなるため。

## スクリプトでの確認

jtS3Hを動かし、micro:bitに `jtBrickTiles flash` でプログラムを書き込んでから、WSLで実行します。Scratchは使いません。

```sh
bash tests/device/microbit-probe.sh uart <micro:bitの5文字の名前> [秒数]
bash tests/device/microbit-probe.sh gatt <micro:bitの5文字の名前> [秒数]
```

- `uart`：命令を一通り送ったあと、値を読み続け（既定60秒）、返答が止まった回数と失敗の数を出す。
- `gatt`：「Hi」とハートを表示し、ボタンAとBが押されるのを待つ（既定25秒）。V2では、加速度・方角・温度も読む。
- 期待どおりなら `PASSED`、そうでなければ `FAILED` を出す。端子とイベント、Scratchのブロックは、上のプロジェクトで確かめる。

## 複数台のmicro:bitの無線

無線が届く割合を測るプログラムとスクリプトは、[microbit-radio/](microbit-radio/README.md) にあります。jtS3Hは使いません。
