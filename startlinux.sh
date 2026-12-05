#!/usr/bin/env bash
# =============================================================================
#  BlueTunth Setup & Launch Script — Linux / macOS
#  Usage:
#    ./start.sh                    # Full setup + start Flask
#    ./start.sh --skip-ollama      # Skip Ollama install/pull
#    ./start.sh --skip-pull        # Skip model pull (Ollama already has it)
#    ./start.sh --mcp-only         # Start as MCP stdio server
#    ./start.sh --flask-only       # Start Flask only
#    ./start.sh --model qwen2.5:3b-instruct
#    ./start.sh --port 8080
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"
PYTHON_EXE="$VENV_DIR/bin/python"
PIP_EXE="$VENV_DIR/bin/pip"
REQ_FILE="$SCRIPT_DIR/requirements.txt"
ENV_FILE="$SCRIPT_DIR/.env"
ENV_EXAMPLE="$SCRIPT_DIR/.env.example"
MIN_PY_MAJOR=3
MIN_PY_MINOR=10
OLLAMA_MODEL="qwen2.5:7b-instruct"
PORT=5000
SKIP_OLLAMA=false
SKIP_PULL=false
MCP_ONLY=false
FLASK_ONLY=false

# ── Parse args ────────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-ollama)  SKIP_OLLAMA=true ;;
    --skip-pull)    SKIP_PULL=true ;;
    --mcp-only)     MCP_ONLY=true ;;
    --flask-only)   FLASK_ONLY=true ;;
    --model)        OLLAMA_MODEL="$2"; shift ;;
    --port)         PORT="$2"; shift ;;
    -h|--help)
      echo "Usage: $0 [--skip-ollama] [--skip-pull] [--mcp-only] [--flask-only]"
      echo "          [--model MODEL] [--port PORT]"
      exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
  shift
done

# ── Colors ────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; MAGENTA='\033[0;35m'; GRAY='\033[0;90m'; NC='\033[0m'

header()  { echo -e "\n${CYAN} ================================================${NC}"; \
             echo -e "${CYAN}  $1${NC}"; \
             echo -e "${CYAN} ================================================${NC}\n"; }
step()    { echo -e " ${YELLOW}>> $1${NC}"; }
ok()      { echo -e " ${GREEN}OK  $1${NC}"; }
warn()    { echo -e " ${MAGENTA}!!  $1${NC}"; }
fail()    { echo -e " ${RED}XX  $1${NC}"; }

# ── STEP 1: Python ────────────────────────────────────────────────────────────
header "STEP 1/6 — Python"

find_python() {
  for cmd in python3 python python3.12 python3.11 python3.10; do
    if command -v "$cmd" &>/dev/null; then
      local ver
      ver=$("$cmd" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null)
      local maj="${ver%%.*}"
      local min="${ver##*.}"
      if [[ "$maj" -ge "$MIN_PY_MAJOR" && "$min" -ge "$MIN_PY_MINOR" ]]; then
        echo "$cmd"; return 0
      fi
    fi
  done
  return 1
}

install_python_linux() {
  step "Trying to install Python 3.11 via package manager..."
  if command -v apt-get &>/dev/null; then
    sudo apt-get update -q
    sudo apt-get install -y python3.11 python3.11-venv python3.11-dev python3-pip
  elif command -v dnf &>/dev/null; then
    sudo dnf install -y python3.11 python3.11-devel
  elif command -v pacman &>/dev/null; then
    sudo pacman -S --noconfirm python
  elif command -v zypper &>/dev/null; then
    sudo zypper install -y python311 python311-pip
  elif command -v brew &>/dev/null; then
    brew install python@3.11
    export PATH="$(brew --prefix python@3.11)/bin:$PATH"
  else
    fail "No supported package manager found."
    fail "Install Python 3.10+ manually: https://www.python.org/downloads/"
    exit 1
  fi
}

PYTHON_CMD=$(find_python 2>/dev/null || true)
if [[ -z "$PYTHON_CMD" ]]; then
  warn "Python $MIN_PY_MAJOR.$MIN_PY_MINOR+ not found. Attempting auto-install..."
  if [[ "$(uname)" == "Darwin" ]] && ! command -v brew &>/dev/null; then
    warn "Homebrew not found. Installing Homebrew first..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  fi
  install_python_linux
  PYTHON_CMD=$(find_python 2>/dev/null || true)
  if [[ -z "$PYTHON_CMD" ]]; then
    fail "Python install failed. Install manually: https://www.python.org/downloads/"
    exit 1
  fi
fi

