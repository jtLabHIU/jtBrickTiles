# Copy a hex to the only micro:bit connected by USB, chosen by its version, and check the result.
# With -Repeat, go on with the next micro:bit each time one is replaced, until the process is ended.
# scripts/flash reads the lines beginning with "#" then, to tell the numbers after Ctrl+C.
param(
    [Parameter(Mandatory = $true)][string]$V1Hex,
    [Parameter(Mandatory = $true)][string]$V2Hex,
    [switch]$Repeat,
    [int]$ReadySeconds = 5,
    [int]$SettleSeconds = 3,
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

# Return the versions that a hex runs on: V1, V2, or both.
function Get-HexVersions([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Hex file not found: $Path" }
    $text = [IO.File]::ReadAllText($Path)
    if ($text -notmatch '(?m)^:00000001FF\s*\z') { throw "This is not a complete hex file: $Path" }
    # A hex for both has records of the type 0A, which begin the part for each version.
    if ($text -match '(?m)^:[0-9A-F]{6}0A') { return 'V1', 'V2' }
    # The flash memory of the V1 ends at 0x40000. The addresses from 0x10000000 are settings of the chip.
    foreach ($record in [regex]::Matches($text, '(?m)^:02000004([0-9A-F]{4})')) {
        $upper = [Convert]::ToInt32($record.Groups[1].Value, 16)
        if ($upper -ge 4 -and $upper -lt 0x1000) { return 'V2' }
    }
    return 'V1'
}

# Write to a micro:bit and return its version. A failure is thrown; $refusal is the reason that the micro:bit gave.
function Write-Microbit($Microbit) {
    $script:refusal = $null
    if ($Microbit.Label -like 'MAINTENANCE*') {
        throw 'The micro:bit is in maintenance mode. Reconnect it without pressing the reset button.'
    }
    # The first four digits of the ID are the version of the board.
    switch -Regex ($Microbit.Id) {
        '^990[01]' { $version = 'V1'; $hex = $V1Hex; break }
        '^990[3-6]' { $version = 'V2'; $hex = $V2Hex; break }
        default { throw "Unknown micro:bit version: $($Microbit.Id.Substring(0, [Math]::Min(4, $Microbit.Id.Length)))" }
    }
    if ($hexVersions[$hex] -notcontains $version) {
        throw "The hex is only for the micro:bit $($hexVersions[$hex]), but a $version is connected. Nothing was written."
    }

    if ($Repeat) { [Console]::WriteLine("#writing $version") }
    [Console]::WriteLine("Writing to the micro:bit $version on $($Microbit.Root)")
    # The drive disappears when the micro:bit has taken the hex, which may end the copy with an error.
    $copyError = $null
    try { Copy-Item -LiteralPath $hex -Destination $Microbit.Root -Force }
    catch { $copyError = $_.Exception.Message }

    # Wait until the drive has been mounted again, and look for the error that the micro:bit leaves on it.
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    if ($null -eq $Microbit.Remounts) { Start-Sleep -Seconds 10 }
    do {
        $now = @(Get-Microbits | Where-Object { $_.Id -eq $Microbit.Id })
        if ($now.Count -eq 1 -and ($null -eq $Microbit.Remounts -or $now[0].Remounts -ne $Microbit.Remounts)) {
            $failure = "$($now[0].Root)FAIL.TXT"
            if (Test-Path -LiteralPath $failure) {
                $script:refusal = (Get-Content -LiteralPath $failure) -join ' '
                throw "The micro:bit refused the hex: $refusal Close the tabs of MakeCode, connect it directly, not through a USB hub, and try again."
            }
            if ($null -eq $Microbit.Remounts -and $copyError) { break }
            return $version
        }
        # Do not wait for a micro:bit that was pulled out.
        if ($Repeat -and -not (Test-Connected $Microbit.Id)) { throw 'The micro:bit was disconnected while it was written.' }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    if ($copyError) { throw "Could not copy the hex: $copyError" }
    throw 'The micro:bit did not finish. Connect it directly, not through a USB hub, and try again.'
}

# Tell whether a micro:bit is still connected. Its drive is away for a while after the writing, but not its USB device.
function Test-Connected([string]$Id) {
    if (@(Get-Microbits | Where-Object { $_.Id -eq $Id }).Count -gt 0) { return $true }
    $device = Get-PnpDevice -InstanceId "USB\VID_0D28&PID_0204\$Id" -ErrorAction SilentlyContinue
    return [bool]($device | Where-Object { $_.Status -eq 'OK' })
}

# Wait a little and return the micro:bit if it is still the only one.
function Get-SettledMicrobit([string]$Id) {
    Start-Sleep -Seconds $SettleSeconds
    $now = @(Get-Microbits)
    if ($now.Count -eq 1 -and $now[0].Id -eq $Id) { return $now[0] }
}

# Check the files before asking for a micro:bit.
$hexVersions = @{}
try { foreach ($path in $V1Hex, $V2Hex) { $hexVersions[$path] = @(Get-HexVersions $path) } }
catch { Stop-WithError $_.Exception.Message }
# Of two files, the one given for the V2 is trusted: a small program of another tool may look like one for the V1.
if ($V1Hex -ne $V2Hex) { $hexVersions[$V2Hex] = @('V2') }

if (-not $Repeat) {
    # The drive of a micro:bit that has just been connected takes a moment.
    $deadline = (Get-Date).AddSeconds($ReadySeconds)
    while ($true) {
        $microbits = @(Get-Microbits)
        if ($microbits.Count -gt 0 -or (Get-Date) -ge $deadline) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($microbits.Count -eq 0) {
        Stop-WithError 'No micro:bit was found. Connect one by USB and wait for its MICROBIT drive.'
    }
    if ($microbits.Count -gt 1) {
        Stop-WithError "$($microbits.Count) micro:bits are connected. Leave only the one to write to."
    }
    try { $version = Write-Microbit $microbits[0] }
    catch { Stop-WithError $_.Exception.Message }
    Write-Output "The program was written to the micro:bit $version."
    exit 0
}

# Count each micro:bit once, by the result of its last writing.
$results = @{}
$told = $null
while ($true) {
    $microbits = @(Get-Microbits)
    if ($microbits.Count -ne 1) {
        $message = 'Connect the next micro:bit. Press Ctrl+C to finish.'
        if ($microbits.Count -gt 1) { $message = "$($microbits.Count) micro:bits are connected. Leave only the one to write to." }
        # Tell the same thing only once.
        if ($message -ne $told) { [Console]::WriteLine($message) }
        $told = $message
        Start-Sleep -Milliseconds 500
        continue
    }
    $told = $null
    $id = $microbits[0].Id
    try {
        try { $version = Write-Microbit $microbits[0] }
        catch {
            # A tab of MakeCode connects to a new micro:bit by itself, which disturbs the writing, but not a second one.
            $microbit = if ($refusal) { Get-SettledMicrobit $id }
            if (-not $microbit) { throw }
            [Console]::WriteLine("The writing failed: $refusal Writing once more.")
            $version = Write-Microbit $microbit
        }
        $results[$id] = 'written'
        [Console]::WriteLine("The program was written to the micro:bit $version.")
    }
    catch {
        $results[$id] = 'failed'
        [Console]::WriteLine("Failed: $($_.Exception.Message)")
    }
    $written = @($results.Values | Where-Object { $_ -eq 'written' }).Count
    [Console]::WriteLine("#total $written $($results.Count - $written)")
    if (Test-Connected $id) { [Console]::WriteLine('Disconnect this micro:bit.') }
    while (Test-Connected $id) { Start-Sleep -Milliseconds 500 }
}
