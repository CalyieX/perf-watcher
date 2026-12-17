# End-to-end test of the Setup.exe on a clean Windows (CI: windows-latest). Usage: setup\test-setup.ps1 <setup.exe> <python.exe>
# <python.exe> is a separately installed Python, used only to play an old install.ps1 copy; the setup itself must run without it.
# It installs, upgrades and uninstalls for the current user: never run it on a PC whose perf-watcher you want to keep.
param([Parameter(Mandatory)] [string] $Setup, [Parameter(Mandatory)] [string] $OldPython)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot
$app = Join-Path $env:LOCALAPPDATA 'Programs\perf-watcher'
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'perf-watcher.lnk'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Diagnose PC now.lnk'
$watchmenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Start perf-watcher monitor.lnk'
$shell = New-Object -ComObject WScript.Shell
$step = 0

function Test-Running { try { [System.Threading.Mutex]::OpenExisting('Local\perf-watcher-running').Dispose(); $true } catch { $false } }
function Wait-Running { for ($i = 0; $i -lt 50 -and -not (Test-Running); $i++) { Start-Sleep -Milliseconds 200 }; Start-Sleep -Seconds 3 }
function Get-Watchers { @(Get-CimInstance Win32_Process -Filter "Name='perf-watcher.exe' OR Name='pythonw.exe' OR Name='python.exe'" | Where-Object { $_.CommandLine -like '*perf_watcher.py*' }) }
function Check($ok, $what) { if (-not $ok) { throw "step ${script:step}: $what" } }

