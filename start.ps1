$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Unable to create the virtual environment.' }
}
& '.venv\Scripts\python.exe' -m pip install -r requirements.txt -c requirements-lock.txt --quiet
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
Write-Host 'RepoAtlas: http://127.0.0.1:8010'
& '.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8010
