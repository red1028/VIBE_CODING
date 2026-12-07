param([string]$PythonExe = '')
$ErrorActionPreference = 'Stop'
if (-not [Environment]::Is64BitOperatingSystem -or $env:OS -ne 'Windows_NT') {
    throw 'Build on a Windows x64 PC.'
}
Set-Location (Split-Path $PSScriptRoot -Parent)
# Run this only on the connected build PC. End users install the prepared bundle offline.
if (-not $PythonExe) { $PythonExe = Join-Path $PWD '.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $PythonExe)) { throw 'Specify an installed Python with -PythonExe, or prepare .venv first.' }
$BuildPython = (Get-Item -LiteralPath $PythonExe).FullName
$Kordoc = Join-Path $PWD 'assets/kordoc/manifest.json'
if (-not (Test-Path -LiteralPath (Join-Path $PWD 'assets/kordoc/node.exe')) -or -not (Test-Path -LiteralPath $Kordoc) -or ((Get-Content -Raw $Kordoc | ConvertFrom-Json).system -ne 'Windows')) {
    throw 'Windows kordoc bundle is missing (HWPX read/export). Unpack the official Node 24 LTS zip under .runtime/downloads/node-vX.Y.Z/ and run: python scripts/prepare_kordoc.py'
}
# The bundled node.exe ships to public-sector PCs: refuse Node builds with known vulnerabilities.
& $BuildPython scripts/node_policy.py (Join-Path $PWD 'assets/kordoc/node.exe')
if ($LASTEXITCODE -ne 0) { throw 'Bundled Node fails the security policy (scripts/node_policy.py). Re-prepare kordoc with a patched Node 24 LTS.' }
& $BuildPython -m pip install -r requirements.txt 'pyinstaller>=6,<7'
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $BuildPython scripts/prepare_local_ai.py --target windows-x64
if ($LASTEXITCODE -ne 0) { throw 'AI artifact verification failed.' }
& $BuildPython -m pip freeze | Set-Content -Encoding UTF8 .runtime/build-dependencies.txt
& $BuildPython scripts/third_party_notices.py
if ($LASTEXITCODE -ne 0) { throw 'Third-party notice generation failed.' }
& $BuildPython -m PyInstaller --noconfirm packaging/workbaton.spec
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
& $BuildPython scripts/release_windows.py prepare
if ($LASTEXITCODE -ne 0) { throw 'Release assembly failed.' }
$Version = (& $BuildPython -c "import sys; sys.path.insert(0, 'scripts'); import release_windows; print(release_windows.VERSION)").Trim()
$Release = Join-Path $PWD "releases/HaebinSallyeo_v${Version}_Windows_x64"
& $BuildPython scripts/verify_distribution.py $Release
if ($LASTEXITCODE -ne 0) { throw 'Distribution verification failed.' }
$CheckReport = Join-Path $PWD '.runtime/frozen-release-validation.json'
# The package ships without the model; the self-test still runs real AI with the build PC's verified copy.
$env:BRIDGE_LOCAL_MODEL = Join-Path $PWD ('models/' + (Get-Content -Raw 'assets/ai/manifest.json' | ConvertFrom-Json).model.filename)
$CheckProcess = Start-Process -FilePath (Join-Path $Release 'WorkBaton.exe') -ArgumentList @('--self-test', ('"' + $CheckReport + '"')) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PWD '.runtime/frozen-test-out.txt') -RedirectStandardError (Join-Path $PWD '.runtime/frozen-test-errors.txt') -Wait -PassThru
if ($CheckProcess.ExitCode -ne 0) { throw 'Frozen executable check failed. Inspect .runtime/frozen-release-validation.json.' }
& $BuildPython scripts/release_windows.py archive
if ($LASTEXITCODE -ne 0) { throw 'Archive creation failed.' }
Write-Host "Portable release: $Release.zip. Complete acceptance tests on a separate clean offline Windows PC."
