$ErrorActionPreference = "Stop"

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher 'py' not found. Install Python 3.11+ and enable the launcher."
}

py -3 -m venv .venv
if (-not (Test-Path ".venv\Scripts\python.exe")) { throw "Virtual environment creation failed." }
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\python.exe" -m pip install -e ".[dev,market-data]"
Write-Host "Setup complete. Run ./scripts/check.ps1 next."
