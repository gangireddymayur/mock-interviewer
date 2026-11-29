#!/usr/bin/env bash
# Downloads the Kokoro neural voice (about 120 MB, runs fully on this computer) into data/models/.
# Without it the app falls back to the Mac's built-in voice (macOS) or the browser's voice.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/models
base="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
  [ -f "data/models/$f" ] && echo "have $f" || curl -L --fail -o "data/models/$f" "$base/$f"
done
echo "Done. Restart the server and pick a voice in Settings."
