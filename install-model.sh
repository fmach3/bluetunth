#!/usr/bin/env bash
# install-model.sh — Pull a specific Ollama model and update .env
# Usage: ./install-model.sh qwen2.5:14b-instruct
set -euo pipefail
MODEL="${1:-qwen2.5:7b-instruct}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env"

echo -e "\033[0;36mBlueTunth Model Installer\033[0m"
echo -e "\033[1;33mModel: $MODEL\033[0m"
echo "(3b ~2GB | 7b ~5GB | 14b ~9GB)"
echo ""

if ! command -v ollama &>/dev/null; then
  echo -e "\033[0;31mOllama not found. Install: curl -fsSL https://ollama.com/install.sh | sh\033[0m"
  exit 1
fi

ollama pull "$MODEL"

if [[ -f "$ENV_FILE" ]]; then
  sed -i.bak "s|^OLLAMA_MODEL=.*|OLLAMA_MODEL=$MODEL|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
  echo "Updated OLLAMA_MODEL=$MODEL in .env"
fi

echo -e "\n\033[0;32mDone! Restart BlueTunth to use $MODEL\033[0m"
echo ""
echo "All available models:"
ollama list
