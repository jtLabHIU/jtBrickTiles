# Pass lines between the standard input and output and the serial port of the only micro:bit connected by USB.
# It ends when the standard input is closed.
$ErrorActionPreference = 'Stop'

function Stop-WithError([string]$Message) {
    [Console]::Error.WriteLine("Error: $Message")
    exit 1
}

# Find the serial port by the USB vendor of the micro:bit.
$names = @(Get-CimInstance -ClassName Win32_PnPEntity -Filter "PNPDeviceID LIKE 'USB%VID_0D28%'" |
    Where-Object { $_.Name -match '\((COM\d+)\)' } | ForEach-Object { $_.Name -replace '^.*\((COM\d+)\).*$', '$1' })
if ($names.Count -eq 0) { Stop-WithError 'No micro:bit was found. Connect one by USB.' }
if ($names.Count -gt 1) { Stop-WithError "$($names.Count) micro:bits are connected. Leave only one." }

$port = New-Object System.IO.Ports.SerialPort $names[0], 115200
$port.DtrEnable = $true
try { $port.Open() }
catch { Stop-WithError "Could not open $($names[0]). Close the other programs that use the micro:bit, such as MakeCode and the editor." }

try {
    $port.DiscardInBuffer()
    $output = [Console]::Out
    $output.WriteLine("ready $($names[0])")
    $inputStream = [Console]::OpenStandardInput()
    $buffer = New-Object byte[] 256
    $reading = $inputStream.ReadAsync($buffer, 0, $buffer.Length)
    while ($true) {
        if ($port.BytesToRead -gt 0) {
            $output.Write($port.ReadExisting())
            $output.Flush()
        }
        if ($reading.IsCompleted) {
            if ($reading.Result -eq 0) { break }
            $port.Write($buffer, 0, $reading.Result)
            $reading = $inputStream.ReadAsync($buffer, 0, $buffer.Length)
        }
        Start-Sleep -Milliseconds 2
    }
}
finally { $port.Close() }
