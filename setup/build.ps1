# Builds dist\perf-watcher-setup-<version>.exe: perf-watcher with its own Python (the official embeddable package from
# python.org, checked against its SHA256), so the setup works on a Windows without Python.
# Needs: Inno Setup 6 (ISCC.exe) and any Python 3.9+ to draw the icon. Usage: powershell -ExecutionPolicy Bypass -File setup\build.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$build = Join-Path $root 'build'
$dist = Join-Path $root 'dist'

# the bundled Python: python.org's embeddable zip (amd64). Its SHA256 is the one python.org lists for the file.
$pyVersion = '3.14.11'
$pyZipName = "python-$pyVersion-embed-amd64.zip"
$pySha256 = '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'

$version = (Select-String -Path (Join-Path $root 'perf_watcher.py') -Pattern '^__version__ = "([^"]+)"').Matches[0].Groups[1].Value
if (-not $version) { throw '__version__ not found in perf_watcher.py' }

New-Item -ItemType Directory -Force $build, $dist | Out-Null
$zip = Join-Path $build $pyZipName
if (-not (Test-Path $zip)) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest "https://www.python.org/ftp/python/$pyVersion/$pyZipName" -OutFile $zip -UseBasicParsing
}
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
if ($hash -ne $pySha256) { throw "$pyZipName has SHA256 $hash, expected $pySha256" }

$py = Join-Path $build 'python'
if (Test-Path $py) { Remove-Item $py -Recurse -Force }   # build output only, made again from the checked zip
Expand-Archive $zip $py
if (-not (Test-Path (Join-Path $py 'pythonw.exe'))) { throw 'pythonw.exe missing in the embeddable package' }

# the icon: the tray's green dot
$hostPy = $null
foreach ($cmd in @('py', 'python')) { if (Get-Command $cmd -ErrorAction SilentlyContinue) { $hostPy = $cmd; break } }
if (-not $hostPy) { $hostPy = Join-Path $py 'python.exe' }   # the bundled one can draw it too (make_icon.py puts the repo on sys.path)
& $hostPy (Join-Path $PSScriptRoot 'make_icon.py') (Join-Path $build 'perf-watcher.ico')
if ($LASTEXITCODE -ne 0) { throw 'make_icon.py failed' }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 (ISCC.exe) not found' }
& $iscc /Q "/DAppVersion=$version" "/DPyVersion=$pyVersion" (Join-Path $PSScriptRoot 'perf-watcher.iss')
if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }

$exe = Join-Path $dist "perf-watcher-setup-$version.exe"
$sha = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
"$sha  perf-watcher-setup-$version.exe" | Set-Content -Encoding ascii "$exe.sha256"
"$exe"
"SHA256 $sha"
