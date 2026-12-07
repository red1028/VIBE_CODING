$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .venv)) { py -3.12 -m venv .venv; if ($LASTEXITCODE) { throw 'Python setup failed' } }
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency install failed' }
$env:APP_MODE='development'
$env:DATA_DIR='./demo-data'
New-Item -ItemType Directory -Force demo-data | Out-Null
$env:DATABASE_URL='sqlite:///./demo-data/app.db'
$env:DEMO_PASSWORD='Wconnect-demo-2026!'
$env:ALLOW_ORGANIZATION_SHARE='true'
$env:LOCAL_OCR='true'
if (Test-Path 'C:\Program Files\Tesseract-OCR\tesseract.exe') { $env:TESSERACT_CMD='C:\Program Files\Tesseract-OCR\tesseract.exe' }
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
