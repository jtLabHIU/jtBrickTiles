# buildとstartの検証記録

> [AGENTS.md](../../AGENTS.md) から移した過去の記録です。以後は更新しません。
> 今の仕様は [spec-build-start.md](../../docs/spec-build-start.md) を参照してください。

# 方針と検証状況

## editor
- 【解決済】GUIの事前ビルドなしでの開発サーバー起動について。
  - GUIの一時コピーから `dist/` と `build/` を除き、既存の依存関係と他workspaceの
    成果物を使ってWindowsの `npm start` を実行したところ、webpackが正常にコンパイルした。
    ブラウザではエディタ表示、タブ切替、移動ブロックによるスプライトの移動を確認した。
  - 元のGUIの `dist/` は残したままのため、共有依存関係を介した間接的な参照の有無までは
    確認していない。また、他workspaceの成果物が不足している場合は未検証。
    GUIの `prepare` で生成されたファイルは一時コピーに含めた。
- 【解決済】VM・関連workspaceの成果物が不足・古い場合は、その状態のまま使用する方針。
  - GUIのwebpack設定による依存解決では、VMとrenderは `src/index.js`、
    storageは `dist/web/scratch-storage.js` が選択された。
  - GUIのwebpack設定はVMの `dist/web/extension-worker.js` やstorageの
    `dist/web` 内のworkerもコピーする。不足・古い場合の各機能への影響は十分に検証していない。
  - GUIとVMの一時コピーからビルド成果物を除き、GUIからのVM参照を一時コピーに向けて
    Windows開発サーバーを起動した。webpackは正常にコンパイルし、VMのworkerへの要求は
    404だったが、ブラウザで移動ブロックの実行とjtMesh・jtTelloのブロック表示を確認した。
    他workspaceの成果物と共有依存関係は既存環境を使用したため、間接的な参照は未検証。
  - jtS3Hへの接続はできず、jtMeshの処理でエラーが発生した。jtS3Hとの連携や
    Tello実機の動作、外部拡張機能は確認していない。
- 【解決済】開発サーバー起動中にGUI・VMの実ファイルの変更が検出・反映されるか。
  - VMの組み込み拡張であるjtMesh・jtTelloはVMのソースから読み込まれる。
  - Windows上のGUI・VMの一時コピーで開発サーバーを起動し、起動中にGUIのソースを
    編集すると、再コンパイルされてブラウザのタイトル変更が自動的に反映された。
  - VMの移動ブロックの処理を一時的に変更すると、再コンパイルとブラウザの再読み込みが
    自動的に行われ、10歩のブロックの移動量が10から20になった。VMの事前ビルドは行っていない。
    元のリポジトリのファイルは変更しておらず、他の種類の変更は未検証。
  - 実際のリポジトリでは、GUIのwebpack設定が `resolve.symlinks: false` のため、VMは
    `node_modules/@scratch/scratch-vm/src/...` 経由で読み込まれる。webpack 5は `node_modules` を
    `snapshot.managedPaths` として扱って個々のファイルの変更を確認しないため、VMの変更は
    開発サーバーを起動し直すまで反映されなかった（一時コピーでの検証では `node_modules` を
    経由していなかったとみられる）。
  - GUIのwebpack設定（開発サーバー用）で `@scratch` のworkspaceを `managedPaths` から外し、
    Windowsの `start editor` 実行中にVMの拡張を編集すると、起動し直さずに配信される `gui.js` へ
    反映されることを確認した（2026-12-09）。WSL側からの置き換え型の書き込み（`sed -i`）でも反映された。
- 【解決済】通常の `build editor` と `start editor` ではVMの変更検出・ビルドを行わない方針。
  - 変更のないVMのWindows npmビルドは2回とも約22秒かかった。通常のビルドの実測であり、
    監視中の再ビルド時間ではない。
  - GitでVM内の追跡済み・非無視の未追跡592ファイルを列挙し、内容のハッシュを計算すると、
    2回とも約4.1秒かかった。依存関係・環境や成果物の検証時間は含まない。
    一時Gitリポジトリでは、時刻を戻した内容変更、未追跡ファイルの追加、削除を検出でき、
    コミットだけでは同じ内容のハッシュが変わらないことも確認した。
    この試行はビルド省略の実装ではない。
- 【解決済】`--refresh` でビルドする関連workspaceの範囲と順序。
  - storageはtask-herderに依存し、paint・render・VMはsvg-rendererに依存する。
    VMのビルド設定はstorage・render・svg-rendererの成果物をコピーする。
    この順序は現行の `build-editor.sh` と同じだが、新体系での実行は未検証。
  - `scratch-media-lib-scripts` は別のworkspaceだが、GUIの依存関係には含まれず、
    現行の `build-editor.sh` でもビルドしていないため、対象には含めない。
- 【解決済】自動再読み込み時のScratch上の未保存プロジェクトの保持は求めない。
  - 上記のVM変更ではホット更新できずブラウザが再読み込みされ、未保存のプロジェクト名と
    配置したブロックが初期状態に戻った。変更の種類による違いは未検証。
- 【方針変更】editor開発サーバー起動時のブラウザ自動表示は行わない。
  - editorの重複起動による操作ミスを避けるため、接続先URLの表示だけを行う。
    ブラウザでは手動で開き、既存のeditorタブを再利用する。

## s3h・Desktop
- 【解決済】s3hのソース変更時はs3hを自動再起動し、editorには干渉しない。
  - 現行のs3hはwebpackではなくElectronで直接動作するため、変更監視と再起動が必要。
    変更監視と再起動は模擬プロセスで検証し、Windowsの実環境でもソースの変更による
    自動再起動を確認した（2026-12-09）。
  - Ctrl+Cで監視用のPowerShellが先に終了するとElectronが残る問題があったため、
    Electronの起動引数にも起動ごとのトークンを付けて停止対象とした。
    Windowsで `start s3h` のCtrl+C後にs3hのプロセスが残らないことを確認した。
  - 停止処理は子プロセスから止めていたため、s3hの自動再起動時にElectronが子プロセスの
    異常終了としてERRORを出し、子プロセスを起こし直していた。親から止める順に変更し、
    Windowsで `start s3h` の自動再起動でERRORが出ないこと、`start s3h`・`start editor`・
    `start desktop` のCtrl+C後にプロセスが残らないことを確認した（2026-12-09）。
- 【解決済】Desktop起動時は毎回VM・GUIとDesktopをビルドする。
  起動後の変更の自動反映は求めず、再起動で反映する。
  - Windowsで `start desktop` のビルド・起動とCtrl+Cによる停止を確認した。
- 【方針決定】editorとs3hは起動・再起動の順序にかかわらず接続・再接続できるようにする。
  - VMの通信処理に再接続とMesh状態の破棄を実装し、模擬WebSocketで検証した。
  - Windowsでeditor起動中にs3hを停止・再起動し、WebSocketの再接続を確認した。
    Meshのホスト・参加操作や実機の動作は未検証。

## 共通
- 【方針決定】ビルド判定、失敗通知、Ctrl+Cで停止するプロセスの範囲は基本方針に従う。
  Windows側ではテスト用親子プロセスと、editor・s3h・Desktopの停止を確認した。
- Windowsで `build dist` と `build s3h` が成功し、s3h配布フォルダー内のDesktop実行ファイルと
  アセットのコピーを確認した。配布物の実行は未検証。
- 【方針決定】Node.js更新時の有効化処理では、配布ビルドの代わりに
  `jtBrickTiles build desktop --refresh` を実行する。
