#Requires -Version 5.1
# Stop RetrieverOS Lite (API on :8000, Web on :5173) on Windows.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/stop-lite.ps1

$ErrorActionPreference = 'Continue'
$ports = @(5173, 8000)

foreach ($port in $ports) {
  $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  if ($null -eq $conns) {
    Write-Host "Port ${port}: nothing listening." -ForegroundColor DarkGray
    continue
  }
  $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($id in $pids) {
    try {
      $proc = Get-Process -Id $id -ErrorAction Stop
      Write-Host "Stopping $($proc.ProcessName) (PID $id) on port $port..." -ForegroundColor Yellow
      Stop-Process -Id $id -Force
      Write-Host "Stopped PID $id." -ForegroundColor Green
    } catch {
      Write-Host "Could not stop PID $id on port ${port}: $_" -ForegroundColor Red
    }
  }
}

Write-Host 'Done. Verify with: netstat -ano | findstr ":5173 :8000"' -ForegroundColor Cyan
