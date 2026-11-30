#!/usr/bin/env bash
# Mock Interviewer installer for macOS and Linux.
#   ./install.sh            set everything up (safe to run again; it skips what's already done)
#   ./install.sh --small    use the smaller model (qwen3:4b) even on a big machine
#
# What it does, step by step:
#   1. checks Python 3.11+
#   2. checks Ollama (offers to install it if it's missing) and starts it
#   3. picks a model for your memory (qwen3:8b with 16 GB+ RAM, qwen3:4b below) and downloads it
#   4. creates a Python environment in .venv and installs the packages
#   5. downloads the natural interviewer voice (about 120 MB)
set -euo pipefail
cd "$(dirname "$0")"

bold() { printf "\n\033[1m%s\033[0m\n" "$1"; }
ok() { printf "  \033[32m✓\033[0m %s\n" "$1"; }
fail() { printf "\n  \033[31m✗ %s\033[0m\n\n" "$1"; exit 1; }

SMALL=0
[ "${1:-}" = "--small" ] && SMALL=1
OS="$(uname -s)"

bold "1/5  Python"
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  if [ "$OS" = "Darwin" ]; then
    fail "Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/ (or: brew install python@3.12), then run ./install.sh again."
  else
    fail "Python 3.11 or newer is needed. Install it with your package manager (for example: sudo apt install python3.12 python3.12-venv), then run ./install.sh again."
  fi
fi
ok "$($PY --version)"

bold "2/5  Ollama (runs the AI models on this computer)"
if ! command -v ollama >/dev/null 2>&1; then
  echo "  Ollama isn't installed."
  if [ "$OS" = "Darwin" ]; then
    if command -v brew >/dev/null 2>&1; then
      read -r -p "  Install it now with Homebrew (brew install --cask ollama)? [Y/n] " a
      if [ "${a:-Y}" != "n" ] && [ "${a:-Y}" != "N" ]; then brew install --cask ollama; fi
    fi
    command -v ollama >/dev/null 2>&1 || fail "Download Ollama from https://ollama.com/download, open it once, then run ./install.sh again."
  else
    read -r -p "  Install it now with the official script from ollama.com? [Y/n] " a
    if [ "${a:-Y}" != "n" ] && [ "${a:-Y}" != "N" ]; then curl -fsSL https://ollama.com/install.sh | sh; fi
    command -v ollama >/dev/null 2>&1 || fail "Install Ollama from https://ollama.com/download, then run ./install.sh again."
  fi
fi
ok "Ollama $(ollama --version 2>/dev/null | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
if ! ollama list >/dev/null 2>&1; then
  echo "  Starting Ollama…"
  if [ "$OS" = "Darwin" ] && [ -d "/Applications/Ollama.app" ]; then open -a Ollama; else (nohup ollama serve >/tmp/ollama.log 2>&1 &); fi
  for _ in $(seq 1 30); do ollama list >/dev/null 2>&1 && break; sleep 1; done
  ollama list >/dev/null 2>&1 || fail "Ollama didn't start. Open the Ollama app (or run 'ollama serve' in another terminal), then run ./install.sh again."
fi
ok "Ollama is running"

bold "3/5  AI models"
if [ "$OS" = "Darwin" ]; then RAM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 )); else RAM_GB=$(( $(grep MemTotal /proc/meminfo | awk '{print $2}') / 1048576 )); fi
MODEL="qwen3:8b"
if [ "$SMALL" = 1 ] || [ "$RAM_GB" -lt 15 ]; then MODEL="qwen3:4b"; fi
echo "  This computer has ${RAM_GB} GB of memory, so the interviewer will use ${MODEL}."
ollama pull "$MODEL"
ollama pull nomic-embed-text
# remember the choice (the app reads .env); keep any other settings already there
touch .env
grep -v '^MODEL=' .env > .env.tmp || true
echo "MODEL=$MODEL" >> .env.tmp && mv .env.tmp .env
ok "Models ready ($MODEL, nomic-embed-text)"

bold "4/5  Python packages (a few minutes the first time)"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
ok "Packages installed in .venv"

bold "5/5  Interviewer voice"
bash scripts/get_voice.sh
ok "Voice ready"

bold "All set."
echo "  Start the app any time with:   ./start.sh"
echo "  It opens http://127.0.0.1:8000 in your browser (Chrome is best for the microphone)."
echo
