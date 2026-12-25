<#
Undo-KJ6TTN.ps1 - put back the Windows settings Install-KJ6TTN.ps1 changed (31 Oct 2026).  Started by UNDO.cmd
(right-click, Run as administrator).  It KEEPS Ubuntu (KJ6TTN) and the server with its messages: removing those
erases them, so that is left for the owner to do by hand (wsl --unregister KJ6TTN), only on purpose.
NOT TESTED ON A REAL WINDOWS PC YET (31 Oct 2026).
#>
$ErrorActionPreference = 'Continue'
$Home2 = 'C:\KJ6TTN'; $Backup = Join-Path $Home2 'backup'
function Write-Ok([string]$Text) { Write-Host "   ok  $Text" -ForegroundColor Green }
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'Run it as administrator: right-click UNDO.cmd > Run as administrator.' -ForegroundColor Red; exit 1 }
Write-Host '== Undo the KJ6TTN Windows settings (a few seconds; the server and its messages are kept) =='
$a = Read-Host 'Put back the Windows settings and stop starting the server with Windows? (y/n) [n] (Enter = n)'
if ($a -notmatch '^[Yy]') { Write-Host 'Nothing changed.'; exit 0 }
if (Get-ScheduledTask -TaskName 'KJ6TTN server' -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName 'KJ6TTN server' -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName 'KJ6TTN server' -Confirm:$false; Write-Ok 'start-up task removed'
}
Get-NetFirewallRule -Group 'KJ6TTN' -ErrorAction SilentlyContinue | Remove-NetFirewallRule; Write-Ok 'firewall rules removed'
try { Get-NetFirewallHyperVRule -ErrorAction Stop | Where-Object { $_.Name -like 'KJ6TTN-*' } | Remove-NetFirewallHyperVRule; Write-Ok "WSL's firewall rule removed" } catch { Write-Verbose 'no Hyper-V firewall here' }
$ports = '80,443,8774'
if (Test-Path (Join-Path $Home2 'settings.txt')) { $m = Select-String -Path (Join-Path $Home2 'settings.txt') -Pattern '^ports=(.*)$'; if ($m) { $ports = $m.Matches[0].Groups[1].Value } }
foreach ($p in $ports -split ',') { & netsh interface portproxy delete v4tov4 listenport=$p listenaddress=0.0.0.0 2>&1 | Out-Null }
Write-Ok 'port forwarding removed'
$wslcfg = Join-Path $env:USERPROFILE '.wslconfig'
$first = Get-ChildItem $Backup -Filter '.wslconfig.before-*' -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -First 1
if ($first) {
    if (Test-Path $wslcfg) { Copy-Item $wslcfg (Join-Path $Backup ".wslconfig.at-undo-$(Get-Date -Format yyyyMMdd-HHmmss)") }
    if ($first.Name -like '*.none') { Remove-Item $wslcfg -ErrorAction SilentlyContinue; Write-Ok '.wslconfig removed (there was none before; a copy is in the backup folder)' }
    else { Copy-Item $first.FullName $wslcfg -Force; Write-Ok ".wslconfig put back ($($first.Name))" }
}
# The first install's saved values go back onto the same power plan (no extra plans are made).
$pv = Get-ChildItem $Backup -Filter 'power-values-*.txt' -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -First 1
if ($pv) {
    $rows = Get-Content $pv.FullName
    $scheme = (($rows | Where-Object { $_ -like 'scheme=*' }) -replace '^scheme=', '')
    $n = 0
    foreach ($r in $rows) {
        $f = $r -split ' '
        if ($f.Count -eq 4) { & powercfg /setacvalueindex $scheme $f[0] $f[1] $f[2]; & powercfg /setdcvalueindex $scheme $f[0] $f[1] $f[3]; $n++ }
    }
    & powercfg /setactive $scheme
    Write-Ok "sleep and lid settings put back ($n settings, from $($pv.Name))"
} else {
    Write-Host '   No saved power settings found; set sleep and the lid in Settings > System > Power.'
    Write-Host "   (A full copy of the old plan is in $Backup\power-before-*.pow: powercfg /import <file>)"
}
$icon = Join-Path ([Environment]::GetFolderPath('Desktop')) 'KJ6TTN Ubuntu.lnk'
if (Test-Path $icon) { Remove-Item $icon; Write-Ok 'desktop icon removed (Ubuntu still opens with:  wsl -d KJ6TTN)' }
Write-Host ''
Write-Host 'Done.  Kept: Ubuntu (KJ6TTN) with the server and its messages, the WSL features, the C:\KJ6TTN folder.'
Write-Host 'Start the server by hand any time:  C:\KJ6TTN\Start-KJ6TTN.ps1   (or run INSTALL.cmd again to set it all up again).'
