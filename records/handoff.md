# 次のセッションへの引き継ぎ（2026-12-29）

## 次に行うこと

1. `records/backlog.md` の「実現に向けた進め方」の手順4（複数台の無線の実機確認）を勧めています。ユーザーの返事はまだです。
   始める場合は、先に技術的要素4を読み、調査と案の作成から進めます（この段階では機材は要りません）。
2. ほかの候補：手順6（Web Bluetooth）、手順7（READMEの整理）、手順8（ESLintの是正）、`build microbit`・`flash` の汎用化。

手順1〜3と5は済んでいます。

## 未完了の作業と未コミットの変更

- ありません。5つのリポジトリはすべてpush済みです（この引き継ぎのコミットを除く）。
- pxt-jtbricktilesの自動チェックは、最新の `2815389` まで成功しています。

## 前のセッションから変わったこと

- 実機確認と引き継ぎの手順はスキルになりました（`.claude/skills/`）。実機確認には `jtBrickTiles flash` と `tests/device/microbit-probe.sh` を使います。
- `worklog.md` は直近の約3日分だけです。それより前は `records/archive/` を検索します。
- GitHub Actionsの作業を「ユーザーが行い、エージェントが説明する」という約束は終わりました（学習のためのもの）。エージェントがワークフローを直してかまいません。
  実行や設定の変更は、これまでどおりそのつどユーザーに確認します。

## 機材や環境の状態

- V1（gepit）：`jtbricktiles-uart-v1.hex`（UART版）。最後の確認のとき、USBでPCにつないでいました。
- V2（zozug）：`jtbricktiles-uart-v2.hex`（UART版。送り出しが止まる問題を直したもの）。コンパスは未校正で、方角は0になります。電池は2026-12-29に交換しました。
- GATT版に替えるときは `jtBrickTiles flash gatt`、USBで直接使うときはMakeCodeで作ったプログラムを書き込みます。
- jtS3Hは止まっています。
- 配布フォルダー（`repos/jtBrickTiles-win32-x64`）の中のhexは、UART版のV2用もGATT版も、作り直す前のものです。
- **ほかのPCでは、続きを始める前に移行が要ります**（READMEの「Move from jtScratch」）。

## このマシンにしかないもの

- 古い名前のフォルダーで使っていたClaude Codeの会話とメモ（`~/.claude/projects/` の `…-jtScratch`）。新しい名前のほうへコピー済みです。
- 一時フォルダーにある、C++の拡張機能の試作と測定の記録。結果はworklogに書いてあり、なくなっても困りません。
