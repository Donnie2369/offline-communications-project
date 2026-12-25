<#
Install-KJ6TTN.ps1 - the KJ6TTN shelter server on a Windows 10/11 PC, with NO internet (31 Oct 2026, branch multiplatform).
Started by INSTALL.cmd (right-click, Run as administrator) from the PC offline install stick's windows folder.

What it does, one step at a time (it says what each step does and how long it takes; nothing is silent):
  1. Checks this PC: Windows version, 64-bit Intel/AMD, virtualization on, disk space, memory.
  2. Turns on Windows' own Linux (WSL 2): two Windows features.  May need ONE restart; then run INSTALL.cmd again.
  3. Installs WSL itself from the stick if this Windows doesn't have it (wsl.<version>.x64.msi).
  4. Puts Ubuntu 26.04 in, from the stick, under the name KJ6TTN (folder C:\KJ6TTN\wsl).
  5. Makes your Ubuntu user (you type its password in Ubuntu's own prompt; it is never saved in a file).
  6. Windows settings for a server: never sleep, lid closed = keep running, the firewall lets the server's
     web pages and Pat (ports 80, 443, 8774) in, and the server starts at every Windows start.
  7. Runs the PC stick's own installer inside Ubuntu (the same one an Ubuntu PC uses).
Every Windows setting it changes is written down first in C:\KJ6TTN\backup with UNDO.txt; UNDO.cmd puts them back.
No passwords are written in any file.  The log: C:\KJ6TTN\logs.
NOT TESTED ON A REAL WINDOWS PC YET (31 Oct 2026).  See docs/INSTALL-WINDOWS.md.
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,                 # only step 1: change nothing
    [string]$Distro = 'KJ6TTN'
)
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'                     # wsl.exe answers in plain text instead of UTF-16
$Home2  = 'C:\KJ6TTN'
$Backup = Join-Path $Home2 'backup'
$Logs   = Join-Path $Home2 'logs'
$WslDir = Join-Path $Home2 'wsl'
$Stamp  = Get-Date -Format 'yyyyMMdd-HHmmss'
$WslCreator = '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}'   # Windows' own id for WSL's virtual machine (Hyper-V firewall)
$Ports = @(80, 443, 8774)

