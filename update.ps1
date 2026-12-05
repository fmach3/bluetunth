#Requires -Version 5.1
# update.ps1 — Pull latest pip packages without full setup
param([switch]$Quiet)
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PipExe = Join-Path $ScriptDir "venv\Scripts\pip.exe"
$PythonExe = Join-Path $ScriptDir "venv\Scripts\python.exe"
if (-not (Test-Path $PipExe)) {
    Write-Host "venv not found — run setup.ps1 first" -ForegroundColor Red; exit 1
}
Write-Host "Upgrading pip..." -ForegroundColor Cyan
& $PythonExe -m pip install --upgrade pip --quiet
Write-Host "Updating packages from requirements.txt..." -ForegroundColor Cyan
& $PipExe install -r (Join-Path $ScriptDir "requirements.txt") --upgrade
Write-Host "Done. Restart BlueTunth to apply changes." -ForegroundColor Green
