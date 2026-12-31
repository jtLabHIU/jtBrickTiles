# 名前と商標

## 名前をjtBrickTilesにする

2026-12-27に決めました。`jtScratch` という名前を、リポジトリ名を含めてすべて `jtBrickTiles` に変えました。

- 理由：Scratchの[商標ガイドライン](https://mitscratch.freshdesk.com/en/support/solutions/articles/4000232107-scratch-trademark-guidelines)（2026-09-14更新）は、
  許可なく製品・アプリ・組織・ドメインなどの名前に `Scratch` を使うことを禁じているためです。
- 名前が長すぎて困る場合は、ユーザーに確認したうえで、略称 `jtBTs` を使えます。
- 古い名前のリポジトリを、GitHubに新しく作りません。作ると、古いURLからの転送が切れます。
- 過去の記録（`records/archive/`）は、当時の名前のまま残します。
- Desktop版のタイトルバーは「jtBrickTiles (based on Scratch 3.32.0)」の形にします（2026-12-28）。大元の版の番号が、jtBrickTilesの版に見えないようにするためです。
- `package.json` の `productName` は変えていません。設定の保存先（`AppData\Roaming\Scratch`）も決めているため、変えると今の設定が引き継がれません。

## ロゴとキャラクター

ガイドラインは、改変版のアイコンやブランドにロゴやネコを使うことも禁じています。

- 当面は差し替えません（2026-12-28、ユーザー。Stretch3の対応に倣う）。許可を得たわけではないので、本格的に公開・紹介する前に見直します。
- 対象は、左上のロゴ、タブのアイコン、最初のスプライト（ネコ）、スプライトの一覧のキャラクター（Cat・Gobo・Giga・Pico・Nano・Teraなど）です。

## 改変版の注記

- 改変版には、独立したものであることを示す短い注記を、見える位置に置きます。最初のページと、editorの画面にあります。
- 「オープンソースのScratchエディターを基にしている」という説明は、許可なく書けます。許可の問い合わせ先は trademarks@scratch.org です。

editorの画面の注記は、2026-12-30〜31に決めました（経緯は [#13](https://github.com/jtLabHIU/jtBrickTiles/issues/13) と
[scratch-editorのPR #1](https://github.com/jtLabHIU/scratch-editor/pull/1)）。

- 画面の下端に、高さ20pxの帯で出します。文面は最初のページと同じで、editorの言語によらず日本語です。
- 「わかりました」を押すと消えますが、押したことは記憶しません。開くたびに見せるためです。
- 最初のページから来たときは出しません。同じ注記を読んだ直後だからです。どこから来たか分からないときは出します。
- 最初のページのリンクに `?from=...` のような印を付ける方法は選びませんでした。そのURLがブックマークや共有に使われると、直接開いた人にも出なくなるためです。
- 大元の更新と衝突しにくいように、注記は独立したファイル（`packages/scratch-gui/src/playground/notice.js`）に置きます。
- Desktop版には出していません。残っている名前とロゴの扱いとあわせて決めます。

## 参考にした例

2026-12-27に調べました。TurboWarpとPenguinModは、`Scratch` を含まない名前を使い、editorのページに「Scratch・Scratchチーム・Scratch財団とは関係がない」という注記を置いています。
最初のスプライトも、独自の絵（だんご、ペンギン）に替えています。

## まだ決めていないこと

- Desktop版に残る `Scratch 3.exe`、アイコン、「About」などの見出しの扱いと、独立したものであることの注記の出し方。`Scratch 3.exe` を変える場合は、s3hの `src/startup.js`、jtBrickTilesの
  `scripts/assemble-dist.sh` とテストも合わせて直します。
