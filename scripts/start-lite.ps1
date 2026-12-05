#Requires -Version 5.1
# Start RetrieverOS Lite (API + Web) on Windows.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/start-lite.ps1

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$ApiPort = 8000
$WebPort = 5173

function Test-PortFree($Port) {
  $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  return ($null -eq $conn)
}

if (-not (Test-PortFree $ApiPort)) {
  Write-Host "Port $ApiPort is already in use (API may already be running)." -ForegroundColor Yellow
}
if (-not (Test-PortFree $WebPort)) {
  Write-Host "Port $WebPort is already in use (Web may already be running)." -ForegroundColor Yellow
}

if (-not (Test-Path '.env')) {
  Write-Host "No .env found. Copying from .env.lite.example (or .env.example)..." -ForegroundColor Cyan
  if (Test-Path '.env.lite.example') { Copy-Item '.env.lite.example' '.env' }
  elseif (Test-Path '.env.example') { Copy-Item '.env.example' '.env' }
  Write-Host "Created .env - edit it to add your provider key, then re-run this script." -ForegroundColor Yellow
}

# Start API in a new window (Ctrl+C to stop)
Write-Host 'Starting API on http://localhost:8000 ...' -ForegroundColor Green
Start-Process powershell -ArgumentList @(
  '-NoExit', '-Command',
  "`$env:PYTHONPATH='src'; python -m uvicorn rag_pipeline.api:app --host 127.0.0.1 --port $ApiPort --reload"
) -WorkingDirectory $Root

# Start Web in a new window (Ctrl+C to stop)
Write-Host 'Starting Web on http://localhost:5173 ...' -ForegroundColor Green
Start-Process powershell -ArgumentList @(
  '-NoExit', '-Command',
  "`$env:VITE_AUTH_MODE='none'; `$env:VITE_API_BASE_URL=''; npm --prefix web run dev -- --host 127.0.0.1 --port $WebPort"
) -WorkingDirectory $Root

Write-Host ''
Write-Host 'Done. Open http://localhost:5173 (API docs: http://localhost:8000/docs)' -ForegroundColor Green
Write-Host "To stop: press Ctrl+C in each window, or run scripts/stop-lite.ps1" -ForegroundColor Cyan