function Write-Step([string]$Text)  { Write-Host ''; Write-Host $Text -ForegroundColor Cyan }
function Write-Ok([string]$Text)    { Write-Host "   ok  $Text" -ForegroundColor Green }
function Write-Note([string]$Text)  { Write-Host "   $Text" }
function Stop-Install([string]$Text) {
    Write-Host ''
    Write-Host "STOPPED: $Text" -ForegroundColor Red
    Write-Host "(Nothing after this step was changed.  The log is in $Logs)"
    try { Stop-Transcript | Out-Null } catch { Write-Verbose 'no transcript' }
    exit 1
}
function Read-Answer([string]$Question, [string]$Default) {
    # Every question says what Enter does (30 Oct 2026).
    $a = Read-Host "$Question [$Default] (Enter = $Default)"
    if ([string]::IsNullOrWhiteSpace($a)) { return $Default }
    return $a.Trim()
}
function Invoke-Busy([string]$Label, [int]$EstSeconds, [scriptblock]$Work) {
    # A moving line while something runs, so a long step never looks frozen.
    $job = Start-Job -ScriptBlock $Work
    $t0 = Get-Date; $spin = '|/-\'; $i = 0
    while ($job.State -in 'NotStarted', 'Running') {
        $el = [int][math]::Floor(((Get-Date) - $t0).TotalSeconds)
        $h = if ($el -gt ($EstSeconds * 2 + 10)) { 'taking longer than usual, still working' } else { "usually about $([math]::Ceiling($EstSeconds / 60)) min" }
        Write-Host -NoNewline ("`r   {0} {1}:{2:d2} ({3})  {4}      " -f $spin[$i++ % 4], [int][math]::Floor($el / 60), ($el % 60), $h, $Label)
        Start-Sleep -Milliseconds 250
    }
    Write-Host -NoNewline "`r"; Write-Host (' ' * 110) -NoNewline; Write-Host -NoNewline "`r"
    $out = Receive-Job $job -ErrorAction SilentlyContinue 2>&1
    $failed = $job.State -ne 'Completed'
    Remove-Job $job -Force
    $out | Out-File -Append -FilePath (Join-Path $Logs "busy-$Stamp.log")
    if ($failed) { Write-Host "   FAILED  $Label" -ForegroundColor Red; return $false }
    $sec = [int][math]::Floor(((Get-Date) - $t0).TotalSeconds)
    Write-Ok ("{0}   {1}:{2:d2}" -f $Label, [int][math]::Floor($sec / 60), ($sec % 60))
    return $true
}
function Invoke-Wsl {
    # wsl.exe with its warnings kept out of the way: in Windows PowerShell 5.1 a native program's redirected error
    # output would otherwise stop the script (review 31 Oct).  The exit code is in $LASTEXITCODE as usual.
    $ErrorActionPreference = 'Continue'
    & wsl.exe @args 2>$null | ForEach-Object { ($_ -replace "`0", '') }
}
function Get-WslDistroList {
    return @(Invoke-Wsl --list --quiet | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}
function Find-Stick {
    # The PC install stick: this script's own stick if it runs from one, else any drive that has the folder.
    $here = Split-Path -Parent $PSScriptRoot
    if (Test-Path (Join-Path $here 'install.sh')) { return $here }
    foreach ($d in Get-PSDrive -PSProvider FileSystem) {
        $p = Join-Path $d.Root 'KJ6TTN-PC-INSTALL'
        if (Test-Path (Join-Path $p 'install.sh')) { return $p }
    }
    return $null
}
function ConvertTo-WslPath([string]$WinPath) {
    $q = Split-Path -Qualifier $WinPath
    $rest = $WinPath.Substring($q.Length) -replace '\\', '/'
    return '/mnt/' + $q.TrimEnd(':').ToLower() + $rest
}

New-Item -ItemType Directory -Force -Path $Home2, $Backup, $Logs | Out-Null
# Review 31 Oct: the start-up script here runs with full rights, so only administrators may change this folder
# (Administrators and SYSTEM full, Users read; by number, so it works in any Windows language).
& icacls.exe $Home2 /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' | Out-Null
try { Start-Transcript -Path (Join-Path $Logs "install-$Stamp.txt") | Out-Null } catch { Write-Verbose 'no transcript' }
Write-Host "== KJ6TTN server for Windows: install with no internet, $env:COMPUTERNAME, $(Get-Date -Format 'yyyy-MM-dd HH:mm') =="
Write-Host '7 steps.  Steps 4 and 7 take the longest (a line shows what is happening).'

# ---------------------------------------------------------------------------------------------------------------
Write-Step '1/7 Checking this PC (a few seconds)'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Stop-Install 'it must run as administrator: right-click INSTALL.cmd and choose "Run as administrator".' }
$os = Get-CimInstance Win32_OperatingSystem
$build = [int]$os.BuildNumber
if ($build -lt 19041) { Stop-Install "this Windows is too old for WSL 2 (build $build; Windows 10 version 2004 or newer is needed).  Update Windows first, or wipe the PC and use the Ubuntu way (docs/INSTALL-PC-STICK.md)." }
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { Stop-Install 'this is an ARM Windows PC (Snapdragon).  The stick has the Intel/AMD programs only.  Not built yet.' }
if (-not [Environment]::Is64BitOperatingSystem) { Stop-Install 'this Windows is 32-bit; the server needs 64-bit.' }
$mirrored = $build -ge 22621          # Windows 11 22H2 and later: WSL can share Windows' own network address
$cs = Get-CimInstance Win32_ComputerSystem
$virtOn = $cs.HypervisorPresent -or (@(Get-CimInstance Win32_Processor | Where-Object { $_.VirtualizationFirmwareEnabled }).Count -gt 0)
if (-not $virtOn) {
    Stop-Install ('virtualization is off in this PC''s BIOS.  Restart, open the BIOS setup (often F2, F10 or Del at the start),' +
        ' turn on "Intel Virtualization Technology" / "VT-x" or "SVM Mode" (AMD), save, and run INSTALL.cmd again.')
}
$memGB = [math]::Round($cs.TotalPhysicalMemory / 1GB)
$freeGB = [math]::Round((Get-PSDrive C).Free / 1GB)
Write-Ok ("Windows build {0} ({1}), {2} GB memory, {3} GB free on C:" -f $build, $(if ($mirrored) { 'Windows 11 22H2 or later' } else { 'Windows 10 or early 11' }), $memGB, $freeGB)
if ($freeGB -lt 40) { Stop-Install "not enough room on C: ($freeGB GB free, about 40 GB needed)." }
if ($memGB -lt 8) { Write-Note "NOTE  $memGB GB of memory: the server will be slow; Windows and the server share it." }
$busyPorts = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $Ports -contains $_.LocalPort } | Select-Object -ExpandProperty LocalPort -Unique)
if ($busyPorts.Count -gt 0) { Write-Note "NOTE  another program on Windows already uses port(s) $($busyPorts -join ', '); the server's pages may not open.  Close it (e.g. IIS, Skype)." }
$Stick = Find-Stick
if (-not $Stick) { Stop-Install 'the PC install stick (folder KJ6TTN-PC-INSTALL) was not found.  Plug it in and run INSTALL.cmd from its windows folder.' }
Write-Ok "install stick: $Stick"
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
Write-Note "Windows user: $me  (the server belongs to this user; sign in as this user to look after it)"
if ($CheckOnly) { Write-Host ''; Write-Host 'Check done: nothing was changed.'; exit 0 }

