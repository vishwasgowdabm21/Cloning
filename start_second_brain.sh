#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [ -f "research-agents/.env" ]; then
  set -a
  source "research-agents/.env"
  set +a
fi

PYTHON_BIN=""
for candidate in ".venv/bin/python" "venv/bin/python"; do
  if [ -x "$candidate" ] && "$candidate" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
    PYTHON_BIN="$candidate"
    break
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  echo "No local virtualenv with FastAPI and uvicorn found at venv/ or .venv/." >&2
  exit 1
fi

echo "Starting Claw Bot YouTube Second Brain on http://127.0.0.1:8000"
exec "$PYTHON_BIN" dashboard/server.py
