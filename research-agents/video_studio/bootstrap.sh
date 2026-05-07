#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${1:-python3}"
ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"

cd "$ROOT_DIR"

echo "[video-studio] Installing Python dependencies..."
"$PYTHON_BIN" -m pip install -r research-agents/requirements.txt

if command -v ffmpeg >/dev/null 2>&1; then
  echo "[video-studio] ffmpeg found: $(command -v ffmpeg)"
else
  echo "[video-studio] WARNING: ffmpeg not found. Install ffmpeg for render QA frame extraction."
fi

echo "[video-studio] Ready. Set NVIDIA_API_KEY and run plan/review commands."
