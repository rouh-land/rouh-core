# Rouh for Windows as anybody gets it: from rouh.land's public address, on GitHub's Windows machine, with nobody there
# (task 186, step 186-13; .github/workflows/windows-release-check.yml). It only runs where CI=true: it removes WSL first.
#
#   -What clean    WSL taken off as on a new computer; the download, its signature, the install; the app by itself
#                  switches WSL on and takes Rouh to its setup page; then all of it removed
#   -What update   the version before the newest, installed; it offers the newest, "Install" is pressed, and the same
#                  Rouh answers afterwards. Passes at once while there is no version before
#   -What install  the download, its signature, the install, the app running, removed (Arm, which has no WSL2 at GitHub)
#
# result.json in -Out: ok, failed_step, said, version, seconds. Screenshots beside it, for a person.
param([ValidateSet('clean', 'update', 'install')][string]$What = 'clean', [string]$Out = 'D:\app-check', [int]$SetupMinutes = 35)
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
if ($env:CI -ne 'true') { Write-Host 'This removes WSL from the computer it runs on, so it only runs at GitHub.'; exit 2 }
New-Item -ItemType Directory -Force $Out | Out-Null
$env:WSL_UTF8 = '1'
$site = 'https://rouh.land'
$agent = 'Mozilla/5.0 (compatible; RouhInstallTestBot/1.0; +https://rouh.land/)'   # rouh.land leaves it out of its counts
$began = Get-Date; $script:step = 'start'; $script:shot = 0; $script:tick = 0; $script:asked = $false; $script:stray = ''
$result = [ordered]@{ what = $What; ok = $false; failed_step = ''; said = ''; version = ''; arch = $env:PROCESSOR_ARCHITECTURE; seconds = 0; setup_seconds = 0 }