# ---------------------------------------------------------------------------------------------------------------
Write-Step "2/7 Windows' own Linux (WSL 2): two Windows features (about 1 minute)"
$needRestart = $false
foreach ($f in 'VirtualMachinePlatform', 'Microsoft-Windows-Subsystem-Linux') {
    $st = (Get-WindowsOptionalFeature -Online -FeatureName $f).State
    if ($st -eq 'Enabled') { Write-Ok "$f already on"; continue }
    Write-Note "Turning on $f (from Windows itself; no download) ..."
    $r = Enable-WindowsOptionalFeature -Online -FeatureName $f -All -NoRestart
    if ($r.RestartNeeded) { $needRestart = $true }
    Add-Content (Join-Path $Backup 'UNDO.txt') "Windows feature turned on $Stamp : $f   (to turn off: Disable-WindowsOptionalFeature -Online -FeatureName $f)"
    Write-Ok "$f on"
}
if ($needRestart) {
    Write-Host ''
    Write-Host 'Windows must restart ONCE to finish turning these on.' -ForegroundColor Yellow
    Write-Host 'After the restart: sign in as the same user and run INSTALL.cmd again (Run as administrator).'
    Write-Host 'It carries on from here.'
    $a = Read-Answer '   Restart now? (y/n)' 'y'
    try { Stop-Transcript | Out-Null } catch { Write-Verbose 'no transcript' }
    if ($a -match '^[Yy]') { Restart-Computer -Force }
    exit 0
}

# ---------------------------------------------------------------------------------------------------------------
Write-Step '3/7 WSL itself'
# Review 31 Oct: an old WSL (before 2.0) has no shared ("mirrored") network or WSL firewall: take the stick's newer one.
$v = (Invoke-Wsl --version | Out-String)
$have = $null
if ($LASTEXITCODE -eq 0 -and $v -match '(\d+)\.(\d+)\.(\d+)') { $have = [version]("{0}.{1}.{2}" -f $Matches[1], $Matches[2], $Matches[3]) }
$msi = Get-ChildItem -Path (Join-Path $Stick 'windows') -Filter 'wsl*.x64.msi' -ErrorAction SilentlyContinue |
    Sort-Object { if ($_.Name -match '(\d+\.\d+\.\d+)') { [version]$Matches[1] } else { [version]'0.0.0' } } | Select-Object -Last 1
$msiVer = $null; if ($msi -and $msi.Name -match '(\d+\.\d+\.\d+)') { $msiVer = [version]$Matches[1] }
$good = $have -and ($have -ge [version]'2.0.0') -and (-not $msiVer -or $have -ge $msiVer)
if ($good) { Write-Ok "already here: WSL $have" }
elseif (-not $msi -and $have) { Write-Note "NOTE  WSL $have is old and the stick has no newer one; carrying on (the network may need its ports forwarded)." }
elseif (-not $msi) { Stop-Install 'this Windows has no WSL, and the stick has no WSL installer (wsl.<version>.x64.msi).  Make the stick again with --windows on the QTH.' }
if ($msi -and -not $good) {
    $work = [scriptblock]::Create("`$p = Start-Process msiexec.exe -Wait -PassThru -ArgumentList '/i','`"$($msi.FullName)`"','/passive','/norestart'; if (`$p.ExitCode -ne 0 -and `$p.ExitCode -ne 3010) { throw ('msiexec exit ' + `$p.ExitCode) }")
    $ok = Invoke-Busy "Installing WSL from the stick ($($msi.Name))" 90 $work
    if (-not $ok) { Stop-Install 'WSL did not install (see the log).' }
    Add-Content (Join-Path $Backup 'UNDO.txt') "WSL installed $Stamp from $($msi.Name)   (to remove: Settings > Apps > Windows Subsystem for Linux > Uninstall)"
}
Invoke-Wsl --set-default-version 2 | Out-Null

