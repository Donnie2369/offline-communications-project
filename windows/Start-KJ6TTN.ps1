<#
Start-KJ6TTN.ps1 - started by the Windows task "KJ6TTN server" at every Windows start (and sign-in) (31 Oct 2026).
Starts Ubuntu (KJ6TTN) with its Docker programs, forwards the server's ports on older Windows, and then keeps
Ubuntu running (Windows would otherwise stop it when no window is open).  Writes C:\KJ6TTN\logs\start.log.
Nothing to type.  By hand (as administrator):  powershell -ExecutionPolicy Bypass -File C:\KJ6TTN\Start-KJ6TTN.ps1
NOT TESTED ON A REAL WINDOWS PC YET (31 Oct 2026).
#>
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
$Home2 = 'C:\KJ6TTN'
$log = Join-Path $Home2 'logs\start.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
function Write-Log([string]$Text) { Add-Content -Path $log -Value ("{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text) }
$cfg = @{ distro = 'KJ6TTN'; mode = 'mirrored'; ports = '80,443,8774' }
if (Test-Path (Join-Path $Home2 'settings.txt')) {
    foreach ($l in Get-Content (Join-Path $Home2 'settings.txt')) { if ($l -match '^(\w+)=(.*)$') { $cfg[$Matches[1]] = $Matches[2].Trim() } }
}
$distro = $cfg.distro
# Review 31 Oct: if Ubuntu stops (a WSL update, wsl --shutdown, a crash), start it again a minute later, with its
# ports forwarded again (its address changes) - for as long as Windows runs.
while ($true) {
    Write-Log "start: $distro, network $($cfg.mode)"
    & wsl.exe -d $distro -u root -- systemctl start docker 2>&1 | ForEach-Object { Write-Log ("  " + ($_ -replace "`0", '')) }
    if ($cfg.mode -eq 'nat') {
        # Windows 10 (and early 11): Ubuntu has its own address behind Windows, new at every start.  Forward the ports.
        $ip = $null
        for ($i = 0; $i -lt 30 -and -not $ip; $i++) {
            $ip = ((& wsl.exe -d $distro -- hostname -I) -replace "`0", '' -split '\s+' | Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' } | Select-Object -First 1)
            if (-not $ip) { Start-Sleep -Seconds 2 }
        }
        if ($ip) {
            foreach ($p in $cfg.ports -split ',') {
                & netsh interface portproxy delete v4tov4 listenport=$p listenaddress=0.0.0.0 2>&1 | Out-Null
                & netsh interface portproxy add v4tov4 listenport=$p listenaddress=0.0.0.0 connectport=$p connectaddress=$ip | Out-Null
            }
            Write-Log "  ports $($cfg.ports) forwarded to Ubuntu at $ip"
        } else { Write-Log '  Ubuntu gave no address: ports not forwarded' }
    }
    Write-Log '  holding Ubuntu open'
    # Keeps Ubuntu (and so the server) running; returns only if Ubuntu stops.
    & wsl.exe -d $distro -u root -- sh -c 'exec sleep infinity'
    Write-Log 'Ubuntu stopped; starting it again in 60 seconds'
    Start-Sleep -Seconds 60
}