function Say([string]$t) { $l = "$(Get-Date -Format HH:mm:ss) $t"; Write-Host $l; Add-Content "$Out\app.log" $l }
function Step([string]$t) { $script:step = $t; Say "== $t" }
function Need($ok, [string]$why) { if (-not $ok) { throw $why } }
function Shot([string]$name) {
    try {
        Add-Type -AssemblyName System.Drawing, System.Windows.Forms
        $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $m = New-Object Drawing.Bitmap $b.Width, $b.Height
        [Drawing.Graphics]::FromImage($m).CopyFromScreen($b.Location, [Drawing.Point]::Empty, $b.Size)
        $script:shot++; $m.Save(('{0}\{1:00}-{2}.png' -f $Out, $script:shot, $name))
    } catch { Say "no screenshot: $($_.Exception.Message)" }
}
function Wait([int]$seconds, [scriptblock]$test) {
    $till = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $till) { try { if (& $test) { return $true } } catch { $null = $_ }; Start-Sleep 5 }
    return $false
}
function Entry {
    @(Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
        Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -eq 'Rouh for Windows' })[0]
}
function App { @(Get-Process -Name 'rouh-windows', 'Rouh for Windows' -ErrorAction SilentlyContinue) }
function Signed([string]$file) {
    $g = Get-AuthenticodeSignature -LiteralPath $file
    Say "signature: $($g.Status), $($g.SignerCertificate.Subject), by $($g.SignerCertificate.Issuer)"
    $g.Status -eq 'Valid' -and $null -ne $g.TimeStamperCertificate -and $g.SignerCertificate.Subject -match 'O=TwoGears EOOD' -and $g.SignerCertificate.Issuer -match 'O=Microsoft Corporation'
}
function Fetch([string]$address) {
    $to = "$Out\get\$([guid]::NewGuid().ToString('N').Substring(0, 6)).msi"; New-Item -ItemType Directory -Force "$Out\get" | Out-Null
    & curl.exe -fsSL --retry 3 --max-time 300 -A $agent -o $to $address
    Need ($LASTEXITCODE -eq 0) "the download of $address stopped (curl said $LASTEXITCODE)"
    Say "$address -> $((Get-Item $to).Length) bytes, SHA-256 $((Get-FileHash $to).Hash.ToLower())"
    return $to
}
function Install([string]$msi) {
    $p = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart', '/l*v', "`"$Out\msi.log`"" -Wait -PassThru
    Need ($p.ExitCode -eq 0) "Windows' installer said $($p.ExitCode)"
    $e = Entry; Need $e 'the app is not among the installed apps'
    Say "installed: $($e.DisplayName) $($e.DisplayVersion), $($e.Publisher)"
    return $e.DisplayVersion
}
function StartApp {
    $exe = @(Get-ChildItem "$env:ProgramFiles\Rouh for Windows" -Filter *.exe)[0].FullName
    Need (Signed $exe) 'the installed program is not signed by TwoGears EOOD'
    Start-Process $exe
    Need (Wait 60 { (App).Count -gt 0 }) 'the app did not start'
}
function Page { try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 http://127.0.0.1:8420/healthz).StatusCode -eq 200 } catch { $false } }
# What a program writes as an error would stop Windows PowerShell here, even sent to nowhere.
function Wsl([string[]]$words) { $ErrorActionPreference = 'Continue'; @(& wsl.exe @words 2>$null) }
function RouhState { $l = @(Wsl '-d', 'Rouh', '-u', 'rouh', '--cd', '~', '--', '/usr/local/bin/rouh-wsl', 'state' | Where-Object { $_ -match '^\s*\{' })[-1]; if ($l) { $l | ConvertFrom-Json } }
function Installing { Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'rouh\.ps1' -and $_.CommandLine -match 'install' } }
# Before the person has said yes, nothing of WSL's own may stand on the screen (its "press any key" window).
function StrayWindow {
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
    $all = [Windows.Automation.AutomationElement]::RootElement.FindAll([Windows.Automation.TreeScope]::Children, [Windows.Automation.Condition]::TrueCondition)
    $names = @($all | ForEach-Object { $_.Current.Name } | Where-Object { $_ -match 'wsl\.exe' })
    if ($names) { $script:stray = $names -join ', ' }
}
# The setup is over when the app says so: its window has gone and the page answers in Windows.
function SetUp {
    $t = Get-Date; $n = 0
    $done = Wait (60 * $SetupMinutes) {
        if (-not $script:asked) { StrayWindow; $script:asked = Press 'Set up Rouh on this computer?' 'Set up Rouh'; if ($script:asked) { Say 'pressed Set up Rouh' } }
        if (($script:tick++) % 24 -eq 0) { Shot 'setting-up'; Say "  the page: $(Page); at work: $(@(Installing).Count)" }
        (App).Count -gt 0 -and (Page) -and @(Installing).Count -eq 0
    }
    Shot 'after-setup'
    Need $done "Rouh's setup page did not answer within $SetupMinutes minutes"
    Need (-not $script:stray) "a window of WSL's own opened by itself: $($script:stray)"
    $result.setup_seconds = [int]((Get-Date) - $t).TotalSeconds
    $s = RouhState; Say "Rouh: $($s | ConvertTo-Json -Compress -Depth 4)"
    Need ($s.running -and $s.owner -eq $false) 'Rouh is not running and waiting for its owner'
    $link = @(Wsl '-d', 'Rouh', '-u', 'rouh', '--cd', '~', '--', '/usr/local/bin/rouh-wsl', 'link' | Where-Object { $_ -match 'http://127\.0\.0\.1:8420/\S+' })[-1]
    $page = Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 ([regex]::Match("$link", 'http://\S+').Value)
    Need ($page.StatusCode -eq 200) 'the setup page did not open from its one-time address'
    Say "the setup page answers after $($result.setup_seconds) seconds"
}
function RemoveAll {
    App | Stop-Process -Force -ErrorAction SilentlyContinue
    $ps1 = Join-Path $env:LOCALAPPDATA 'Rouh\rouh.ps1'
    if (Test-Path $ps1) { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps1 uninstall -Wipe -Yes | ForEach-Object { Say "  $_" } }
    $e = Entry
    $p = Start-Process msiexec.exe -ArgumentList '/x', $e.PSChildName, '/qn', '/norestart' -Wait -PassThru
    Need ($p.ExitCode -eq 0 -and -not (Entry)) "the app is still installed (Windows' installer said $($p.ExitCode))"
    Need (-not ((Wsl '--list', '--quiet') -contains 'Rouh')) "Rouh's Linux is still there"
}
# A button in the app's own dialog, pressed: by its window's own click, wherever another window lies over it, and with
# Enter (the first button is the default one) when it has no window of its own.
function Press([string]$title, [string]$button) {
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
    if (-not ('Rouh.Win' -as [type])) {
        Add-Type -Namespace Rouh -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr w, uint m, IntPtr a, IntPtr b); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr w);'
    }
    $A = [Windows.Automation.AutomationElement]; $S = [Windows.Automation.TreeScope]
    $w = $A::RootElement.FindFirst($S::Children, (New-Object Windows.Automation.PropertyCondition $A::NameProperty, $title))
    if (-not $w) { return $false }
    $b = $w.FindFirst($S::Descendants, (New-Object Windows.Automation.PropertyCondition $A::NameProperty, $button))
    if (-not $b) { return $false }
    $h = [IntPtr]$b.Current.NativeWindowHandle; $over = [IntPtr]$w.Current.NativeWindowHandle
    foreach ($e in $w.FindAll($S::Descendants, [Windows.Automation.Condition]::TrueCondition)) { Say "  in the dialog: $($e.Current.Name -replace '\s+', ' ')" }
    $null = [Rouh.Win]::SetForegroundWindow($over); Start-Sleep 1; Shot 'dialog'
    if ($h -ne [IntPtr]::Zero) { $null = [Rouh.Win]::PostMessage($h, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero) }
    else { [Windows.Forms.SendKeys]::SendWait('{ENTER}') }
    Start-Sleep 3
    $gone = $null -eq $A::RootElement.FindFirst($S::Children, (New-Object Windows.Automation.PropertyCondition $A::NameProperty, $title))
    if (-not $gone -and $h -ne [IntPtr]::Zero) { $null = [Rouh.Win]::SetForegroundWindow($over); [Windows.Forms.SendKeys]::SendWait('{ENTER}'); Start-Sleep 3
        $gone = $null -eq $A::RootElement.FindFirst($S::Children, (New-Object Windows.Automation.PropertyCondition $A::NameProperty, $title)) }
    Say "  pressed $button, the dialog $(if ($gone) { 'closed' } else { 'is still there' })"
    return $gone
}

