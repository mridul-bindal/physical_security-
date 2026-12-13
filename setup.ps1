param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

& $Python --version
if ($LASTEXITCODE -ne 0) { throw "Python is unavailable." }
& $Python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed." }
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $venvPython -m pip install -r backend\requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& $venvPython -m flask --app backend.app:create_app seed
if ($LASTEXITCODE -ne 0) { throw "Demo seed failed." }
& npm.cmd --prefix frontend ci
if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
