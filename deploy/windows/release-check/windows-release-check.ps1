# The Windows release check (task 186): what a real Windows 11 computer proves before rouh.land
# offers Rouh to Windows, and again for each release. It goes on to a first AI reply in the chat, which
# a person sets up in the browser as anybody would. In PowerShell, not as administrator:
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
# Rouh that has another owner than the test's own address. README.md beside it has the whole list.
#
#   1. from empty: install.ps1 as a person runs it, and everything it set up checked from Windows;
#   2. the first AI reply: the person signs up with the test's address, pastes an AI key into Rouh's own
#      page and asks one sum in the chat. This script never sees the key. Only the right answer, with a
#      model's finished answer behind it in Rouh's own record, is a pass;
#   3. Rouh for Windows, the signed app, when the person has downloaded it (skipped otherwise);
#   4. left alone for -IdleMinutes, and still up (WSL's idle shut-down);
#   5. update, and back;
#   6. sleep and wake: two minutes, and Rouh answers again within two minutes of waking;
#   7. uninstall, Keep my data, then install again: the same Rouh comes back;
#   8. uninstall, Wipe my data; then what the check itself left is removed.
# After 4 to 7 the same Rouh, the same chat and its answer must still be there.
# A step that could not run is said as skipped, never as passed, and without the reply the check as a
# whole has not passed.
#
#   -Yes  ask nothing, and leave out what needs a person (2 and 3)
#   -Sleep / -NoSleep  decide the sleep test without asking
#   -Undo  only put things back      -KeepAfter  leave Rouh installed at the end
#   -Installer PATH|URL    -Out DIR    -IdleMinutes N
param(
    [string]$Installer = 'https://rouh.land/install.ps1',
    [string]$Out = (Join-Path $env:TEMP ("rouh-release-check-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [int]$IdleMinutes = 15,
    [int]$personMinutes = 25,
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
$script:same = $null; $script:warned = $false; $script:poor = $false

# --- saying it, without the person's name or a setup code ------------------------------------------
function Clean([string]$t) {
    $t = $t -replace 'code=[^\s"&]+', 'code=...' -replace '\b(sk|AIza)[-_][\w-]{8,}', '(a key)' -replace "`0", ''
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
$testAddress = 'test+windows@rouh.land'             # rouh.land leaves it out of its launch numbers; its letters reach p@rouh.land
$agent = 'Mozilla/5.0 (compatible; RouhInstallTestBot/1.0; +https://rouh.land/)'   # and this is no person taking an installer
$standIn = $env:ROUH_CHECK_PERSON                   # a program in the person's place, for the check's own test: never a pass
$appName = 'Rouh for Windows'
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
    if ($Installer -match '^https://') { $file = Join-Path $Out 'install.ps1'; Invoke-WebRequest -UseBasicParsing $Installer -OutFile $file -UserAgent $agent }
    return RunPs1 $file $words
}

# --- the first AI reply ------------------------------------------------------------------------------
# What the Rouh itself knows, asked inside it: how far setup is, and what became of the sum. Read only, but
# for FRUGAL. No key and no letter is in the answer; `same` is a fingerprint of this Rouh, its chat and the reply.
$LOOK = @'
import hashlib, json, os, re
from rouh import birth
from rouh.models import Spend, TranscriptMessage as M
from rouh.web import claude_signin, firstrun
A, B, ADDRESS = 1, 2, "x"
def words(content):
    try:
        got = json.loads(content)
    except ValueError:
        return str(content)
    return got if isinstance(got, str) else " ".join(b.get("text") or "" for b in got if isinstance(b, dict) and b.get("type") == "text")
out, u = {"owner": False, "reply": ""}, firstrun.the_owner()
if u:
    row, keys = birth.current(str(u.org_id)), firstrun.record(u).get("keys") or {}
    # The running Rouh took the key while it ran; a process beside it, this one, sees only what setup wrote and the key's file.
    good = [c for c, k in keys.items() if k.get("state") == "ok" and os.path.exists(os.path.join(claude_signin.keys_dir(), claude_signin.CHAT_KEYS[c][0]))]
    out.update(owner=True, test=(u.email or "").lower() == ADDRESS, born=bool(row), key=bool(good), no_credit=any(k.get("state") == "no_credit" for k in keys.values()))
    asked = [m for m in M.objects.filter(role="user", note=False).order_by("-id")[:40] if re.search(rf"\b{A}\b.*\b{B}\b", words(m.content), re.S)]
    if asked:
        q = asked[0]
        got = list(M.objects.filter(root=q.root or q.id, role="assistant", notice=False, live=True).order_by("id"))
        said = " ".join(words(m.content) for m in got).strip()
        # What an answer cost is written as it ends, so it is this answer's and not an earlier one's.
        made = got and Spend.objects.filter(session_id=q.session_id, ts__gte=got[-1].ts - 2, output_tokens__gt=0).exclude(model="").order_by("id").first()
        right = bool(re.search(rf"\b{A + B}\b", said)) and "Claude Code stopped:" not in said
        out.update(reply="real" if right and made else "no model" if right else "wrong" if said else "nothing", said=said[:160], model=made.model if made else "")
        same = [row.birth_key if row else "", str(u.pk), q.id, words(q.content), said]
        out["same"] = hashlib.sha256(json.dumps(same).encode()).hexdigest()[:16]
print(json.dumps(out))
'@
# As the nightly test does (tests/install/full_install.py): the cheapest model, no night or background work, and
# a limit for the day, so the person's key pays for one short answer.
$FRUGAL = @'
import json
from rouh import code_update, freechat, lean, modeldefaults, spending_limit, tenancy
from rouh.config import config
from rouh.web import firstrun
me = str(firstrun.the_owner().pk)
who = tenancy.Tenancy().identity_of(me)
org, by = str(who.org_id), "the Windows check"
modeldefaults.put_mode(org, "saver", by=by)
modeldefaults.put_auto(org, False, "tiers", by=by)
modeldefaults.put_tier(org, "smart", model="claude-haiku-4-5", by=by)
lean.set_preset("installed", by=by, org_id=org, confirm=True)
for one in [i.id for i in lean.ITEMS if i.kind == "job" and "off" in i.modes]:
    if lean.runs(one, org):
        lean.set_choice(one, "off", by=by, org_id=org)
# Taking a newer release by itself starts a run of Claude Code, which the key would pay.
code_update.set_mode(who, "press")
held = spending_limit.put(org, daily=0.15, monthly=0.15, at_limit="stop")
# Asked before there is a key: which model answers once there is one.
object.__setattr__(config, "anthropic_api_key", config.anthropic_api_key or "given")
with tenancy.speaking(who):
    print(json.dumps({"model": freechat.defaults(me)["model"], "stops": held["at_limit"]}))
'@
$sumA = Get-Random -Minimum 120 -Maximum 480; $sumB = Get-Random -Minimum 120 -Maximum 480
$question = "What is $sumA plus $($sumB)? Answer with only the number."
function AskRouh([string]$python) {
    $b = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($python -replace "`r", '')))
    $r = InRouh "echo $b | base64 -d | docker compose -p rouh -f ~/rouh/stack/stack.json exec -T --user 10001:10001 core python manage.py shell"
    $l = @($r.Out | Where-Object { $_ -match '^\{' } | Select-Object -Last 1)
    if ($l.Count -eq 0) { return $null }
    return ($l[0] | ConvertFrom-Json)
}
function Look { return AskRouh ($LOOK -replace 'A, B, ADDRESS = 1, 2, "x"', "A, B, ADDRESS = $sumA, $sumB, ""$testAddress"" ") }
function Say([string]$t) { Write-Host ''; Write-Host $t -ForegroundColor Cyan }
function Clip([string]$t) { try { Set-Clipboard -Value $t } catch { $null = $_ } }
function SetupLink { return @((InRouh '/usr/local/bin/rouh-wsl link').Out | Where-Object { $_ -match '^http://127\.0\.0\.1:' } | Select-Object -Last 1) }

# The person's part. Each stage is seen in Rouh itself, so nobody has to say "done", and is named in the result.
function FirstReply {
    $names = [ordered]@{ owner = 'person.account'; born = 'person.birth'; key = 'person.ai-key'; asked = 'person.question'; reply = 'ai.first-reply' }
    $why = @{ owner = 'no account was made'; born = 'the emailed code was not taken, so Rouh was not born'; key = 'no working AI key was given'; asked = 'the sum was not asked in the chat'; reply = 'no answer came' }
    $say = @{
        owner = "Your part, about five minutes. Rouh's setup is open in your browser.`n  1. Press ""Choose Connected Rouh"".`n  2. Type any name and any password. The email must be  $testAddress  (it is copied: Ctrl+V)."
        born  = "  3. Rouh emailed a 6-digit code. It arrives in p@rouh.land. Type it, then press Next on the page after it."
        key   = "  4. Choose Anthropic and paste your AI key into the page. It shows as dots, and this window never sees it."
        asked = "  5. Press Start talking, then Continue, then Skip for now.`n  6. In the chat paste this (it is copied: Ctrl+V) and press Enter:`n       $question"
        reply = '  Rouh has the question. Waiting for its answer.' }
    try { [Console]::Beep(880, 400) } catch { $null = $_ }
    if ($standIn) { $null = Start-Process powershell.exe -PassThru -WindowStyle Hidden -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$standIn`"", $sumA, $sumB }
    else { $link = SetupLink; Clip $testAddress; Start-Process $link[0] }
    $at = 0; $keys = @($names.Keys); $since = Get-Date; $first = $null; $silent = 0
    Say $say[$keys[0]]
    while ($at -lt $keys.Count) {
        $limit = if ($keys[$at] -eq 'reply') { 3 } else { $personMinutes }
        $s = Look
        if ($null -eq $s) {
            if (++$silent -ge 20) { Fail $names[$keys[$at]] 'Rouh stopped saying how far setup is'; break }
        } else {
            $silent = 0
            $done = @{ owner = $s.owner; born = $s.born; key = $s.key; asked = [bool]$s.reply; reply = ($s.reply -eq 'real') }
            if ($s.owner -and -not $s.test -and -not $script:warned) { $script:warned = $true; Say "  That is not the test's address, so this Rouh counts as a real one on rouh.land, and the check will not remove it by itself." }
            while ($at -lt $keys.Count -and $done[$keys[$at]]) {
                Pass $names[$keys[$at]]
                if ($keys[$at] -eq 'born') {
                    $f = AskRouh $FRUGAL
                    if ($f -and $f.model -match 'haiku' -and $f.stops -eq 'stop') { Pass 'cost.cheapest-model' }
                    else { Skip 'cost.cheapest-model' 'Rouh could not be put on its cheapest model, so the answer may cost up to a dollar' }
                }
                if ($keys[$at] -eq 'key') { Clip $question }
                $at++; $since = Get-Date
                if ($at -lt $keys.Count) { Say $say[$keys[$at]] }
            }
            if ($at -ge $keys.Count) { Note "Rouh answered $question with ""$($s.said)"", from $($s.model)"; return $s.same }
            if ($s.no_credit -and -not $script:poor) { $script:poor = $true; Say '  Anthropic says that key has no credit. Paste another, or add credit and press Check again.' }
            # An answer is written before its cost, so an answer that is not a pass is looked at again before it is a failure.
            if ($s.reply -in 'wrong', 'no model') {
                if ($null -eq $first) { $first = Get-Date }
                elseif (((Get-Date) - $first).TotalSeconds -gt 40) {
                    $said = if ($s.reply -eq 'wrong') { "the chat did not give the right answer: ""$($s.said)"" " } else { 'the chat showed the answer, but no model''s finished answer is in Rouh''s record' }
                    Fail 'ai.first-reply' $said; break
                }
            } else { $first = $null }
        }
        if (((Get-Date) - $since).TotalMinutes -gt $limit) { Fail $names[$keys[$at]] "$($why[$keys[$at]]) in $limit minutes"; break }
        Start-Sleep -Seconds 3
    }
    for ($n = 0; $n -lt $keys.Count; $n++) { if (-not $results.Contains($names[$keys[$n]])) { Skip $names[$keys[$n]] 'an earlier stage did not pass' } }
    return $null
}
# The same Rouh, the same chat and its answer, after something was done to it.
function SameChat([string]$after) {
    if (-not $script:same) { Skip "$after.same-chat" 'there was no first reply to look for'; return }
    $s = $null
    for ($n = 0; $n -lt 20 -and $null -eq $s; $n++) { $s = Look; if ($null -eq $s) { Start-Sleep 6 } }
    $ok = $null -ne $s -and $s.same -eq $script:same -and $s.key
    if ($ok) { Pass "$after.same-chat" } else { Fail "$after.same-chat" "the same Rouh, its chat or its AI key is not there (answer: $($s.reply), key: $($s.key))" }
}

# --- Rouh for Windows, the signed app ------------------------------------------------------------------
function AppEntry {
    $at = 'HKCU:', 'HKLM:' | ForEach-Object { "$_\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"; "$_\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*" }
    return @(Get-ItemProperty $at -ErrorAction SilentlyContinue | Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -eq $appName })[0]
}
# At sign-in: the app writes itself in the machine's list when it runs as administrator, and in the person's own otherwise.
function AppRun {
    foreach ($at in 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Run') {
        Get-ItemProperty $at -ErrorAction SilentlyContinue | ForEach-Object { $_.PSObject.Properties } |
            Where-Object { $_.Name -match '^rouh[- ]' -and "$($_.Value)" -match 'rouh-windows|Rouh for Windows' } | ForEach-Object { @{ At = $at; Name = $_.Name } }
    }
}
function AppProcess { return @(Get-Process -Name 'rouh-windows', $appName -ErrorAction SilentlyContinue) }
function SignedByUs([string]$file) {
    $g = Get-AuthenticodeSignature -LiteralPath $file
    return $g.Status -eq 'Valid' -and $null -ne $g.TimeStamperCertificate -and $g.SignerCertificate.Subject -match 'O=TwoGears EOOD' -and $g.SignerCertificate.Issuer -match 'O=Microsoft Corporation'
}
function RemoveApp {
    AppProcess | Stop-Process -Force -ErrorAction SilentlyContinue
    $e = AppEntry
    if ($e -and $e.PSChildName -match '^\{') { $null = Start-Process msiexec.exe -ArgumentList '/x', $e.PSChildName, $(if ($standIn) { '/qn' } else { '/passive' }), '/norestart' -Wait -PassThru }
    foreach ($p in @(AppRun)) { Remove-ItemProperty $p.At -Name $p.Name -ErrorAction SilentlyContinue }
    return $null -eq (AppEntry) -and @(AppRun).Count -eq 0
}
function CheckApp {
    $folder = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction SilentlyContinue).'{374DE290-123F-4565-9164-39C4925E467B}'
    $folder = if ($env:ROUH_CHECK_DOWNLOADS) { $env:ROUH_CHECK_DOWNLOADS } elseif ($folder) { [Environment]::ExpandEnvironmentVariables($folder) } else { Join-Path $env:USERPROFILE 'Downloads' }
    if (-not $standIn) {
        Say "Last thing with you here, about two minutes: the Windows app.`n  1. On the page you copied the line from, press ""Download the Windows app"", open the file, and open Rouh-for-Windows inside it.`n  2. If Windows warns, read what it says, then More info, Run anyway. Click through to Finish.`n  3. Start ""Rouh for Windows"" from the Start menu if it did not start by itself."
        if ((Read-Host 'Press Enter when it runs, or type S to leave this out') -match '^s') { Skip 'app' 'left out by the person'; return }
    }
    $msi = @(Get-ChildItem $folder -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^Rouh-for-Windows-.*\.(msi|zip)$' } | Sort-Object LastWriteTime -Descending)[0]
    if ($msi -and $msi.Extension -eq '.zip') {
        $out = Join-Path $mine 'app'
        Remove-Item -Recurse -Force $out -ErrorAction SilentlyContinue
        Expand-Archive -LiteralPath $msi.FullName -DestinationPath $out
        $msi = @(Get-ChildItem $out -Recurse -Filter '*.msi')[0]
    }
    if ($null -eq $msi) { Skip 'app.download-signed' 'no Rouh-for-Windows file in Downloads' }
    else { Check 'app.download-signed' { SignedByUs $msi.FullName } "$($msi.Name) is not signed by TwoGears EOOD through Microsoft, with a timestamp" }
    $e = AppEntry
    if ($null -eq $e) { Fail 'app.installed' "$appName is not among Windows' installed apps"; return }
    Pass 'app.installed'
    for ($n = 0; $n -lt 10 -and (AppProcess).Count -eq 0; $n++) { Start-Sleep 2 }
    $run = AppProcess
    Check 'app.runs' { $run.Count -gt 0 } 'the app is not running'
    if ($run.Count -gt 0) { Check 'app.program-signed' { SignedByUs $run[0].Path } 'the installed program is not signed by TwoGears EOOD' }
    Check 'app.starts-at-sign-in' { @(AppRun).Count -gt 0 } 'the app is not set to start at sign-in'
    if (-not $standIn) {
        if (Ask 'Did Windows show a warning before it installed?') { Note 'app: Windows warned before the install' } else { Note 'app: Windows did not warn' }
        if (Ask "Press Rouh's icon by the clock (perhaps behind the small arrow). Does its menu say Rouh is running?") { Pass 'app.icon-and-menu' } else { Fail 'app.icon-and-menu' 'the person did not see it' }
        Say '  Removing the app again; Windows asks for your yes once more.'
    } else { Skip 'app.icon-and-menu' 'only a person can see it' }
    Check 'app.removed' { RemoveApp } 'the app is still installed'
    Check 'app.rouh-still-up' { WaitAnswers 120 } 'Rouh stopped answering after the app was removed'
}

# --- what was here before, and putting it back ----------------------------------------------------
function ReadB64([string]$f) { if (Test-Path $f) { return [Convert]::ToBase64String([IO.File]::ReadAllBytes($f)) } return $null }
function SaveBefore($b) { New-Item -ItemType Directory -Force -Path $mine | Out-Null; [IO.File]::WriteAllText($before, ($b | ConvertTo-Json), $utf8) }

# PutBack: everything the check brought, gone, and .wslconfig as it was. Only ever called when
# before.json says there was no Rouh here when the check began. $true when nothing is left.
function PutBack {
    $b = [IO.File]::ReadAllText($before) | ConvertFrom-Json
    if ((AppEntry) -and -not (RemoveApp)) { Note "$appName is still installed. Remove it in Settings, Apps."; return $false }
    if ((Distros) -contains 'Rouh') {
        $s = State
        if ($null -ne $s -and $s.owner -eq $true) {
            $who = Look
            if ($null -eq $who -or -not $who.test) {
                Note 'The Rouh on this PC has an owner with another address than the test''s, so nothing of it was touched. Remove it yourself if you want: rouh.ps1 uninstall'
                return $false
            }
            # Wiped the ordinary way, so rouh.land hears that this Rouh is gone.
            $null = RunInstaller @('uninstall', '-Wipe', '-Yes')
        }
        elseif (($null -eq $s -or $s.owner -ne $false) -and -not (Ask 'The Rouh this check installed does not answer. Remove it, with everything in it?')) { return $false }
        $r = if ((Distros) -contains 'Rouh') { Wsl @('--unregister', 'Rouh') } else { @{ Code = 0 } }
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
if (AppEntry) { Refuse "$appName is installed on this PC, and this check installs and removes it." }
if (PortTaken) { Refuse 'another program uses port 8420, which Rouh needs.' }
$on = @(Distros -Running)
if ($on.Count -gt 0) { Refuse "another WSL Linux is running ($($on -join ', ')). Save your work in it and close it (Docker Desktop: Quit), run ""wsl --shutdown"", then this again." }
if ($others.Count -gt 0 -and ($null -eq $version -or $version -lt [version]'2.0.0')) { Refuse 'you have a Linux in an older WSL, and Rouh needs WSL 2.0. Run "wsl --update" yourself first.' }

if (-not $carryOn) {
    Write-Host ''
    Write-Host 'The Rouh for Windows check. About 45 minutes. You are needed at the start, and again after about 10 minutes, for about 9; leave the PC plugged in.' -ForegroundColor White
    Write-Host '  - installs Rouh as a person would (about 2.5 GB of downloads), checks it, then removes it'
    if (-not $Yes) { Write-Host '  - beeps when it is your turn: you set Rouh up in the browser and ask it one sum. Have an Anthropic key ready; it costs a few cents' }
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
    # Asked of the kernel itself (landlock_create_ruleset, for its version): /sys/kernel/security is not mounted in WSL.
    Check 'walls.landlock' { (InRouh 'python3 -c "import ctypes; print(\"landlock\", ctypes.CDLL(None).syscall(444, None, 0, 1))"').Out -match '^landlock [1-9]' } 'WSL''s kernel has no Landlock switched on'
    Check 'walls.worker' { (InRouh 'docker compose -p rouh -f ~/rouh/stack/stack.json exec -T worker id -u').Out -match '^[1-9]' } 'the worker does not run, or runs as root'
    Check 'timer.nightly' { (InRouh 'systemctl is-enabled rouh-update.timer').Out -match '^enabled' } 'the nightly update timer is off'

    # --- 2. the first AI reply, and 3. the app: the person's part ---------------------------------------
    if ($Yes -and -not $standIn) { Skip 'ai.first-reply' 'nobody at the PC (-Yes)'; Skip 'app' 'nobody at the PC (-Yes)' }
    else {
        $script:same = FirstReply
        if (-not $standIn -or $env:ROUH_CHECK_DOWNLOADS) { CheckApp } else { Skip 'app' 'no app for the stand-in' }
        if (-not $standIn) { Say 'Your part is done. The rest runs on its own; leave the PC on.' }
    }

    # --- 4. left alone -----------------------------------------------------------------------------
    if ($IdleMinutes -gt 0) {
        Note "Leaving it alone for $IdleMinutes minutes"
        Start-Sleep -Seconds ($IdleMinutes * 60)
        Check 'idle.still-up' { Answers } "Rouh stopped answering after $IdleMinutes idle minutes"
        SameChat 'idle'
    } else { Skip 'idle.still-up' '-IdleMinutes 0' }

    # --- 5. update and back ------------------------------------------------------------------------
    $r = RunPs1 $rouhPs1 @('update')
    Check 'update' { $r.Code -eq 0 -and (WaitAnswers 300) } "rouh.ps1 update exited $($r.Code)"
    SameChat 'update'
    if ((InRouh 'test -f ~/rouh/releases/previous.json').Code -eq 0) {
        $r = RunPs1 $rouhPs1 @('back')
        Check 'back' { $r.Code -eq 0 -and (WaitAnswers 300) } "rouh.ps1 back exited $($r.Code)"
        SameChat 'back'
    } else { Skip 'back' 'a fresh install has one release, so there is none to go back to' }

    # --- 6. sleep and wake -------------------------------------------------------------------------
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
        else { Check 'sleep.wake' { WaitAnswers 120 } 'Rouh did not answer within two minutes of waking'; SameChat 'sleep' }
    } else { Skip 'sleep.wake' 'not wanted on this PC' }

    # --- 7. Keep my data, then Bring back ----------------------------------------------------------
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
    SameChat 'keep'

    # --- 8. Wipe my data ---------------------------------------------------------------------------
    $owner = Look
    if ($owner -and $owner.owner -and -not $owner.test) { Skip 'wipe' 'this Rouh has another owner than the test, so it was left' }
    elseif (-not $KeepAfter) {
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
$clean = (& $count 'fail') -eq 0
$replied = $results['ai.first-reply'] -eq 'pass'
$doc = [ordered]@{ ok = ($clean -and $replied -and -not $standIn); nothing_failed = $clean; first_ai_reply = $replied; person = $(if ($standIn) { 'a stand-in' } elseif ($Yes) { 'nobody' } else { 'a person' }); at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'); minutes = [math]::Round(((Get-Date) - $started).TotalMinutes)
    windows = "$($facts.Caption) $($facts.BuildNumber)"; arch = $env:PROCESSOR_ARCHITECTURE; memory_gb = $memory; wsl = "$version"; results = $results }
$json = $doc | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText((Join-Path $Out 'result.json'), $json, $utf8)
$desk = [Environment]::GetFolderPath('Desktop'); if (-not $desk) { $desk = $Out }
$file = Join-Path $desk 'rouh-windows-check.txt'
Note ("{0} passed, {1} failed, {2} skipped" -f (& $count 'pass'), (& $count 'fail'), (& $count 'skipped'))
[IO.File]::WriteAllText($file, "$json`r`n`r`n" + [IO.File]::ReadAllText($log), $utf8)
Write-Host ''
Write-Host "Done. Give Rouh this file, in the chat: $file" -ForegroundColor White
if ($doc.ok) { Write-Host 'PASSED, from an empty PC to a real AI reply.' -ForegroundColor Green; exit 0 }
if ($clean -and ($Yes -or $standIn)) { exit 0 }     # as far as it goes without a person; ok stays false in the file
Write-Host $(if ($clean) { 'NOT PASSED: there was no first AI reply.' } else { 'NOT PASSED. What failed is in the file.' }) -ForegroundColor Yellow
exit 1