try {
    Step 'what rouh.land offers'
    $r = Invoke-WebRequest -UseBasicParsing -UserAgent $agent "$site/windows/app/latest.json"
    $new = ($r.Content | ConvertFrom-Json).version; $before = "$($r.Headers['X-Rouh-Before'])"
    $result.version = $new; Say "newest $new, before it: $(if ($before) { $before } else { 'none' })"
    $arm = $env:PROCESSOR_ARCHITECTURE -eq 'ARM64'
    if ($What -eq 'update' -and -not $before) { $result.said = 'no version before to update from'; $result.ok = $true }
    else {
        if ($What -eq 'clean') {
            Step 'WSL taken off, as on a new computer'
            $null = Wsl '--uninstall'
            Get-AppxPackage -AllUsers *SubsystemForLinux* | Remove-AppxPackage -AllUsers -ErrorAction SilentlyContinue
            # Windows answers the removal with a window of its own that offers WSL again; closed, so a later one is the app's.
            Start-Sleep 8; Get-Process wsl -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2
            StrayWindow; Need (-not $script:stray) 'the window Windows opened at the removal would not close'
            Need (-not (Test-Path 'C:\Program Files\WSL\wsl.exe')) 'WSL is still there'
        }
        Step 'the download'
        $from = if ($What -eq 'update') { "$site/windows/download/Rouh-for-Windows-$before-x64.msi" } elseif ($arm) { "$site/windows/download/arm" } else { "$site/windows/download/latest" }
        $msi = Fetch $from
        Step 'its signature'
        Need (Signed $msi) 'the download is not signed by TwoGears EOOD through Microsoft, with a timestamp'
        Step 'the install'
        $v = Install $msi
        Need ($v -eq $(if ($What -eq 'update') { $before } else { $new })) "it installed $v"
        Step 'the app starts'
        StartApp
        if ($What -eq 'install') { Start-Sleep 20; Need ((App).Count -gt 0) 'the app did not stay up'; Shot 'running' }
        else { Step 'the setup page, by itself'; SetUp }
        if ($What -eq 'update') {
            Step 'the offer of the newer version'
            Need (Wait 300 { Press 'A newer Rouh for Windows is ready' 'Install' }) 'the app did not offer the newer version'
            Step 'the newer version, installed by the app'
            $ok = Wait 300 { (Entry).DisplayVersion -eq $new }
            Shot 'updated'; Need $ok "it is still $((Entry).DisplayVersion)"
            Need (Wait 120 { (App).Count -gt 0 }) 'the newer version did not start'
            Need (Wait 180 { Page }) 'Rouh stopped answering after the update'
            Need (Signed (App)[0].Path) 'the newer program is not signed by TwoGears EOOD'
        }
        Step 'removed again'
        RemoveAll
        $result.ok = $true
    }
} catch {
    $result.failed_step = $script:step; $result.said = "$($_.Exception.Message)"; Say "FAILED at $($script:step): $($_.Exception.Message)"; Shot 'failed'
}
$result.seconds = [int]((Get-Date) - $began).TotalSeconds
[IO.File]::WriteAllText("$Out\result.json", ($result | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
Say ($result | ConvertTo-Json -Compress)
if (-not $result.ok) { exit 1 }
exit 0
