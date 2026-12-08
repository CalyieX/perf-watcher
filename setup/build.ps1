# Builds dist\perf-watcher-setup-<version>.exe: perf-watcher with its own Python (the official embeddable package from
# python.org, checked against its SHA256), so the setup works on a Windows without Python.
# Needs: Inno Setup 6 (ISCC.exe), nothing else. Usage: powershell -ExecutionPolicy Bypass -File setup\build.ps1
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

# the icon: the tray's green dot, drawn by the bundled Python itself (make_icon.py puts the repo on sys.path)
& (Join-Path $py 'python.exe') (Join-Path $PSScriptRoot 'make_icon.py') (Join-Path $build 'perf-watcher.ico')
if ($LASTEXITCODE -ne 0) { throw 'make_icon.py failed' }

# perf-watcher.exe: a copy of pythonw.exe with its own name, version strings and icon. Task Manager and Settings > Apps >
# Startup name a startup entry after the program's version strings, so a shortcut to pythonw.exe shows as "pythonw" /
# "Python"; this one shows as "perf-watcher" (and so does its process). Strings and icon are set with rcedit (Electron's
# resource editor, MIT, pinned by SHA256); the python.org signature it would break is taken out first.
$rceditSha256 = '3e7801db1a5edbec91b49a24a094aad776cb4515488ea5a4ca2289c400eade2a'
$rcedit = Join-Path $build 'rcedit\rcedit-x64.exe'
if (-not (Test-Path $rcedit)) {
    New-Item -ItemType Directory -Force (Split-Path $rcedit) | Out-Null
    Invoke-WebRequest 'https://github.com/electron/rcedit/releases/download/v2.0.0/rcedit-x64.exe' -OutFile $rcedit -UseBasicParsing
}
$hash = (Get-FileHash $rcedit -Algorithm SHA256).Hash.ToLower()
if ($hash -ne $rceditSha256) { throw "rcedit-x64.exe has SHA256 $hash, expected $rceditSha256" }
$exe = Join-Path $py 'perf-watcher.exe'
Copy-Item (Join-Path $py 'pythonw.exe') $exe
& (Join-Path $py 'python.exe') (Join-Path $PSScriptRoot 'strip_signature.py') $exe
if ($LASTEXITCODE -ne 0) { throw 'strip_signature.py failed' }
& $rcedit $exe --set-icon (Join-Path $build 'perf-watcher.ico') --set-file-version $version --set-product-version $version `
    --set-version-string FileDescription 'perf-watcher' --set-version-string ProductName 'perf-watcher' `
    --set-version-string CompanyName 'CalyieX' --set-version-string InternalName 'perf-watcher' `
    --set-version-string OriginalFilename 'perf-watcher.exe' --set-version-string LegalCopyright 'MIT License, CalyieX; Python: PSF License'
if ($LASTEXITCODE -ne 0) { throw 'rcedit failed' }
if ((Get-Item $exe).VersionInfo.FileDescription -ne 'perf-watcher') { throw 'perf-watcher.exe has no FileDescription' }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 (ISCC.exe) not found' }
& $iscc /Q "/DAppVersion=$version" (Join-Path $PSScriptRoot 'perf-watcher.iss')
if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }

$out = Join-Path $dist "perf-watcher-setup-$version.exe"
$sha = (Get-FileHash $out -Algorithm SHA256).Hash.ToLower()
"$sha  perf-watcher-setup-$version.exe" | Set-Content -Encoding ascii "$out.sha256"
"$out"
"SHA256 $sha"
