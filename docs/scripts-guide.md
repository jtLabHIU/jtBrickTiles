# スクリプトを変えるときの決まり

> [AGENTS.md](../AGENTS.md) から分けた文書です。`scripts/`・`tests/` を変えるときと、サブコマンドや仕様を加えるときに読みます。

## シェルスクリプト規約

- Bashスクリプトは `#!/usr/bin/env bash` を使用します。
- `if` の条件式では角括弧を省略せず、比較演算子は統一して `[ "$a" == "$b" ]` の形式を使います。
- 変数は参照時に原則としてダブルクォートで囲み、パスはシェル展開前に検証します。
- 失敗時は標準エラーへ具体的な原因を出し、成功時と区別できるエラー文にします。
- コマンドの終了コードを確認し、失敗を黙って無視しません。
- 長くても人間が追いやすいコードを優先します。
- 処理のブロックごとに、その動作内容を表すコメントを平易な英語で書きます。
- `--help`/`usage` と `--version`/`version`/`ver` の動作を維持します。
- サブコマンド名とスクリプト名を一致させます。
- `jtbricktiles` は、有効化したシェルの中で `jtBrickTiles` のエイリアスとして動作させます。`scripts/activate` が関数として定義します。
- 大文字と小文字だけが違う名前のファイルを作りません。Macの標準のファイルシステムでは1つのファイルになり、片方の内容が失われます。
- フラグを用いた処理を行う場合、ある変数に0を代入してからif内で1にするのではなく、ある変数をunsetしてから変数の値を意味のある文字列にするようにし、フラグが立っているかどうかは、その変数に文字列が代入されているかどうかで判断してください。

## ビルドと検証

変更がスクリプトに影響する場合は、アドオンディレクトリで `scripts/` 配下のPowerShellスクリプト以外のファイルを `bash -n` で確認します。

```sh
unset failed
while IFS= read -r -d '' script; do
    bash -n "$script" || failed="failed"
done < <(find scripts -type f ! -name '*.ps1' -print0)
[ -z "$failed" ]
```

PowerShellスクリプトも、PowerShellでアドオンディレクトリから構文を確認します。スクリプト自体は実行しません。

```powershell
$failed = $false
Get-ChildItem -Path scripts -Filter '*.ps1' -File -Recurse | ForEach-Object {
    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors) {
        $parseErrors | ForEach-Object { Write-Error $_ }
        $failed = $true
    }
}
if ($failed) { throw 'PowerShell syntax check failed.' }
```

アドオンディレクトリで回帰テストを実行します。テストは一時ディレクトリと模擬コマンドを使用します。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

回帰テストには時間に左右されるものがあり、メモリの逼迫などでマシンが重いと、変更と関係なく失敗する場合があります
（2026-12-09に1件発生し、再実行では通りました）。失敗した場合は、再実行する前に失敗したテスト名と出力を残します。
再実行で通った場合も、黙って済ませずにユーザーへ報告し、`records/worklog.md` に記録します。

あわせて、アドオンディレクトリで変更内容を確認します。

```sh
git --no-pager diff --check
git --no-pager diff
```

## サブコマンドや仕様を追加するとき

新しいサブコマンドや仕様を追加する場合は、次を合わせて更新してください。

- 対応する `scripts/<subcommand>` を追加する。
- `README.md` に利用方法と副作用を記載する。
- `jtBrickTiles.code-workspace` がタスク変更に影響するか確認する。
- ヘルプ、バージョン表示、エラー処理、ログ出力の規約に従う。
- AGENTS.md群のうち、`AGENTS.md` のコマンド一覧は必ず更新し、ほかの記載も必要に応じて更新する。
