#!/bin/bash
set -euo pipefail

echo "voice2paste setup"
echo "================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required."
  exit 1
fi

if command -v brew >/dev/null 2>&1; then
  if ! brew list portaudio >/dev/null 2>&1; then
    echo "Installing PortAudio with Homebrew..."
    HOMEBREW_NO_AUTO_UPDATE=1 brew install portaudio
  else
    echo "PortAudio already installed."
  fi
else
  echo "Homebrew not found. Install PortAudio manually before continuing:"
  echo "  brew install portaudio"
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
