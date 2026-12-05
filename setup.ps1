#Requires -Version 5.1
param(
    [switch]$WithOllama,   # Opt-IN: install Ollama locally (off by default — use proxy instead)
    [switch]$SkipPull,
    [switch]$McpOnly,
    [switch]$FlaskOnly,
    [string]$Model = "qwen2.5:7b-instruct",
    [int]$Port = 5000
)
# Ollama is skipped unless -WithOllama is passed.
# If you have a remote Ollama proxy, set OLLAMA_HOST in .env instead.
$SkipOllama = -not $WithOllama

$ErrorActionPreference = "Stop"
$ScriptDir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvDir    = Join-Path $ScriptDir "venv"
$PythonExe  = Join-Path $VenvDir "Scripts\python.exe"
$PipExe     = Join-Path $VenvDir "Scripts\pip.exe"
$ReqFile    = Join-Path $ScriptDir "requirements.txt"
$EnvFile    = Join-Path $ScriptDir ".env"
$EnvExample = Join-Path $ScriptDir ".env.example"
$MIN_MAJOR  = 3
$MIN_MINOR  = 10

function Write-Header($msg) {
    Write-Host ""
    Write-Host " ================================================" -ForegroundColor Cyan
    Write-Host "  $msg" -ForegroundColor Cyan
    Write-Host " ================================================" -ForegroundColor Cyan
    Write-Host ""
}
function Write-Step($msg) { Write-Host " >> $msg" -ForegroundColor Yellow }
function Write-OK($msg)   { Write-Host " OK  $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host " !!  $msg" -ForegroundColor Magenta }
function Write-Fail($msg) { Write-Host " XX  $msg" -ForegroundColor Red }
function Cmd-Exists($cmd) { return $null -ne (Get-Command $cmd -ErrorAction SilentlyContinue) }

function Get-PyVer($exe) {
    try {
        $v = & $exe --version 2>&1
        if ($v -match "Python (\d+)\.(\d+)") {
            return @{ Major = [int]$Matches[1]; Minor = [int]$Matches[2] }
        }
    } catch {}
    return $null
}

function Find-Python {
    foreach ($c in @("python","python3","py")) {
        if (Cmd-Exists $c) {
            $v = Get-PyVer $c
            if ($v -and $v.Major -ge $MIN_MAJOR -and $v.Minor -ge $MIN_MINOR) { return $c }
        }
    }
    if (Cmd-Exists "py") {
        foreach ($ver in @("-3.12","-3.11","-3.10")) {
            try {
                $p = & py $ver -c "import sys; print(sys.executable)" 2>$null
                if ($p -and (Test-Path $p)) { return "py $ver" }
            } catch {}
        }
    }
    return $null
}

# ── STEP 1: Python ─────────────────────────────────────────────────────────────
Write-Header "STEP 1/6 - Python"
$pythonCmd = Find-Python
if ($null -eq $pythonCmd) {
    Write-Warn "Python ${MIN_MAJOR}.${MIN_MINOR}+ not found. Trying winget..."
    if (-not (Cmd-Exists "winget")) {
        Write-Fail "winget not found. Install Python 3.11+ from https://python.org"
        exit 1
    }
    winget install --id Python.Python.3.11 --source winget --silent --accept-package-agreements --accept-source-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
    $pythonCmd = Find-Python
    if ($null -eq $pythonCmd) { Write-Fail "Python still not found after install. Open new terminal and retry."; exit 1 }
    Write-OK "Python installed via winget"
} else {
    $v = Get-PyVer (($pythonCmd -split " ")[0])
    Write-OK "Found Python $($v.Major).$($v.Minor) ($pythonCmd)"
}

# ── STEP 2: Virtualenv ────────────────────────────────────────────────────────
Write-Header "STEP 2/6 - Virtual Environment"
if (Test-Path $PythonExe) {
    $vv = Get-PyVer $PythonExe
    Write-OK "venv exists (Python $($vv.Major).$($vv.Minor))"
} else {
    Write-Step "Creating venv at $VenvDir ..."
    if ($pythonCmd -like "py *") {
        $parts = $pythonCmd -split " "
        & $parts[0] $parts[1] -m venv $VenvDir
    } else {
        & $pythonCmd -m venv $VenvDir
    }
    if (-not (Test-Path $PythonExe)) { Write-Fail "venv creation failed"; exit 1 }
    Write-OK "venv created"
}

# ── STEP 3: pip packages ──────────────────────────────────────────────────────
Write-Header "STEP 3/6 - Python Packages"
Write-Step "Upgrading pip..."
& $PythonExe -m pip install --upgrade pip setuptools wheel --quiet
Write-OK "pip upgraded"
Write-Step "Installing requirements.txt (may take 2-5 min first time)..."
& $PipExe install -r $ReqFile
if ($LASTEXITCODE -ne 0) { Write-Fail "pip install failed"; exit 1 }
Write-OK "All packages installed"

Write-Step "Verifying key imports..."
$checks = @("flask","bleak","pyttsx3","faster_whisper","requests","sqlalchemy")
foreach ($mod in $checks) {
    & $PythonExe -c "import $mod" 2>$null
    if ($LASTEXITCODE -eq 0) { Write-OK $mod } else { Write-Warn "$mod import failed (non-fatal)" }
}

# ── STEP 4: Ollama (opt-in only) ─────────────────────────────────────────────
Write-Header "STEP 4/6 - Ollama"
if ($SkipOllama) {
    Write-Warn "Ollama skipped (default). Use -WithOllama to install locally, or set OLLAMA_HOST in .env for a remote proxy."
} else {
    if (Cmd-Exists "ollama") {
        Write-OK "Ollama already installed: $(& ollama --version 2>&1)"
    } else {
        Write-Step "Installing Ollama via winget..."
        if (Cmd-Exists "winget") {
            winget install --id Ollama.Ollama --source winget --silent --accept-package-agreements --accept-source-agreements
            $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
            if (Cmd-Exists "ollama") { Write-OK "Ollama installed" } else { Write-Warn "Ollama install may need reboot - download: https://ollama.com/download" }
        } else {
            Write-Warn "No winget. Download Ollama from https://ollama.com/download"
        }
    }
    if (-not $SkipPull -and (Cmd-Exists "ollama")) {
        $modelBase = ($Model -split ":")[0]
        Write-Step "Checking for model: $Model"
        $list = & ollama list 2>&1
        if ($list -match $modelBase) {
            Write-OK "Model '$Model' already present"
        } else {
            Write-Step "Pulling $Model (3b~2GB | 7b~5GB | 14b~9GB)..."
            & ollama pull $Model
            if ($LASTEXITCODE -eq 0) { Write-OK "Model '$Model' downloaded" } else { Write-Warn "Pull failed - run: ollama pull $Model" }
        }
    } elseif ($SkipPull) {
        Write-Warn "Skipping model pull (-SkipPull)"
    }
}

# ── STEP 5: Env config ────────────────────────────────────────────────────────
Write-Header "STEP 5/6 - Environment Config"
if (-not (Test-Path $EnvFile)) {
    if (Test-Path $EnvExample) {
        Copy-Item $EnvExample $EnvFile
        (Get-Content $EnvFile) -replace "^PUPPET_TOKEN=.*", "PUPPET_TOKEN=$([guid]::NewGuid().ToString('N'))" | Set-Content $EnvFile
        Write-OK ".env created from .env.example"
    } else {
        Set-Content $EnvFile "DEBUG=false`nHOST=127.0.0.1`nPORT=$Port`nOLLAMA_HOST=http://localhost:11434`nOLLAMA_MODEL=$Model`nTTS_ENGINE=pyttsx3`nSTT_ENGINE=whisper`nSTT_MODEL_SIZE=base`nSTT_DEVICE=cpu`nPUPPET_ENABLED=false`nPUPPET_TOKEN=$([guid]::NewGuid().ToString('N'))`nLOG_LEVEL=DEBUG"
        Write-OK "Minimal .env created"
    }
} else {
    Write-OK ".env exists"
}
$logsDir  = Join-Path $ScriptDir "logs"
$audioDir = Join-Path $logsDir "audio"
if (-not (Test-Path $logsDir))  { New-Item -ItemType Directory -Path $logsDir  | Out-Null; Write-OK "logs/ created" }
if (-not (Test-Path $audioDir)) { New-Item -ItemType Directory -Path $audioDir | Out-Null; Write-OK "logs/audio/ created" }
if ($Port -ne 5000) {
    (Get-Content $EnvFile) -replace "^PORT=.*","PORT=$Port" | Set-Content $EnvFile
}
(Get-Content $EnvFile) -replace "^OLLAMA_MODEL=.*","OLLAMA_MODEL=$Model" | Set-Content $EnvFile
Write-OK "Config ready"

# ── STEP 6: Launch ────────────────────────────────────────────────────────────
Write-Header "STEP 6/6 - Launching BlueTunth"

if ($WithOllama -and (Cmd-Exists "ollama")) {
    $ollamaProc = Get-Process "ollama" -ErrorAction SilentlyContinue
    if ($null -eq $ollamaProc) {
        Write-Step "Starting Ollama service..."
        Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 2
        Write-OK "Ollama service started"
    } else {
        Write-OK "Ollama already running (PID $($ollamaProc.Id))"
    }
}

Set-Location $ScriptDir
$token = "bluetunth-puppet-dev"
if (Test-Path $EnvFile) {
    $tline = Get-Content $EnvFile | Select-String "^PUPPET_TOKEN="
    if ($tline) { $token = ($tline.ToString() -split "=",2)[1] }
}

Write-Host ""
Write-Host " ================================================" -ForegroundColor Green
Write-Host "   BlueTunth is starting!" -ForegroundColor Green
Write-Host " ================================================" -ForegroundColor Green
Write-Host "  Web UI:       http://localhost:$Port" -ForegroundColor Cyan
Write-Host "  OBD2:         http://localhost:$Port/obd2" -ForegroundColor Cyan
Write-Host "  AI Chat:      http://localhost:$Port/chat" -ForegroundColor Cyan
Write-Host "  Log Viewer:   http://localhost:$Port/logs-viewer" -ForegroundColor Cyan
Write-Host "  Puppet Panel: http://localhost:$Port/puppet-panel" -ForegroundColor Cyan
Write-Host "  API Health:   http://localhost:$Port/api/health" -ForegroundColor Cyan
Write-Host "  Puppet Token: $token" -ForegroundColor DarkGray
Write-Host "  Press Ctrl+C to stop" -ForegroundColor DarkGray
Write-Host ""

if ($McpOnly)   { & $PythonExe (Join-Path $ScriptDir "run.py") --mcp }
elseif ($FlaskOnly) { & $PythonExe (Join-Path $ScriptDir "run.py") --flask }
else            { & $PythonExe (Join-Path $ScriptDir "run.py") }
