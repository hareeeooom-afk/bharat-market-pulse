$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Write-Host "Starting BharatMarket Pulse on http://127.0.0.1:8000 ..." -ForegroundColor Green
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
