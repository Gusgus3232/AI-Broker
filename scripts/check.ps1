$ErrorActionPreference = "Stop"
$python = ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Run ./scripts/bootstrap.ps1 first." }
& $python -m pytest
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
& $python -m ruff check .
if ($LASTEXITCODE -ne 0) { throw "Lint failed." }
& $python -m ai_broker.cli status
