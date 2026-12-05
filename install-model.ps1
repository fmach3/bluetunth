#Requires -Version 5.1
# install-model.ps1 — Pull a specific Ollama model and update .env
# Usage: .\install-model.ps1 qwen2.5:14b-instruct
param([string]$Model = "qwen2.5:7b-instruct")

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env"

Write-Host ""
Write-Host "BlueTunth Model Installer" -ForegroundColor Cyan
Write-Host "Model: $Model" -ForegroundColor Yellow
Write-Host ""

# Check ollama
if (-not (Get-Command "ollama" -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama not found. Download: https://ollama.com/download" -ForegroundColor Red; exit 1
}

# Pull
Write-Host "Pulling $Model ..." -ForegroundColor Yellow
Write-Host "(3b ~2GB | 7b ~5GB | 14b ~9GB)" -ForegroundColor DarkGray
& ollama pull $Model
if ($LASTEXITCODE -ne 0) { Write-Host "Pull failed" -ForegroundColor Red; exit 1 }

# Update .env
if (Test-Path $EnvFile) {
    (Get-Content $EnvFile) -replace "^OLLAMA_MODEL=.*", "OLLAMA_MODEL=$Model" | Set-Content $EnvFile
    Write-Host "Updated OLLAMA_MODEL=$Model in .env" -ForegroundColor Green
}

Write-Host ""
Write-Host "Done! Restart BlueTunth to use $Model" -ForegroundColor Green

# Show available models
Write-Host ""
Write-Host "All available models:" -ForegroundColor Cyan
& ollama list
