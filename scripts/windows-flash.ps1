# Copy a hex to the only micro:bit connected by USB, chosen by its version, and check the result.
param(
    [Parameter(Mandatory = $true)][string]$V1Hex,
    [Parameter(Mandatory = $true)][string]$V2Hex,
    [int]$TimeoutSeconds = 90
)

$ErrorActionPreference = 'Stop'

function Stop-WithError([string]$Message) {
    [Console]::Error.WriteLine("Error: $Message")
    exit 1
}

# Return the drives of the micro:bits with the contents of their DETAILS.TXT.
function Get-Microbits {
    foreach ($volume in Get-Volume | Where-Object { $_.DriveLetter -and $_.FileSystemLabel -match '^(MICROBIT|MAINTENANCE)' }) {
        $root = "$($volume.DriveLetter):\"
        try { $details = (Get-Content -LiteralPath "${root}DETAILS.TXT" -ErrorAction Stop) -join "`n" }
        catch { continue }
        if ($details -notmatch '(?m)^Unique ID:\s*(\w+)') { continue }
        $id = $Matches[1]
        $remounts = $null
        if ($details -match '(?m)^Remount count:\s*(\d+)') { $remounts = [int]$Matches[1] }
        [pscustomobject]@{
            Root = $root; Label = $volume.FileSystemLabel; Id = $id; Remounts = $remounts
        }
    }
}

$microbits = @(Get-Microbits)
if ($microbits.Count -eq 0) {
    Stop-WithError 'No micro:bit was found. Connect one by USB and wait for its MICROBIT drive.'
}
if ($microbits.Count -gt 1) {
    Stop-WithError "$($microbits.Count) micro:bits are connected. Leave only the one to write to."
}
$microbit = $microbits[0]
if ($microbit.Label -like 'MAINTENANCE*') {
    Stop-WithError 'The micro:bit is in maintenance mode. Reconnect it without pressing the reset button.'
}

# The first four digits of the ID are the version of the board.
switch -Regex ($microbit.Id) {
    '^990[01]' { $version = 'V1'; $hex = $V1Hex; break }
    '^990[3-6]' { $version = 'V2'; $hex = $V2Hex; break }
    default { Stop-WithError "Unknown micro:bit version: $($microbit.Id.Substring(0, [Math]::Min(4, $microbit.Id.Length)))" }
}
if (-not (Test-Path -LiteralPath $hex -PathType Leaf)) { Stop-WithError "Hex file not found: $hex" }

Write-Output "Writing $(Split-Path -Leaf $hex) to the micro:bit $version on $($microbit.Root)"
# The drive disappears when the micro:bit has taken the hex, which may end the copy with an error.
$copyError = $null
try { Copy-Item -LiteralPath $hex -Destination $microbit.Root -Force }
catch { $copyError = $_.Exception.Message }

# Wait until the drive has been mounted again, and look for the error that the micro:bit leaves on it.
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
if ($null -eq $microbit.Remounts) { Start-Sleep -Seconds 10 }
do {
    $now = @(Get-Microbits | Where-Object { $_.Id -eq $microbit.Id })
    if ($now.Count -eq 1 -and ($null -eq $microbit.Remounts -or $now[0].Remounts -ne $microbit.Remounts)) {
        $failure = "$($now[0].Root)FAIL.TXT"
        if (Test-Path -LiteralPath $failure) {
            $reason = (Get-Content -LiteralPath $failure) -join ' '
            Stop-WithError "The micro:bit refused the hex: $reason Connect it directly, not through a USB hub, and try again."
        }
        if ($null -eq $microbit.Remounts -and $copyError) { break }
        Write-Output "The program was written to the micro:bit $version."
        exit 0
    }
    Start-Sleep -Milliseconds 500
} while ((Get-Date) -lt $deadline)
if ($copyError) { Stop-WithError "Could not copy the hex: $copyError" }
Stop-WithError 'The micro:bit did not finish. Connect it directly, not through a USB hub, and try again.'
