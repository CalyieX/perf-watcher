# perf-watcher: stop it now and remove it from Windows startup.
# Usage: powershell -ExecutionPolicy Bypass -File uninstall.ps1
# The logs in %LOCALAPPDATA%\perf-watcher stay.
$ErrorActionPreference = 'Stop'

function Test-Running {
    try { [System.Threading.Mutex]::OpenExisting('Local\perf-watcher-running').Dispose(); $true } catch { $false }
}

Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'perf-watcher' -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Startup')) 'perf-watcher.lnk') -ErrorAction SilentlyContinue
$was = Test-Running
try {
    $e = [System.Threading.EventWaitHandle]::OpenExisting('Local\perf-watcher-stop')
    $e.Set() | Out-Null
    $e.Dispose()
} catch {}
for ($i = 0; $i -lt 25 -and (Test-Running); $i++) { Start-Sleep -Milliseconds 200 }

if (Test-Running) { Write-Warning 'Removed from startup, but it is still running. End pythonw.exe in Task Manager.' }
elseif ($was) { 'perf-watcher stopped and removed from startup.' }
else { 'perf-watcher was not running; removed from startup.' }
