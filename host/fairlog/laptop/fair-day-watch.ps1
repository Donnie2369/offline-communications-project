# fair-day-watch.ps1 - the ops laptop's half of the event day recorder (2026-10-22).
#
# Every minute it fetches the gobox's one-page summary (counts only) and saves it in a folder the project team can
# read through the chat app: latest.json (the newest) and summary-<day>.jsonl (one line a minute).
# It keeps the laptop awake while it runs.  Close the window (or Ctrl+C) to stop; the laptop's normal
# sleep settings come back by themselves.
#
# Run (right-click -> Run with PowerShell), or in a PowerShell window:
#   powershell -ExecutionPolicy Bypass -File "%USERPROFILE%\Server Project\fair-day\fair-day-watch.ps1"
#
# The laptop must be on the gobox's Ops Wi-Fi (or a cable on the kit switch): the summary is only served
# to the ops and devices networks.

param(
    [string]$Url = 'http://192.168.208.83/fairlog/latest.json',
    [string]$Folder = (Join-Path $env:USERPROFILE 'Server Project\fair-day'),
    [int]$Seconds = 60
)

$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path $Folder | Out-Null

# Keep the laptop awake while this window is open (no settings are changed).
Add-Type -Namespace KJ6TTN -Name Power -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
public static extern uint SetThreadExecutionState(uint esFlags);
'@
$ES_CONTINUOUS = [uint32]'0x80000000'
$ES_SYSTEM_REQUIRED = [uint32]'0x00000001'
[KJ6TTN.Power]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM_REQUIRED) | Out-Null

$Host.UI.RawUI.WindowTitle = 'KJ6TTN fair day watch - leave open'
Write-Host "Fetching $Url every $Seconds s into $Folder"
Write-Host 'Leave this window open. Close it to stop.'
$fails = 0
try {
    while ($true) {
        $stamp = Get-Date -Format 'HH:mm:ss'
        try {
            $r = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 15
            $text = $r.Content
            $tmp = Join-Path $Folder 'latest.json.tmp'
            [System.IO.File]::WriteAllText($tmp, $text)
            Move-Item -Force $tmp (Join-Path $Folder 'latest.json')
            $day = Get-Date -Format 'yyyy-MM-dd'
            $line = ($text -replace "`r?`n", ' ')
            Add-Content -Path (Join-Path $Folder "summary-$day.jsonl") -Value $line
            $j = $text | ConvertFrom-Json
            $last = $j.last
            $dev = 0
            if ($last.devices) { $last.devices.PSObject.Properties | ForEach-Object { $dev += $_.Value } }
            $req = if ($last.visits) { $last.visits.requests } else { '-' }
            $temp = if ($last.system) { $last.system.temp_max_c } else { '-' }
            $net = if ($last.internet.up) { 'up' } else { 'DOWN' }
            $rec = if ($j.recording) { 'recording' } else { 'NOT recording' }
            Write-Host ("{0}  {1}  devices {2}  requests/min {3}  temp {4} C  internet {5}" -f $stamp, $rec, $dev, $req, $temp, $net)
            $fails = 0
        } catch {
            $fails++
            Write-Host ("{0}  could not reach the gobox ({1}): {2}" -f $stamp, $fails, $_.Exception.Message) -ForegroundColor Yellow
            Add-Content -Path (Join-Path $Folder 'watch-errors.log') -Value ("{0} {1}" -f (Get-Date -Format s), $_.Exception.Message)
        }
        Start-Sleep -Seconds $Seconds
    }
} finally {
    [KJ6TTN.Power]::SetThreadExecutionState($ES_CONTINUOUS) | Out-Null
    Write-Host 'Stopped.'
}
