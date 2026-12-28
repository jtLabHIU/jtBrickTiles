# Fail if an executable in the directory is running.
param([Parameter(Mandatory = $true)][string]$Directory)

$ErrorActionPreference = 'Stop'
$running = @()
foreach ($executable in Get-ChildItem -LiteralPath $Directory -Filter '*.exe' -File -Recurse) {
    # Windows denies write access to a running executable, even one started by another user.
    try {
        [IO.File]::Open($executable.FullName, 'Open', 'Write', 'ReadWrite, Delete').Dispose()
    }
    catch [UnauthorizedAccessException] {
        # A read-only file does not mean that it is running.
    }
    catch [IO.IOException] {
        $running += $executable.FullName
    }
}
if ($running.Count -gt 0) {
    [Console]::Error.WriteLine("Running or in use. Close it and try again: $($running -join ', ')")
    exit 1
}
