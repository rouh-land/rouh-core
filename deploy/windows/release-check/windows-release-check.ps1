# The Windows release check (task 186): what a real Windows 11 computer proves before rouh.land
# offers Rouh to Windows, and again for each release. GitHub's Windows machines cannot run WSL2, so
# a person runs this by hand on an ordinary Windows 11 PC. In PowerShell, not as administrator:
#
#   irm https://raw.githubusercontent.com/rouh-land/rouh-core/main/deploy/windows/release-check/windows-release-check.ps1 -OutFile "$env:TEMP\rouh-check.ps1"; powershell -ExecutionPolicy Bypass -File "$env:TEMP\rouh-check.ps1"
#
# It says what it will do and asks first. It leaves one text file on the Desktop,
# rouh-windows-check.txt, without the user's or the computer's name. The same line with -Undo at
# its end puts everything back after a run that was cut off.
#
# Safe on a PC in use: it stops before changing anything when a Rouh, or a kept copy of one, is
# there already, when another WSL Linux is running, or when port 8420 is taken. The one thing it
# shares with other WSL Linuxes is .wslconfig, which it puts back byte for byte. It never removes a
# Rouh somebody has set up. README.md beside it has the whole list.
#
#   1. from empty: install.ps1 as a person runs it, and everything it set up checked from Windows;
#   2. left alone for -IdleMinutes, and still up (WSL's idle shut-down);
#   3. update, and back;
#   4. sleep and wake: two minutes, and Rouh answers again within two minutes of waking;
#   5. uninstall, Keep my data, then install again: the same Rouh comes back;
#   6. uninstall, Wipe my data; then what the check itself left is removed.
# A step that could not run is said as skipped, never as passed.
#
#   -Yes  ask nothing      -Sleep / -NoSleep  decide the sleep test without asking
#   -Undo  only put things back      -KeepAfter  leave Rouh installed at the end
#   -Installer PATH|URL    -Out DIR    -IdleMinutes N
param(
    [string]$Installer = 'https://rouh.land/install.ps1',
    [string]$Out = (Join-Path $env:TEMP ("rouh-release-check-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [int]$IdleMinutes = 15,
    [switch]$Sleep,
    [switch]$NoSleep,
    [switch]$KeepAfter,
    [switch]$Yes,
    [switch]$Undo
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$log = Join-Path $Out 'check.log'
$utf8 = New-Object System.Text.UTF8Encoding $false
$results = [ordered]@{}

# --- saying it, without the person's name or a setup code ------------------------------------------
function Clean([string]$t) {
    $t = $t -replace 'code=[^\s"&]+', 'code=...' -replace "`0", ''
    foreach ($n in @($env:USERPROFILE, $env:COMPUTERNAME, $env:USERDOMAIN, $env:USERNAME)) {
        if ($n -and $n.Length -gt 2) { $t = $t -replace [regex]::Escape($n), '(hidden)' }
    }
    return $t
}
function Log([string]$t) { [IO.File]::AppendAllText($log, (Clean $t) + "`r`n", $utf8) }
function Note([string]$t) { Write-Host "$(Get-Date -Format 'HH:mm:ss') $t"; Log "$(Get-Date -Format 'HH:mm:ss') $t" }
function Pass([string]$id) { $results[$id] = 'pass'; Note "PASS $id" }
function Fail([string]$id, [string]$why) { $results[$id] = 'fail'; Note "FAIL $id - $why" }
function Skip([string]$id, [string]$why) { $results[$id] = 'skipped'; Note "SKIP $id - $why" }
function Check([string]$id, [scriptblock]$test, [string]$why) {
    try { if (& $test) { Pass $id } else { Fail $id $why } } catch { Fail $id "$why ($($_.Exception.Message))" }
}
function Refuse([string]$why) { Write-Host ''; Write-Host "Not started, and nothing was changed: $why" -ForegroundColor Yellow; Log "REFUSED $why"; exit 2 }
function Ask([string]$q) { if ($Yes) { return $true }; return ((Read-Host "$q [y/N]") -match '^(y|yes)$') }

# --- WSL, the installer and Rouh ---------------------------------------------------------------------
$env:WSL_UTF8 = '1'
$rouhHome = Join-Path $env:LOCALAPPDATA 'Rouh'
$rouhPs1 = Join-Path $rouhHome 'rouh.ps1'
$taskName = 'Rouh keeps running'
$wslconfig = Join-Path $env:USERPROFILE '.wslconfig'
$mine = Join-Path $env:LOCALAPPDATA 'RouhCheck'     # what was here before, until it is put back
$before = Join-Path $mine 'before.json'
$wslExe = if ($env:ROUH_WSL_EXE) { $env:ROUH_WSL_EXE } else { 'wsl.exe' }   # a stand-in, for the check's own test

# Run EXE ARGS: every line it prints, its errors too, and its exit code. In Windows PowerShell 5.1 a
# line on the error stream would stop this script under 'Stop', so it is 'Continue' here.
function Run([string]$exe, [string[]]$a, [switch]$Show) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $enc = $null; try { $enc = [Console]::OutputEncoding; [Console]::OutputEncoding = $utf8 } catch { $enc = $null }
    try {
        $lines = New-Object System.Collections.Generic.List[string]
        & $exe @a 2>&1 | ForEach-Object { $l = ("$_" -replace "`0", ''); $lines.Add($l); Log "  $l"; if ($Show) { Write-Host "  $(Clean $l)" } }
        return @{ Code = $LASTEXITCODE; Out = $lines.ToArray() }
    } catch { Log "  $_"; return @{ Code = 127; Out = @("$_") } }
    finally { $ErrorActionPreference = $prev; if ($null -ne $enc) { try { [Console]::OutputEncoding = $enc } catch { $null = $_ } } }
}
function Wsl([string[]]$a) { return Run $wslExe $a }
# A command in Rouh's Linux, as its user. It goes in as base64, so neither PowerShell nor WSL reads its quotes.
function InRouh([string]$cmd) {
    $b = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($cmd))
    return Wsl @('-d', 'Rouh', '-u', 'rouh', '--cd', '~', '--exec', 'sh', '-lc', "echo $b | base64 -d | sh")
}
function Distros([switch]$Running) {
    $r = Wsl $(if ($Running) { @('--list', '--running', '--quiet') } else { @('--list', '--quiet') })
    if ($r.Code -ne 0) { return @() }
    return @($r.Out | ForEach-Object { $_.Trim() } | Where-Object { $_ -and $_ -notmatch '\s' })
}
function WslVersion {
    if (-not (Get-Command $wslExe -ErrorAction SilentlyContinue)) { return $null }
    $r = Wsl @('--version'); if ($r.Code -ne 0) { return $null }
    foreach ($l in $r.Out) { if ($l -match '(\d+\.\d+\.\d+)') { return [version]$Matches[1] } }
    return $null
}
function State {
    $r = InRouh '/usr/local/bin/rouh-wsl state'
    $l = @($r.Out | Where-Object { $_ -match '^\{' } | Select-Object -Last 1)
    if ($l.Count -eq 0) { return $null }
    return ($l[0] | ConvertFrom-Json)
}
function Answers { try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 'http://127.0.0.1:8420/healthz').StatusCode -eq 200 } catch { $false } }
function WaitAnswers([int]$seconds) { $end = (Get-Date).AddSeconds($seconds); while ((Get-Date) -lt $end) { if (Answers) { return $true }; Start-Sleep 3 }; return $false }
function PortTaken { $c = New-Object Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1', 8420); return $true } catch { return $false } finally { $c.Close() } }
function HasTask { return $null -ne (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) }
function RunPs1([string]$file, [string[]]$words) {
    $env:ROUH_YES = '1'; $env:ROUH_NO_OPEN = '1'
    return Run 'powershell.exe' (@('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $file) + $words) -Show
}
function RunInstaller([string[]]$words) {
    $file = $Installer
    if ($Installer -match '^https://') { $file = Join-Path $Out 'install.ps1'; Invoke-WebRequest -UseBasicParsing $Installer -OutFile $file -UserAgent 'rouh-release-check/1' }
    return RunPs1 $file $words
}

# --- what was here before, and putting it back ----------------------------------------------------
function ReadB64([string]$f) { if (Test-Path $f) { return [Convert]::ToBase64String([IO.File]::ReadAllBytes($f)) } return $null }
function SaveBefore($b) { New-Item -ItemType Directory -Force -Path $mine | Out-Null; [IO.File]::WriteAllText($before, ($b | ConvertTo-Json), $utf8) }

# PutBack: everything the check brought, gone, and .wslconfig as it was. Only ever called when
# before.json says there was no Rouh here when the check began. $true when nothing is left.
function PutBack {
    $b = [IO.File]::ReadAllText($before) | ConvertFrom-Json
    if ((Distros) -contains 'Rouh') {
        $s = State
        if ($null -ne $s -and $s.owner -eq $true) {
            Note 'The Rouh on this PC has been set up by somebody since the check began, so nothing of it was touched. Remove it yourself if you want: rouh.ps1 uninstall'
            return $false
        }
        if (($null -eq $s -or $s.owner -ne $false) -and -not (Ask 'The Rouh this check installed does not answer. Remove it, with everything in it?')) { return $false }
        $r = Wsl @('--unregister', 'Rouh')
        if ($r.Code -ne 0) { Note 'WSL did not remove Rouh''s Linux. Run: wsl --unregister Rouh'; return $false }
    }
    if (HasTask) { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false }
    if (Test-Path $rouhHome) { Remove-Item -Recurse -Force $rouhHome -ErrorAction SilentlyContinue }
    $now = ReadB64 $wslconfig
    if ($now -ne $b.wslconfig) {
        if ($b.after -and $now -ne $b.after) {
            $to = Join-Path ([Environment]::GetFolderPath('Desktop')) 'wslconfig-before-rouh-check.txt'
            if ($b.wslconfig) { [IO.File]::WriteAllBytes($to, [Convert]::FromBase64String($b.wslconfig)) }
            Note '.wslconfig was changed by somebody else during the check, so it was left; if there was one before, it is on the Desktop.'
        }
        elseif ($b.wslconfig) { [IO.File]::WriteAllBytes($wslconfig, [Convert]::FromBase64String($b.wslconfig)) }
        elseif (Test-Path $wslconfig) { Remove-Item -Force $wslconfig }
    }
    if (-not $b.beforeRouh -and (Test-Path "$wslconfig.before-rouh")) { Remove-Item -Force "$wslconfig.before-rouh" }
    # WSL reads .wslconfig only as it starts: stopped now when nothing of the person's runs in it.
    if ((Distros -Running).Count -eq 0) { $null = Wsl @('--shutdown') }
    else { Note 'Your own Linux is running, so WSL was not stopped; its settings are your old ones the next time it starts.' }
    if (-not $b.hadWsl) { Note 'WSL was not on this PC before. It stays, and does no harm. To remove it: wsl --uninstall' }
    $left = @()
    if ((Distros) -contains 'Rouh') { $left += 'the Linux "Rouh"' }
    if (Test-Path $rouhHome) { $left += $rouhHome }
    if (HasTask) { $left += "the task ""$taskName""" }
    if ($left.Count -gt 0) { Note "Still here: $($left -join ', ')"; return $false }
    Remove-Item -Recurse -Force $mine
    return $true
}

# --- before anything is changed -------------------------------------------------------------------
$facts = Get-CimInstance Win32_OperatingSystem
$pc = Get-CimInstance Win32_ComputerSystem
$carryOn = $false
if (Test-Path $before) {
    $b = [IO.File]::ReadAllText($before) | ConvertFrom-Json
    if ($b.restart -and -not $Undo) { $carryOn = $true; Note 'Carrying on after the restart' }
    else {
        Note 'A check on this PC was cut off. This removes the Rouh it installed and puts .wslconfig back.'
        if (-not (Ask 'Put this PC back as it was?')) { Refuse 'an earlier check is still on this PC.' }
        if (-not (PutBack)) { exit 1 }
        Note 'This PC is as it was before that check.'
        if ($Undo) { exit 0 }
    }
}
elseif ($Undo) { Write-Host 'There is nothing of a check to put back on this PC.'; exit 0 }

if ([int]$facts.BuildNumber -lt 22000 -and -not $Yes) { Refuse 'this check is for Windows 11.' }
$memory = [math]::Round($pc.TotalPhysicalMemory / 1GB)
$free = [math]::Floor((Get-PSDrive -Name $env:LOCALAPPDATA.Substring(0, 1)).Free / 1GB)
if ($memory -lt 8) { Refuse "it needs 8 GB of memory, and this PC has $memory GB." }
if ($free -lt 40) { Refuse "it needs 40 GB of free disk while it runs, and drive $($env:LOCALAPPDATA.Substring(0,2)) has $free GB." }
if (-not $pc.HypervisorPresent -and -not @(Get-CimInstance Win32_Processor)[0].VirtualizationFirmwareEnabled) {
    Refuse 'virtualisation is off. Switch on Intel VT-x or AMD-V (SVM) in the PC''s firmware settings (BIOS), then run this again.'
}
$version = WslVersion
$others = @(Distros)
if ($others -contains 'Rouh') { Refuse 'Rouh is installed on this PC, and this check removes what it installs. Use a PC without Rouh.' }
if (Test-Path $rouhHome) { Refuse "there is something of Rouh's in $rouhHome, perhaps a kept copy of a Rouh. Use another PC, or move that folder away." }
if (HasTask) { Refuse "Task Scheduler already has ""$taskName""." }
if (PortTaken) { Refuse 'another program uses port 8420, which Rouh needs.' }
$on = @(Distros -Running)
if ($on.Count -gt 0) { Refuse "another WSL Linux is running ($($on -join ', ')). Save your work in it and close it (Docker Desktop: Quit), run ""wsl --shutdown"", then this again." }
if ($others.Count -gt 0 -and ($null -eq $version -or $version -lt [version]'2.0.0')) { Refuse 'you have a Linux in an older WSL, and Rouh needs WSL 2.0. Run "wsl --update" yourself first.' }

if (-not $carryOn) {
    Write-Host ''
    Write-Host 'The Rouh for Windows check. About an hour, mostly on its own; leave the PC plugged in.' -ForegroundColor White
    Write-Host '  - installs Rouh as a person would (about 2.5 GB of downloads), checks it, then removes it'
    if ($null -eq $version) { Write-Host '  - switches on WSL, Windows'' built-in Linux: Windows asks for an administrator''s yes, and perhaps a restart. WSL stays afterwards' }
    elseif ($version -lt [version]'2.0.0') { Write-Host "  - updates WSL ($version is older than Rouh needs); the update stays afterwards" }
    if ($others.Count -gt 0) { Write-Host "  - your own Linux ($($others -join ', ')) is not opened or changed; do not start it, or Docker Desktop, until the check is done" }
    Write-Host '  - changes .wslconfig, WSL''s settings file, and puts yours back at the end'
    Write-Host '  - reads and changes none of your other files, and leaves one text file on the Desktop'
    Write-Host ''
    if (-not (Ask 'Start?')) { Refuse 'you said no.' }
    SaveBefore ([ordered]@{ at = (Get-Date).ToString('s'); wslconfig = (ReadB64 $wslconfig); beforeRouh = (Test-Path "$wslconfig.before-rouh"); hadWsl = ($null -ne $version); after = $null; restart = $false })
}
if (-not $Sleep -and -not $NoSleep -and -not $Yes) {
    $Sleep = [switch](Ask 'Near the end, may the PC sleep for two minutes and wake again? Save your work first; if it does not wake by itself, wake it as usual.')
}

# The PC's own sleep would spoil the wait; this holds only while the check runs.
Add-Type -Namespace RouhCheck -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f); [DllImport("powrprof.dll", SetLastError=true)] public static extern bool SetSuspendState(bool hibernate, bool force, bool noWake);'
$stayUp = [Convert]::ToUInt32('80000001', 16); $asUsual = [Convert]::ToUInt32('80000000', 16)
$null = [RouhCheck.Power]::SetThreadExecutionState($stayUp)
$started = Get-Date
$restart = $false; $back = $false; $stopped = $null

try {
    Note "$($facts.Caption) build $($facts.BuildNumber), $env:PROCESSOR_ARCHITECTURE, $memory GB of memory, $free GB free, WSL $version, $($others.Count) other Linux"
    # --- 1. from empty -----------------------------------------------------------------------------
    $t0 = Get-Date
    $r = RunInstaller @()
    if (($r.Out -join "`n") -match 'Restart, then run the same command again') { $restart = $true; throw 'RESTART' }
    Note ("install.ps1 took {0:N0} minutes" -f ((Get-Date) - $t0).TotalMinutes)
    $b = [IO.File]::ReadAllText($before) | ConvertFrom-Json
    $b.after = ReadB64 $wslconfig; $b.restart = $false; SaveBefore $b
    Check 'install.exit' { $r.Code -eq 0 } "install.ps1 exited $($r.Code)"
    Check 'install.distro' { (Distros) -contains 'Rouh' } 'no Rouh in wsl --list'
    if ($results['install.distro'] -ne 'pass') { throw 'Rouh''s Linux is not there, so the rest could not run' }
    Check 'install.wsl2' { ((Wsl @('--list', '--verbose')).Out -join "`n") -match 'Rouh\s+\S+\s+2' } 'Rouh is not a WSL 2 Linux'
    Check 'lockdown.no-windows-drives' { (InRouh 'test ! -e /mnt/c/Windows').Code -eq 0 } '/mnt/c is mounted inside'
    Check 'lockdown.no-interop' { (InRouh 'cmd.exe /c ver').Code -ne 0 } 'a Windows program ran from inside'
    Check 'lockdown.no-general-sudo' { (InRouh 'sudo -n true').Code -ne 0 } 'rouh has general sudo'
    Check 'linux.systemd' { (InRouh 'systemctl is-system-running').Out -match 'running|degraded' } 'systemd is not running'
    Check 'linux.docker' { (InRouh 'docker info --format "{{.ServerVersion}}"').Code -eq 0 } 'Docker does not answer inside'
    $cfg = if (Test-Path $wslconfig) { [IO.File]::ReadAllText($wslconfig) } else { '' }
    Check 'wslconfig' { $cfg -match 'vmIdleTimeout\s*=' -and $cfg -match 'memory\s*=' } '.wslconfig lacks the idle timeout or the memory cap'
    Check 'keep-running.task' { HasTask } 'no task at sign-in'
    Check 'page.from-windows' { WaitAnswers 120 } 'http://127.0.0.1:8420/healthz does not answer from Windows'
    $s = State
    Check 'state.running-no-owner' { $s.running -and ($s.owner -eq $false) } "state: $($s | ConvertTo-Json -Compress)"
    $link = @((InRouh '/usr/local/bin/rouh-wsl link').Out | Where-Object { $_ -match '^http://127\.0\.0\.1:' } | Select-Object -Last 1)
    Check 'setup.link-opens' { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 $link[0]).StatusCode -eq 200 } 'the setup address did not open'
    Check 'walls.landlock' { (InRouh 'cat /sys/kernel/security/lsm').Out -match 'landlock' } 'WSL''s kernel has no Landlock switched on'
    Check 'walls.worker' { (InRouh 'docker compose -p rouh -f ~/rouh/stack/stack.json exec -T worker id -u').Out -match '^[1-9]' } 'the worker does not run, or runs as root'
    Check 'timer.nightly' { (InRouh 'systemctl is-enabled rouh-update.timer').Out -match '^enabled' } 'the nightly update timer is off'

    # --- 2. left alone -----------------------------------------------------------------------------
    if ($IdleMinutes -gt 0) {
        Note "Leaving it alone for $IdleMinutes minutes"
        Start-Sleep -Seconds ($IdleMinutes * 60)
        Check 'idle.still-up' { Answers } "Rouh stopped answering after $IdleMinutes idle minutes"
    } else { Skip 'idle.still-up' '-IdleMinutes 0' }

    # --- 3. update and back ------------------------------------------------------------------------
    $r = RunPs1 $rouhPs1 @('update')
    Check 'update' { $r.Code -eq 0 -and (WaitAnswers 300) } "rouh.ps1 update exited $($r.Code)"
    if ((InRouh 'test -f ~/rouh/releases/previous.json').Code -eq 0) {
        $r = RunPs1 $rouhPs1 @('back')
        Check 'back' { $r.Code -eq 0 -and (WaitAnswers 300) } "rouh.ps1 back exited $($r.Code)"
    } else { Skip 'back' 'a fresh install has one release, so there is none to go back to' }

    # --- 4. sleep and wake -------------------------------------------------------------------------
    if ($Sleep) {
        $wake = (Get-Date).AddMinutes(2); $from = Get-Date
        $a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit'
        $tr = New-ScheduledTaskTrigger -Once -At $wake
        $st = New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries
        Register-ScheduledTask -TaskName 'Rouh release check wake' -Action $a -Trigger $tr -Settings $st -Force | Out-Null
        Note "Going to sleep; the wake timer is at $($wake.ToString('HH:mm:ss')). If the PC stays asleep, wake it as usual."
        $null = [RouhCheck.Power]::SetThreadExecutionState($asUsual)
        $null = [RouhCheck.Power]::SetSuspendState($false, $false, $false)
        # Windows' own log says whether it slept (Kernel-Power 42, or 506 for modern standby).
        $slept = $null
        while ($null -eq $slept -and (Get-Date) -lt $wake.AddMinutes(1)) {
            Start-Sleep -Seconds 5
            $slept = Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-Power'; Id = 42, 506; StartTime = $from } -MaxEvents 1 -ErrorAction SilentlyContinue
        }
        while ($null -ne $slept -and (Get-Date) -lt $wake) { Start-Sleep -Seconds 5 }
        $null = [RouhCheck.Power]::SetThreadExecutionState($stayUp)
        Unregister-ScheduledTask -TaskName 'Rouh release check wake' -Confirm:$false
        if ($null -eq $slept) { Skip 'sleep.wake' 'this PC did not go to sleep when asked' }
        else { Check 'sleep.wake' { WaitAnswers 120 } 'Rouh did not answer within two minutes of waking' }
    } else { Skip 'sleep.wake' 'not wanted on this PC' }

    # --- 5. Keep my data, then Bring back ----------------------------------------------------------
    # A mark in the workspace, and the database's tables. That every byte comes back is proved on
    # Linux, with Rouh stopped (wsl/check-image.sh); here Rouh runs, so its files move on.
    $mark = [guid]::NewGuid().ToString('N')
    $inWorkspace = '. ~/rouh/stack/release.env; docker run --rm --network none --user 0:0 -v rouh_workspace:/v --entrypoint sh "$ROUH_BASE_IMAGE" -c '
    $null = InRouh ($inWorkspace + "'echo $mark > /v/.rouh-release-check'")
    $tables = { $x = (InRouh 'rouh fingerprint').Out -join "`n"; if ($x -match '"database_tables"\s*:\s*("[^"]*"|\d+)') { $Matches[1] } }
    $tablesBefore = & $tables
    $r = RunInstaller @('uninstall', '-Keep', '-Yes')
    $kept = @(Get-ChildItem (Join-Path $rouhHome 'Kept') -Filter 'Rouh-kept-*.tar' -ErrorAction SilentlyContinue)
    Check 'keep.saved' { $r.Code -eq 0 -and $kept.Count -gt 0 -and -not ((Distros) -contains 'Rouh') } "uninstall -Keep exited $($r.Code)"
    $r = RunInstaller @()
    Check 'keep.bring-back' { $r.Code -eq 0 -and (WaitAnswers 600) } "install after Keep exited $($r.Code)"
    $has = (InRouh ($inWorkspace + "'cat /v/.rouh-release-check'")).Out -contains $mark
    $tablesAfter = & $tables
    Check 'keep.same-rouh' { $has -and $tablesBefore -and $tablesBefore -eq $tablesAfter } "mark back: $has; database tables $tablesBefore, then $tablesAfter"

    # --- 6. Wipe my data ---------------------------------------------------------------------------
    if (-not $KeepAfter) {
        $r = RunInstaller @('uninstall', '-Wipe', '-Yes')
        Check 'wipe' { $r.Code -eq 0 -and -not ((Distros) -contains 'Rouh') -and -not (HasTask) } 'Rouh is still there after Wipe'
    } else { Skip 'wipe' '-KeepAfter' }
}
catch { if (-not $restart) { $stopped = "$($_.Exception.Message)"; Fail 'finished' "the check stopped: $stopped" } }
finally {
    $null = [RouhCheck.Power]::SetThreadExecutionState($asUsual)
    if ($restart) { $b = [IO.File]::ReadAllText($before) | ConvertFrom-Json; $b.restart = $true; SaveBefore $b }
    elseif ($KeepAfter) { Note 'Rouh was left installed (-KeepAfter). -Undo removes it.' }
    else { try { $back = PutBack } catch { Note "Putting this PC back stopped: $($_.Exception.Message)" } }
}
if ($restart) {
    Write-Host ''
    Write-Host 'Windows needs a restart to finish switching WSL on. Restart, then run the same line again; it carries on.' -ForegroundColor Yellow
    exit 3
}
if (-not $KeepAfter) {
    if ($back) { Pass 'pc.as-before' } else { Fail 'pc.as-before' 'something of the check is still here; run the same line with -Undo at its end' }
}

# --- one file to hand back --------------------------------------------------------------------------
$count = { param($w) @($results.Values | Where-Object { $_ -eq $w }).Count }
$doc = [ordered]@{ ok = ((& $count 'fail') -eq 0); at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'); minutes = [math]::Round(((Get-Date) - $started).TotalMinutes)
    windows = "$($facts.Caption) $($facts.BuildNumber)"; arch = $env:PROCESSOR_ARCHITECTURE; memory_gb = $memory; wsl = "$version"; results = $results }
$json = $doc | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText((Join-Path $Out 'result.json'), $json, $utf8)
$desk = [Environment]::GetFolderPath('Desktop'); if (-not $desk) { $desk = $Out }
$file = Join-Path $desk 'rouh-windows-check.txt'
Note ("{0} passed, {1} failed, {2} skipped" -f (& $count 'pass'), (& $count 'fail'), (& $count 'skipped'))
[IO.File]::WriteAllText($file, "$json`r`n`r`n" + [IO.File]::ReadAllText($log), $utf8)
Write-Host ''
Write-Host "Done. Give Rouh this file, in the chat: $file" -ForegroundColor White
if (-not $doc.ok) { exit 1 }
exit 0
