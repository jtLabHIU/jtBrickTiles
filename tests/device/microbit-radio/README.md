# 複数台のmicro:bitの無線の確認

複数の無線グループを同時に動かし、無線が届く割合を測ります。決めてある設定は [docs/design/microbit-radio.md](../../../docs/design/microbit-radio.md) にあります。

| プログラム | 使うとき |
|---|---|
| `check` | 届く割合を測る |
| `message` | 無線で受け取ったメッセージを、ブラウザ版のScratchで読めることを確かめる |

どちらも、V1・V2の全台に同じものを入れます。どちらの版にも書き込める1つのhexを、`logs/` に作ります。

## 書き込む

```sh
bash tests/device/microbit-radio/microbit-radio.sh build check   # または message
jtBrickTiles flash logs/microbit-radio-check.hex --repeat
```

`flash` を実行したら、1台ずつUSBでつなぎ替えて、全台に書き込みます。終わるときはCtrl+Cを押します。もとのプログラムは消えます。
先にMakeCodeのタブを閉じます。

## 割合を測る

1. 1台だけをUSBでPCにつなぎ、残りは電池で動かします。LEDは、役割が決まるまで「-」です。
2. 見つかる台数を確かめます。
   ```sh
   bash tests/device/microbit-radio/microbit-radio.sh find
   ```
3. 測ります。役割は自動で割り当て、LEDにグループ（A、B、…）と、送信の番号（1、2、…）か受信の「R」を交互に出します。測っている間は、中央の点だけです。
   ```sh
   bash tests/device/microbit-radio/microbit-radio.sh compare   # 1グループだけ、周波数帯を分ける、同じにする
   bash tests/device/microbit-radio/microbit-radio.sh spacing   # 周波数帯の間隔を変える
   bash tests/device/microbit-radio/microbit-radio.sh sweep     # 1グループで、周波数帯を端から端まで変える
   bash tests/device/microbit-radio/microbit-radio.sh team      # 子機・親機・中継機の組で測る（下の節）
   ```

- 既定では、V2が送信、V1が受信です。`--senders 1 --receivers 2` のように変えます。ほかの指定は `--help` で出ます。
- 送信が少ないグループの台は、その分だけ送る間隔を短くします（役割の表示の `x2` など）。1台の中では電波が衝突しないので、台数が揃っている場合と同じにはなりません。
- 結果の `worst` は、最も届かなかった送信の台の割合、`in a row` は、続けて届かなかった最大の数、最後は受信の強さの平均です。最後の1件より後に失われた分は、`in a row` に入りません。
- `--output <ファイル>` を付けると、測定ごとの結果をJSONで残します。micro:bitの番号や名前は入りません。
- MakeCodeやeditorがmicro:bitにつながっていると、始められません。

## 子機・親機・中継機の組で測る（`team`）

子機（V1、1〜3台）のメッセージを親機（V2）が受け取り、その番号を中継機（V2）に送ります。USBでは、V2の1台をつなぎます。その台が中継機になります。
LEDには、組（A、B、…）と、子機の番号（1〜3）、親機の「P」、中継機の「U」を交互に出します。役割が決まったら、組ごとに並べてから測り直します。

親機からの送り方は、受け取るたびに送る `each` と、100ms（`--together`）ごとに全部の子機の最新の番号を1つにして送る `together` です。1組だけのときと、全組同時のときを測ります。

- `child > parent` と `parent > relay` は、それぞれの区間で届いた割合です。
- `new values at the relay` は、子機が送った数のうち、中継機に新しい値として届いた割合です。`together` では、次を送るまでに新しい値で置き換わった分も減るので、失われた割合ではありません。
- `longest time without one` は、どれかの子機の新しい値が途切れた最長の時間です。
- 周波数帯は、既定では50から5おきです（6組で50〜75）。

## ブラウザ版で受け取る

全台に `message` を書き込み、1台をUSBでPCかChromebookにつなぎます。グループは1、周波数帯は7で固定です。

1. ブラウザ版で「micro:bit (jtUART)」を加え、USBでつなぎます。
2. 電池で動かしている台のボタンAを押すと、ハートを出して「名前 番号」を送り続けます。もう一度押すと止まります。
3. Scratchのメッセージのブロックで、番号が増えていくことを確かめます。