# ---------------------------------------------------------------------------------------------------------------
Write-Step "4/7 Ubuntu 26.04 inside Windows, named $Distro"
if ((Get-WslDistroList) -contains $Distro) { Write-Ok "$Distro is already here (kept as it is)" }
else {
    $img = Get-ChildItem -Path (Join-Path $Stick 'windows') -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'wsl.*amd64|amd64.*wsl' -and $_.Name -match '\.(wsl|tar\.gz)$' } | Select-Object -First 1
    if (-not $img) { Stop-Install 'the stick has no Ubuntu for WSL (ubuntu-...-wsl-amd64.wsl).  Make the stick again with --windows on the QTH.' }
    New-Item -ItemType Directory -Force -Path $WslDir | Out-Null
    $src = $img.FullName; $dst = $WslDir; $name = $Distro
    $ok = Invoke-Busy "Putting Ubuntu in ($([math]::Round($img.Length / 1MB)) MB)" 120 ([scriptblock]::Create("& wsl.exe --import '$name' '$dst' '$src' --version 2; if (`$LASTEXITCODE -ne 0) { throw 'wsl --import failed' }"))
    if (-not $ok) { Stop-Install 'Ubuntu could not be put in (see the log).  Is virtualization on, and did Windows restart after step 2?' }
    Add-Content (Join-Path $Backup 'UNDO.txt') ("Ubuntu put in $Stamp as $Distro in $WslDir   (removing it ERASES the server and its messages: " +
        "only with the owner's OK:  wsl --unregister $Distro)")
}

# ---------------------------------------------------------------------------------------------------------------
Write-Step '5/7 Your Ubuntu user'
$cur = (Invoke-Wsl -d $Distro -u root -- sed -n 's/^default=//p' /etc/wsl.conf | Out-String).Trim()
if ($cur) { Write-Ok "already made: $cur" ; $user = $cur }
else {
    Write-Note 'The server runs as an Ubuntu user of its own (its name: small letters and numbers, no spaces).'
    do {
        $user = (Read-Answer '   Ubuntu user name' 'kj6ttn').ToLower()
        $good = $user -match '^[a-z][a-z0-9-]{1,30}$'
        if (-not $good) { Write-Note 'Small letters a-z, numbers and - only, starting with a letter.  Try again.' }
    } while (-not $good)
    Invoke-Wsl -d $Distro -u root -- id -u $user | Out-Null
    if ($LASTEXITCODE -ne 0) {      # a re-run after a stop: the user may already be there
        Invoke-Wsl -d $Distro -u root -- useradd -m -s /bin/bash -G sudo $user | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-Install "the user $user could not be made." }
    }
    Write-Note "Now type a password for $user (twice).  Your typing may show as stars, or not at all: both are normal, the keyboard is working.  Keep it in your password manager:"
    Write-Note 'it is asked when the server installs and when you look after it.  It is not saved in any file.'
    $tries = 0
    do { & wsl.exe -d $Distro -u root -- passwd $user; $tries++ } while ($LASTEXITCODE -ne 0 -and $tries -lt 5)
    if ($LASTEXITCODE -ne 0) { Stop-Install 'the password was not set (5 tries).  Run INSTALL.cmd again.' }
    # systemd on (Docker needs it), this user by default, Windows' programs kept out of Ubuntu's search path.
    # Written by printf inside Ubuntu (no Windows line ends, no quotes to pass through).
    $conf = '[boot]\nsystemd=true\n\n[user]\ndefault=' + $user + '\n\n[interop]\nappendWindowsPath=false\n'
    & wsl.exe -d $Distro -u root -- sh -c "printf '$conf' > /etc/wsl.conf"
    if ($LASTEXITCODE -ne 0) { Stop-Install 'the Ubuntu settings file (/etc/wsl.conf) could not be written.' }
    Invoke-Wsl --terminate $Distro | Out-Null
    Write-Ok "user $user made; Ubuntu restarts with systemd"
}

