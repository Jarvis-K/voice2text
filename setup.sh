#!/bin/bash
set -euo pipefail

echo "voice2paste setup"
echo "================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required."
  exit 1
fi

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo
echo "Setup complete."
echo "Run the listener with:"
echo "  ./run.sh"
