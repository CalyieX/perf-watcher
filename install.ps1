# perf-watcher: start with Windows (current user, no admin) and start it now, hidden.
# Usage: powershell -ExecutionPolicy Bypass -File install.ps1 [perf_watcher.py options, e.g. --cpu 95]
# Running it again replaces a running copy (new options take effect at once).
param([Parameter(ValueFromRemainingArguments = $true)] [string[]] $Options)
$ErrorActionPreference = 'Stop'

$script = Join-Path $PSScriptRoot 'perf_watcher.py'

# find Python 3.9+
$python = $null
foreach ($cmd in @('py -3', 'python')) {
    try {
        $out = & ([scriptblock]::Create("$cmd -c `"import sys; print(sys.version_info >= (3, 9)); print(sys.executable)`"")) 2>$null
        if ($LASTEXITCODE -eq 0 -and $out -and $out[0] -eq 'True') { $python = $out[1].Trim(); break }
    } catch {}
}
if (-not $python) { throw 'Python 3.9 or newer not found. Install it from https://www.python.org/downloads/ and run again.' }
if ($python -match 'WindowsApps') {
    Write-Warning 'Microsoft Store Python found. It works, but Windows keeps its files in a private folder (%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.*\LocalCache\Local\perf-watcher); python.org Python is recommended.'
}
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "pythonw.exe not found next to $python" }

function Test-Running {
    try { [System.Threading.Mutex]::OpenExisting('Local\perf-watcher-running').Dispose(); $true } catch { $false }
}

# stop a running copy and wait until it is gone
try {
    $e = [System.Threading.EventWaitHandle]::OpenExisting('Local\perf-watcher-stop')
    $e.Set() | Out-Null
    $e.Dispose()   # an open handle would keep the set event alive for the next copy
} catch {}
for ($i = 0; $i -lt 50 -and (Test-Running); $i++) { Start-Sleep -Milliseconds 200 }
if (Test-Running) { throw 'The running perf-watcher did not stop. Close it in Task Manager (pythonw.exe) and try again.' }

$extra = (@($Options) | Where-Object { $_ } | ForEach-Object { "`"$_`"" }) -join ' '
$command = "`"$pythonw`" `"$script`" $extra".Trim()

# check the options before installing
$argList = @($script) + (@($Options) | Where-Object { $_ }) + @('--where')
& $python @argList | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Invalid options, nothing installed. See: python perf_watcher.py --help' }

# start detached, so it keeps running after this window closes
try {
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $command }
    if ($r.ReturnValue -ne 0) { throw "Win32_Process.Create = $($r.ReturnValue)" }
} catch {
    Start-Process -FilePath $pythonw -ArgumentList (@("`"$script`"") + (@($Options) | Where-Object { $_ }))
}
for ($i = 0; $i -lt 25 -and -not (Test-Running); $i++) { Start-Sleep -Milliseconds 200 }
Start-Sleep -Seconds 3   # it must still be running after its first checks
if (-not (Test-Running)) { throw 'perf-watcher did not start or stopped again. Try: python perf_watcher.py --once' }

# start with Windows: a shortcut in the Startup folder (Task Manager lists it as "perf-watcher";
# a Run value for pythonw.exe would only show as "Python"). An old Run value goes, so it never starts twice.
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'perf-watcher' -ErrorAction SilentlyContinue
$startup = [Environment]::GetFolderPath('Startup')
$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $startup 'perf-watcher.lnk'))
$lnk.TargetPath = $pythonw
$lnk.Arguments = "`"$script`" $extra".Trim()
$lnk.WorkingDirectory = Split-Path $pythonw
$lnk.Description = 'perf-watcher'
$lnk.Save()
# Windows 11 puts a new tray icon into the overflow (^); show ours on the taskbar (best effort, the user can change it)
$nis = 'HKCU:\Control Panel\NotifyIconSettings'
if (Test-Path $nis) {
    Get-ChildItem $nis -ErrorAction SilentlyContinue | ForEach-Object {
        $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
        if ($p.InitialTooltip -like 'perf-watcher*' -and $p.ExecutablePath -like '*pythonw.exe' -and $null -eq $p.IsPromoted) {
            Set-ItemProperty $_.PSPath -Name IsPromoted -Value 1 -Type DWord -ErrorAction SilentlyContinue
        }
    }
}

"perf-watcher installed and running. It starts with Windows from: $PSScriptRoot"
"Tray: right-click the green dot for status, options and quit."
"Data: $(& $python "$script" --where)"
