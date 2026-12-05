#!/usr/bin/env bash
# update.sh — Pull latest pip packages and re-run without full setup
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PIP="$SCRIPT_DIR/venv/bin/pip"
if [[ ! -f "$VENV_PIP" ]]; then
  echo "venv not found — run ./start.sh first"; exit 1
fi
echo "Upgrading pip..."
"$SCRIPT_DIR/venv/bin/python" -m pip install --upgrade pip --quiet
echo "Updating packages..."
"$VENV_PIP" install -r "$SCRIPT_DIR/requirements.txt" --upgrade
echo "Done. Restart BlueTunth to apply changes."
