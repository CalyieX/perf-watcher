# Proof on a CI runner (never on a PC in use: it opens Task Manager and Settings): after a default install, perf-watcher is
# listed under its own name in Task Manager > Startup apps and in Settings > Apps > Startup, and its tray icon is left in
# the overflow (no IsPromoted). Writes screenshots and the UI text it read to <out>. Usage: proof-startup.ps1 <setup.exe> <out>
param([Parameter(Mandatory)] [string] $Setup, [Parameter(Mandatory)] [string] $Out)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Out | Out-Null
Add-Type -AssemblyName System.Drawing, System.Windows.Forms, UIAutomationClient, UIAutomationTypes

function Save-Screen($name) {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $bmp.Save((Join-Path $Out "$name.png"), [System.Drawing.Imaging.ImageFormat]::Png)
}

# every name the UI shows in the windows of these processes (UI Automation, so it is the text a user sees)
function Get-UiNames([string[]] $processNames) {
    $ids = @(Get-Process -Name $processNames -ErrorAction SilentlyContinue | ForEach-Object Id)
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $names = @()
    foreach ($w in $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)) {
        if ($ids -notcontains $w.Current.ProcessId) { continue }
        foreach ($e in $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)) {
            if ($e.Current.Name) { $names += $e.Current.Name }
        }
    }
    $names
}

$p = Start-Process $Setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/MERGETASKS=autostart' -PassThru
$p.WaitForExit()
if ($p.ExitCode -ne 0) { throw "setup exit code $($p.ExitCode)" }
Start-Sleep -Seconds 8

$result = [ordered]@{}
# Task Manager, Startup apps page
Start-Process taskmgr.exe -ArgumentList '/0', '/startup'
Start-Sleep -Seconds 10
$tm = Get-UiNames @('Taskmgr')
$tm | Set-Content -Encoding utf8 (Join-Path $Out 'taskmanager.txt')
Save-Screen 'taskmanager'
$result.TaskManager = @($tm | Where-Object { $_ -match 'perf-watcher|^Python' } | Select-Object -Unique)
Get-Process Taskmgr -ErrorAction SilentlyContinue | Stop-Process -Force

# Settings > Apps > Startup
Start-Process 'ms-settings:startupapps'
Start-Sleep -Seconds 12
$st = Get-UiNames @('SystemSettings', 'ApplicationFrameHost')
$st | Set-Content -Encoding utf8 (Join-Path $Out 'settings.txt')
Save-Screen 'settings'
$result.Settings = @($st | Where-Object { $_ -match 'perf-watcher|^Python' } | Select-Object -Unique)
Get-Process SystemSettings -ErrorAction SilentlyContinue | Stop-Process -Force

# tray icon entry: our exe, no IsPromoted (Windows keeps it in the overflow)
$app = Join-Path $env:LOCALAPPDATA 'Programs\perf-watcher\perf-watcher.exe'
$result.TrayEntry = @(Get-ChildItem 'HKCU:\Control Panel\NotifyIconSettings' -ErrorAction SilentlyContinue | ForEach-Object { Get-ItemProperty $_.PSPath } |
    Where-Object { $_.ExecutablePath -eq $app } | ForEach-Object { "ExecutablePath=$($_.ExecutablePath) InitialTooltip=$($_.InitialTooltip) IsPromoted=$($_.IsPromoted)" })
$result.StartupCommand = @(Get-CimInstance Win32_StartupCommand | Where-Object Command -like '*perf_watcher*' | ForEach-Object { "$($_.Caption) | $($_.Location) | $($_.Command)" })

# the tray menu with Options open, for the README (best effort: never fails the proof). Opened by the message the tray
# icon sends on a right-click; the arrow keys are posted to the tray window's thread, whose menu loop reads them.
try {
    Add-Type -Namespace PW -Name U -MemberDefinition @'
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowW(string cls, string name);
[DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h, uint m, IntPtr w, IntPtr l);
'@
    $h = [PW.U]::FindWindowW('PerfWatcherTray', $null)
    [PW.U]::PostMessageW($h, 0x414, [IntPtr]::Zero, [IntPtr]0x205) | Out-Null   # WM_APP_TRAY, WM_RBUTTONUP
    Start-Sleep -Seconds 2
    foreach ($vk in 0x28, 0x28, 0x27) {                                              # down, down, right: Options open
        [PW.U]::PostMessageW($h, 0x100, [IntPtr]$vk, [IntPtr]::Zero) | Out-Null
        Start-Sleep -Milliseconds 400
    }
    Start-Sleep -Seconds 1
    Save-Screen 'tray-menu'
    foreach ($i in 1, 2) { [PW.U]::PostMessageW($h, 0x100, [IntPtr]0x1B, [IntPtr]::Zero) | Out-Null }
} catch { "tray screenshot: $_" }

$result | ConvertTo-Json | Tee-Object (Join-Path $Out 'result.json')
if (-not ($result.TaskManager -contains 'perf-watcher')) { throw 'Task Manager does not list "perf-watcher"' }
if (-not ($result.Settings -contains 'perf-watcher')) { throw 'Settings does not list "perf-watcher"' }
if ($result.TrayEntry -match 'IsPromoted=1') { throw 'the tray icon was pinned to the taskbar' }
'startup entries named perf-watcher, icon in the overflow: OK'