function Install([string[]] $extra = @()) {
    $script:step++
    $p = Start-Process $Setup -ArgumentList (@('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$repo\dist\install-$script:step.log") + $extra) -PassThru
    $p.WaitForExit()   # not -Wait: that would also wait for the watcher the setup starts
    Check ($p.ExitCode -eq 0) "setup exit code $($p.ExitCode)"
    Check (Test-Path $menu) 'diagnosis shortcut missing'
    Check (Test-Path $watchmenu) 'watcher shortcut missing'
    Check (-not (Get-ItemProperty $run -Name 'perf-watcher' -ErrorAction SilentlyContinue)) 'old Run value left behind'
}

function Show-Notice { Start-Process (Join-Path $app 'pythonw.exe') -ArgumentList "`"$app\overlay.py`"", '"test"', '"holds pythonw.exe"', '15' }

function Uninstall {
    $script:step++
    $u = Start-Process (Join-Path $app 'unins000.exe') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -PassThru
    $u.WaitForExit()
    for ($i = 0; $i -lt 60 -and (Test-Path $app); $i++) { Start-Sleep -Seconds 1 }   # it goes on in a copy of itself
    Check (-not (Test-Running)) 'still running after uninstall'
    if (Test-Path $app) { Get-ChildItem $app -Recurse | ForEach-Object FullName; Check $false 'program folder left behind' }
    Check (-not (Test-Path $lnk)) 'Startup shortcut left behind'
    Check (-not (Test-Path $menu)) 'Start menu shortcut left behind'
}

# 1. an old install.ps1 copy runs from the repo, with its shortcut and a Run value of a version before 1.1;
#    the first install with autostart unticked stops it and takes its shortcut and Run value away
if (-not (Test-Path $run)) { New-Item $run | Out-Null }   # a fresh runner may not have the key yet
New-ItemProperty $run -Name 'perf-watcher' -Value 'old' -Force | Out-Null
$old = $shell.CreateShortcut($lnk); $old.TargetPath = $OldPython; $old.Arguments = "`"$repo\perf_watcher.py`""; $old.Save()
Start-Process $OldPython -ArgumentList "`"$repo\perf_watcher.py`"", '--no-overlay' -WindowStyle Hidden
Wait-Running
Check (Test-Running) 'the old copy did not start'
Install @('/MERGETASKS=!autostart')
Start-Sleep -Seconds 3
Check (-not (Test-Running)) 'old watcher still running with autostart disabled'
Check (-not (Test-Path $lnk)) 'autostart unticked, but the old Startup shortcut is still there'
'1 upgrade over a running install.ps1 copy, autostart unticked: OK'

# 2. uninstall while an on-screen notice runs on the bundled pythonw.exe
Show-Notice
Uninstall
'2 uninstall during a notice: OK'

# 3. fresh install with monitoring explicitly enabled; the Start menu entry of 1.1.3 is removed
$oldmenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'perf-watcher.lnk'
Set-Content $oldmenu 'old'
Install @('/MERGETASKS=autostart')
Check (-not (Test-Path $oldmenu)) 'the old Start menu entry is still there'
Wait-Running
Check (Test-Running) 'watcher did not start with autostart enabled'
Check (@(Get-Watchers).Count -eq 1) 'expected exactly one watcher'
Check (Test-Path $lnk) 'Startup shortcut missing'
Check ($shell.CreateShortcut($lnk).TargetPath -eq (Join-Path $app 'perf-watcher.exe')) 'Startup shortcut points elsewhere'
& (Join-Path $app 'python.exe') (Join-Path $app 'perf_watcher.py') --version
$env:PW_APP = $app
& (Join-Path $app 'python.exe') -c "import os, sys; sys.path.insert(0, os.environ['PW_APP']); import tray; sys.exit(0 if tray.autostart_get() else 1)"
Check ($LASTEXITCODE -eq 0) 'the tray does not see the shortcut'
'3 fresh install: OK'

# 4. the user switched autostart off and started monitoring with manual options.
# An update during a notice must restart this process with its own options.
Remove-Item $lnk
& (Join-Path $app 'python.exe') (Join-Path $app 'perf_watcher.py') --stop
for ($i = 0; $i -lt 50 -and (Test-Running); $i++) { Start-Sleep -Milliseconds 200 }
Check (-not (Test-Running)) 'watcher did not stop for manual restart'
Start-Process (Join-Path $app 'perf-watcher.exe') -ArgumentList "`"$app\perf_watcher.py`"", '--cpu', '92', '--no-overlay'
Wait-Running
$before = @(Get-Watchers)
Check ($before.Count -eq 1 -and $before[0].CommandLine -match '--cpu 92 --no-overlay') 'manual watcher options missing before update'
Show-Notice
Install
Wait-Running
Check (Test-Running) 'running watcher was not restarted by update'
$after = @(Get-Watchers)
Check ($after.Count -eq 1 -and $after[0].ProcessId -ne $before[0].ProcessId) 'update did not replace the watcher process'
Check ($after[0].CommandLine -match '--cpu 92 --no-overlay') 'update lost the running watcher options'
Check (-not (Test-Path $lnk)) 'the update made the Startup shortcut again'
'4 update keeps autostart off: OK'

# 5. an update keeps the shortcut's own options
$env:PW_APP = $app   # (through the environment: Windows PowerShell mangles quotes inside native arguments)
& (Join-Path $app 'python.exe') -c "import os, sys; a = os.environ['PW_APP']; sys.path.insert(0, a); import tray; tray.autostart_set(True, tray.autostart_command(os.path.join(a, 'perf_watcher.py'), ['--cpu', '95']))"
Check ($LASTEXITCODE -eq 0) 'the tray could not make the shortcut'
Install
Check ($shell.CreateShortcut($lnk).Arguments -match '--cpu"?\s+"?95') 'the update overwrote the shortcut options'
Wait-Running
$after = @(Get-Watchers)
Check ($after.Count -eq 1 -and $after[0].CommandLine -match '--cpu 92 --no-overlay') 'the update used shortcut options instead of running options'
'5 update keeps the shortcut: OK'

Uninstall
'6 uninstall: OK'

# 7. the watcher is still starting (slow, loaded PC): it holds its mutex, but creates the stop event only 16 s later.
#    The setup has to keep asking it to stop instead of giving up.
$slow = @'
$m = New-Object Threading.Mutex($false, 'Local\perf-watcher-running')
Start-Sleep -Seconds 16
$e = New-Object Threading.EventWaitHandle($false, [Threading.EventResetMode]::ManualReset, 'Local\perf-watcher-stop')
$null = $e.Reset()      # like the watcher at start
$null = $e.WaitOne(90000)
'@
$fake = Start-Process powershell -ArgumentList '-NoProfile', '-EncodedCommand', ([Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($slow))) -WindowStyle Hidden -PassThru
for ($i = 0; $i -lt 100 -and -not (Test-Running); $i++) { Start-Sleep -Milliseconds 100 }
Check (Test-Running) 'the slow stand-in did not start'
Install
Check ($fake.WaitForExit(10000)) 'the slow watcher was not stopped'
'7 setup waits for a watcher that is still starting: OK'

Uninstall
'8 uninstall: OK'
