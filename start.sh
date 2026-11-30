#!/usr/bin/env bash
# Start Mock Interviewer: makes sure Ollama is running, starts the server and opens the browser.
#   ./start.sh            (PORT=8001 ./start.sh to use another port)
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"

[ -x .venv/bin/uvicorn ] || { echo "Not installed yet. Run ./install.sh first."; exit 1; }

if ! ollama list >/dev/null 2>&1; then
  echo "Starting Ollama…"
  if [ "$(uname -s)" = "Darwin" ] && [ -d "/Applications/Ollama.app" ]; then open -a Ollama; else (nohup ollama serve >/tmp/ollama.log 2>&1 &); fi
  for _ in $(seq 1 30); do ollama list >/dev/null 2>&1 && break; sleep 1; done
fi

URL="http://127.0.0.1:$PORT"
echo "Mock Interviewer: $URL   (press Ctrl+C to stop)"
( sleep 3; if command -v open >/dev/null 2>&1; then open "$URL"; elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL"; fi ) >/dev/null 2>&1 &
exec .venv/bin/uvicorn app.api:app --host 127.0.0.1 --port "$PORT"