PY_VER=$("$PYTHON_CMD" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
ok "Python $PY_VER found ($PYTHON_CMD)"

# ── STEP 2: Virtual Environment ───────────────────────────────────────────────
header "STEP 2/6 — Virtual Environment"

if [[ -f "$PYTHON_EXE" ]]; then
  VENV_VER=$("$PYTHON_EXE" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
  ok "venv exists (Python $VENV_VER)"
else
  step "Creating venv at $VENV_DIR ..."
  "$PYTHON_CMD" -m venv "$VENV_DIR"
  if [[ ! -f "$PYTHON_EXE" ]]; then
    fail "venv creation failed"
    exit 1
  fi
  ok "venv created"
fi

# ── STEP 3: pip packages ──────────────────────────────────────────────────────
header "STEP 3/6 — Python Packages"

step "Upgrading pip, setuptools, wheel..."
"$PYTHON_EXE" -m pip install --upgrade pip setuptools wheel --quiet
ok "pip upgraded"

# Install Linux/Mac audio system deps if needed
if [[ "$(uname)" == "Linux" ]]; then
  step "Checking system audio libs (portaudio, ffmpeg)..."
  if command -v apt-get &>/dev/null; then
    sudo apt-get install -y --no-install-recommends \
      portaudio19-dev libportaudio2 ffmpeg libbluetooth-dev \
      python3-dev gcc 2>/dev/null || warn "Some audio deps may be missing (non-fatal)"
  elif command -v dnf &>/dev/null; then
    sudo dnf install -y portaudio-devel ffmpeg bluez-libs-devel 2>/dev/null || true
  elif command -v pacman &>/dev/null; then
    sudo pacman -S --noconfirm portaudio ffmpeg bluez 2>/dev/null || true
  fi
  ok "System audio libs checked"
elif [[ "$(uname)" == "Darwin" ]]; then
  if command -v brew &>/dev/null; then
    brew install portaudio ffmpeg 2>/dev/null || true
    ok "macOS audio libs via Homebrew"
  fi
fi

step "Installing Python packages from requirements.txt..."
echo -e "   ${GRAY}(first run may take 2-5 minutes)${NC}"
# On Linux, don't install pywin32
"$PIP_EXE" install -r "$REQ_FILE" 2>&1 | grep -v "^WARNING: " || true

# Re-run to catch any errors after filtering
"$PIP_EXE" install -r "$REQ_FILE"
ok "All packages installed"

# Verify key imports
step "Verifying key imports..."
declare -A CHECKS=( ["flask"]="Flask" ["bleak"]="Bleak (BLE)" \
  ["pyttsx3"]="pyttsx3 (TTS)" ["faster_whisper"]="faster-whisper" \
  ["requests"]="requests" ["sqlalchemy"]="SQLAlchemy" )
for mod in "${!CHECKS[@]}"; do
  if "$PYTHON_EXE" -c "import $mod" 2>/dev/null; then
    ok "${CHECKS[$mod]}"
  else
    warn "${CHECKS[$mod]} import failed (may still work)"
  fi
done

# ── STEP 4: Ollama ────────────────────────────────────────────────────────────
header "STEP 4/6 — Ollama (Local AI)"

if [[ "$SKIP_OLLAMA" == true ]]; then
  warn "Skipping Ollama (--skip-ollama flag set)"
else
  if command -v ollama &>/dev/null; then
    OLLAMA_VER=$(ollama --version 2>&1 | head -1)
    ok "Ollama already installed: $OLLAMA_VER"
  else
    step "Ollama not found. Installing..."
    if [[ "$(uname)" == "Darwin" ]] && command -v brew &>/dev/null; then
      brew install ollama
      ok "Ollama installed via Homebrew"
    elif [[ "$(uname)" == "Linux" ]]; then
      curl -fsSL https://ollama.com/install.sh | sh
      ok "Ollama installed via official installer"
    else
      warn "Cannot auto-install Ollama. Download from: https://ollama.com/download"
    fi
  fi

  if ! command -v ollama &>/dev/null; then
    warn "Ollama not available — AI features will use OpenAI fallback if configured"
  else
    # Start Ollama service if not running
    if ! pgrep -x "ollama" > /dev/null 2>&1; then
      step "Starting Ollama service..."
      if [[ "$(uname)" == "Darwin" ]]; then
        # macOS: start as app or service
        if command -v brew &>/dev/null && brew list --cask ollama &>/dev/null 2>&1; then
          open -a Ollama 2>/dev/null || ollama serve &>/dev/null &
        else
          ollama serve &>/dev/null &
        fi
      else
        # Linux: use systemd if available, else background
        if command -v systemctl &>/dev/null && systemctl list-units --type=service 2>/dev/null | grep -q ollama; then
          sudo systemctl start ollama 2>/dev/null || ollama serve &>/dev/null &
        else
          nohup ollama serve &>/dev/null &
        fi
      fi
      sleep 3
      ok "Ollama service started"
    else
      ok "Ollama service already running"
    fi

    # Pull model
    if [[ "$SKIP_PULL" == false ]]; then
      MODEL_BASE="${OLLAMA_MODEL%%:*}"
      step "Checking for model: $OLLAMA_MODEL"
      if ollama list 2>/dev/null | grep -q "$MODEL_BASE"; then
        ok "Model '$OLLAMA_MODEL' already present"
      else
        echo -e "   ${GRAY}Model sizes: 3b ~2GB | 7b ~5GB | 14b ~9GB${NC}"
        step "Pulling $OLLAMA_MODEL (this may take a while)..."
        if ollama pull "$OLLAMA_MODEL"; then
          ok "Model '$OLLAMA_MODEL' downloaded"
        else
          warn "Model pull failed — run manually: ollama pull $OLLAMA_MODEL"
        fi
      fi
    else
      warn "Skipping model pull (--skip-pull flag set)"
    fi
  fi
fi

# ── STEP 5: Environment config ────────────────────────────────────────────────
header "STEP 5/6 — Environment Config"

if [[ ! -f "$ENV_FILE" ]]; then
  if [[ -f "$ENV_EXAMPLE" ]]; then
    cp "$ENV_EXAMPLE" "$ENV_FILE"
    sed -i.bak "s|^PUPPET_TOKEN=.*|PUPPET_TOKEN=$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
    ok ".env created from .env.example"
    warn "Review $ENV_FILE and change PUPPET_TOKEN before production use!"
  else
    warn ".env.example not found — writing minimal .env"
    cat > "$ENV_FILE" <<EOF
DEBUG=false
HOST=127.0.0.1
PORT=$PORT
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=$OLLAMA_MODEL
TTS_ENGINE=pyttsx3
STT_ENGINE=whisper
STT_MODEL_SIZE=base
STT_DEVICE=cpu
PUPPET_ENABLED=false
PUPPET_TOKEN=$(head -c 16 /dev/urandom | od -An -tx1 | tr -d " \n")
LOG_LEVEL=DEBUG
EOF
    ok "Minimal .env created"
  fi
else
  ok ".env already exists — not overwriting"
fi

# Update PORT and MODEL in .env (non-destructive sed)
if [[ "$PORT" != "5000" ]]; then
  sed -i.bak "s|^PORT=.*|PORT=$PORT|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
  ok "PORT updated to $PORT in .env"
fi
sed -i.bak "s|^OLLAMA_MODEL=.*|OLLAMA_MODEL=$OLLAMA_MODEL|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
ok "OLLAMA_MODEL set to $OLLAMA_MODEL in .env"

# Create required directories
mkdir -p "$SCRIPT_DIR/logs/audio"
ok "logs/ and logs/audio/ directories ready"

# ── STEP 6: Launch ────────────────────────────────────────────────────────────
header "STEP 6/6 — Launching BlueTunth"

PUPPET_TOKEN=$(grep "^PUPPET_TOKEN=" "$ENV_FILE" 2>/dev/null | cut -d= -f2 || echo "bluetunth-puppet-dev")

echo -e " ${GREEN}================================================${NC}"
echo -e " ${GREEN}  BlueTunth is starting!${NC}"
echo -e " ${GREEN}================================================${NC}"
echo ""
echo -e "  ${CYAN}Web UI:       http://localhost:$PORT${NC}"
echo -e "  ${CYAN}OBD2:         http://localhost:$PORT/obd2${NC}"
echo -e "  ${CYAN}AI Chat:      http://localhost:$PORT/chat${NC}"
echo -e "  ${CYAN}Log Viewer:   http://localhost:$PORT/logs-viewer${NC}"
echo -e "  ${CYAN}Puppet Panel: http://localhost:$PORT/puppet-panel${NC}"
echo -e "  ${CYAN}API Health:   http://localhost:$PORT/api/health${NC}"
echo ""
echo -e "  ${GRAY}Puppet Token: $PUPPET_TOKEN${NC}"
echo ""
echo -e "  ${GRAY}Press Ctrl+C to stop${NC}"
echo ""

cd "$SCRIPT_DIR"

if [[ "$MCP_ONLY" == true ]]; then
  step "Starting in MCP stdio mode..."
  exec "$PYTHON_EXE" run.py --mcp
elif [[ "$FLASK_ONLY" == true ]]; then
  step "Starting Flask only..."
  exec "$PYTHON_EXE" run.py --flask
else
  step "Starting Flask server..."
  exec "$PYTHON_EXE" run.py
fi
