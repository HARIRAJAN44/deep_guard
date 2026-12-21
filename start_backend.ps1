# start_backend.ps1 - Start the DeepGuard FastAPI backend
#
# Usage: .\start_backend.ps1

$ErrorActionPreference = "Stop"
$BackendDir = Join-Path $PSScriptRoot "backend"

Write-Host ""
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "  DeepGuard Backend Startup" -ForegroundColor Cyan
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""

# Virtual environment
$VenvPath = Join-Path $BackendDir ".venv"
$PythonPath = Join-Path $VenvPath "Scripts\python.exe"

if (-not (Test-Path $PythonPath)) {
    Write-Host ""
    Write-Host "Creating Python virtual environment..." -ForegroundColor Yellow
    python -m venv "$VenvPath"
    Write-Host "  [OK] Virtual environment created." -ForegroundColor Green
}

Write-Host ""
Write-Host "Activating virtual environment..." -ForegroundColor Yellow
& "$VenvPath\Scripts\Activate.ps1"

# Install dependencies
Write-Host ""
Write-Host "Installing/verifying Python dependencies..." -ForegroundColor Yellow
pip install -r "$BackendDir\requirements.txt" -q
Write-Host "  [OK] Dependencies ready." -ForegroundColor Green

# Start Uvicorn
Write-Host ""
Write-Host "Starting FastAPI server on http://localhost:8000" -ForegroundColor Cyan
Write-Host "Docs: http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host ""

Set-Location $BackendDir
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