# ---------------------------------------------------------------------------------------------------------------
Write-Step '6/7 Windows settings for a server (a few seconds; each one is undone by UNDO.cmd)'
# The network: Windows 11 22H2+ shares Windows' own address with Ubuntu ("mirrored"); older ones forward the ports.
$wslcfg = Join-Path $env:USERPROFILE '.wslconfig'
if (Test-Path $wslcfg) { Copy-Item $wslcfg (Join-Path $Backup ".wslconfig.before-$Stamp") }
else { Set-Content (Join-Path $Backup ".wslconfig.before-$Stamp.none") 'There was no .wslconfig before; UNDO removes it.' }
$mode = if ($mirrored) { 'mirrored' } else { 'nat' }
$memWsl = [math]::Max(2, [math]::Floor($memGB * 0.75))       # WSL takes half the memory unless told (review 31 Oct)
$ours = @("networkingMode=$mode", 'vmIdleTimeout=-1', "memory=$($memWsl)GB")
# Keep the owner's own settings: drop only the lines we set, then put ours under [wsl2].
$old = @(); if (Test-Path $wslcfg) { $old = @(Get-Content $wslcfg | Where-Object { $_ -notmatch '^\s*(networkingMode|vmIdleTimeout|memory)\s*=' -and $_ -notmatch 'KJ6TTN server' }) }
$lines = @('# KJ6TTN server (Install-KJ6TTN.ps1); the old file is in C:\KJ6TTN\backup')
if ($old -match '^\s*\[wsl2\]\s*$') {
    foreach ($l in $old) { $lines += $l; if ($l -match '^\s*\[wsl2\]\s*$') { $lines += $ours } }
} else { $lines += @('[wsl2]') + $ours + $old }
Set-Content -Path $wslcfg -Value $lines
$why = if ($mirrored) { "(other devices reach the server at this PC's own address)" } else { '(ports forwarded at every start)' }
Write-Ok "Ubuntu's network: $mode $why"
# The firewall: let the server's pages and Pat in, on every kind of network (shelter networks are often "Public").
Get-NetFirewallRule -Group 'KJ6TTN' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'KJ6TTN server (web pages and Pat)' -Group 'KJ6TTN' -Direction Inbound -Protocol TCP -LocalPort $Ports -Action Allow -Profile Any | Out-Null
Write-Ok "Windows firewall: ports $($Ports -join ', ') let in"
if ($mirrored) {
    try {
        Get-NetFirewallHyperVRule -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'KJ6TTN-*' } | Remove-NetFirewallHyperVRule
        New-NetFirewallHyperVRule -Name 'KJ6TTN-web' -DisplayName 'KJ6TTN server (web pages and Pat)' -Direction Inbound -VMCreatorId $WslCreator -Protocol TCP -LocalPorts $Ports -Action Allow | Out-Null
        Write-Ok "WSL's own firewall: ports $($Ports -join ', ') let in"
    } catch { Write-Note "NOTE  WSL's own firewall could not be set ($($_.Exception.Message)); if other devices can't open the pages, see the guide." }
}
# Power: never sleep, lid closed = keep running (on the charger and on battery: a power cut must not stop it).
$scheme = ((& powercfg /getactivescheme) -replace '.*:\s*([0-9a-fA-F-]{36}).*', '$1').Trim()
& powercfg /export (Join-Path $Backup "power-before-$Stamp.pow") $scheme | Out-Null
# The six values themselves, so UNDO puts them back on the same plan (review 31 Oct; the last two 0x numbers that
# powercfg prints for a setting are its plugged-in and battery values, in any Windows language).
$pv = Join-Path $Backup "power-values-$Stamp.txt"
if (-not (Get-ChildItem $Backup -Filter 'power-values-*.txt' -ErrorAction SilentlyContinue)) {
    $rows = @("scheme=$scheme")
    foreach ($s in @('SUB_SLEEP STANDBYIDLE', 'SUB_SLEEP HIBERNATEIDLE', 'SUB_BUTTONS LIDACTION')) {
        $sub, $set = $s -split ' '
        $hex = @((& powercfg /query $scheme $sub $set) | Select-String -Pattern '0x[0-9a-fA-F]{8}' -AllMatches | ForEach-Object { $_.Matches } | ForEach-Object { $_.Value })
        if ($hex.Count -ge 2) { $rows += "$sub $set $([Convert]::ToInt32($hex[-2], 16)) $([Convert]::ToInt32($hex[-1], 16))" }
    }
    Set-Content -Path $pv -Value $rows
}
foreach ($k in 'standby-timeout-ac', 'standby-timeout-dc', 'hibernate-timeout-ac', 'hibernate-timeout-dc') { & powercfg /change $k 0 }
& powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
& powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
& powercfg /setactive SCHEME_CURRENT
Write-Ok 'never sleeps; lid closed = keep running (the old power plan is saved)'
# Start at every Windows start, even before anyone signs in, and keep Ubuntu running.
New-Item -ItemType Directory -Force -Path $Home2 | Out-Null
foreach ($f in 'Start-KJ6TTN.ps1', 'Undo-KJ6TTN.ps1', 'UNDO.cmd', 'START-HERE-WINDOWS.txt') {
    $p = Join-Path $PSScriptRoot $f; if (Test-Path $p) { Copy-Item $p $Home2 -Force }
}
Set-Content (Join-Path $Home2 'settings.txt') @("distro=$Distro", "mode=$mode", "ports=$($Ports -join ',')")
$act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Home2\Start-KJ6TTN.ps1`""
$trg = @((New-ScheduledTaskTrigger -AtStartup), (New-ScheduledTaskTrigger -AtLogOn -User $me))
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$pri = New-ScheduledTaskPrincipal -UserId $me -LogonType S4U -RunLevel Highest
Register-ScheduledTask -TaskName 'KJ6TTN server' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
Write-Ok 'the server starts at every Windows start (task "KJ6TTN server")'
# A desktop icon that opens Ubuntu (to look after the server, or type update-server).
try {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'KJ6TTN Ubuntu.lnk'))
    $lnk.TargetPath = "$env:WINDIR\System32\wsl.exe"; $lnk.Arguments = "-d $Distro --cd ~"; $lnk.Description = 'KJ6TTN server: Ubuntu window'
    $lnk.Save(); Write-Ok 'desktop icon "KJ6TTN Ubuntu" (opens the server''s Ubuntu window)'
} catch { Write-Note 'NOTE  no desktop icon made; open Ubuntu with:  wsl -d KJ6TTN' }
@"
Undo the KJ6TTN Windows settings (made $Stamp): right-click C:\KJ6TTN\UNDO.cmd > Run as administrator.
It removes the start-up task, the firewall rules and the port forwarding, puts .wslconfig back
(copy in $Backup) and the old power plan back (power-before-$Stamp.pow).
It does NOT remove Ubuntu ($Distro) or the server: that would erase its messages.
"@ | Add-Content (Join-Path $Backup 'UNDO.txt')

# ---------------------------------------------------------------------------------------------------------------
Write-Step '7/7 The server, installed inside Ubuntu from the stick (about 20 to 40 minutes)'
Write-Note 'A black window opens: the same installer an Ubuntu PC uses.  It asks for the Ubuntu password once (sudo).'
Write-Note "Setup's questions: press Enter to keep the answer shown.  Internet: n.  Is this a portable kit?  n."
Write-Note 'When it says SETUP IS FINISHED, close that window.  Other devices open:  http://<this PC''s address>'
$ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Loopback' } | Select-Object -First 1).IPAddress
if ($ip) { Write-Note "This PC's address now: $ip   (so: http://$ip )" }
# The new .wslconfig (network, memory) applies only after WSL itself stops (review 31 Oct), so stop it now; then
# start Ubuntu through the start-up task (port forwarding on Windows 10), then the installer in its own window.
Stop-ScheduledTask -TaskName 'KJ6TTN server' -ErrorAction SilentlyContinue
Invoke-Wsl --shutdown | Out-Null
Write-Note 'Restarting WSL with the new settings (about 10 seconds) ...'
Start-Sleep -Seconds 8
Start-ScheduledTask -TaskName 'KJ6TTN server'
Start-Sleep -Seconds 8
$inst = ConvertTo-WslPath (Join-Path $Stick 'install.sh')
Start-Process wsl.exe -ArgumentList @('-d', $Distro, '--cd', '~', '--', 'bash', $inst)
Write-Host ''
Write-Host "Windows part done.  The server's own install runs in the other window." -ForegroundColor Green
Write-Host "Later: C:\KJ6TTN\START-HERE-WINDOWS.txt says how to look after it.  Undo the Windows settings: C:\KJ6TTN\UNDO.cmd"
try { Stop-Transcript | Out-Null } catch { Write-Verbose 'no transcript' }
