#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/home/clawadmin/work/epstein-video}"
LOG_PATH="${LOG_PATH:-/home/clawadmin/epstein_render_fast.log}"
MIN_DURATION_SEC="${MIN_DURATION_SEC:-600}"
CONCURRENCY_LADDER="${CONCURRENCY_LADDER:-24 16 12 8 6 4 2 1}"

timestamp() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

log() {
  echo "[$(timestamp)] $*"
}

exec > >(tee -a "$LOG_PATH") 2>&1

cd "$APP_DIR"
mkdir -p out

log "Refreshing render-friendly still assets"
python3 optimize_render_assets.py

log "Stopping existing render processes"
pkill -f "remotion render src/index.ts EpsteinPsychologyVideo" || true
pkill -f "chrome-headless-shell-linux64/chrome-headless-shell" || true
pkill -f "@remotion/compositor-linux-x64-gnu/remotion" || true
pkill -f "/tmp/react-motion-render.*/pre-encode.mp4" || true
sleep 2

for concurrency in $CONCURRENCY_LADDER; do
  log "Fast render attempt with concurrency=$concurrency"
  rm -f out/video.mp4 out/validation_report.json
  if npx remotion render src/index.ts EpsteinPsychologyVideo out/video.mp4 --concurrency="$concurrency"; then
    log "Render succeeded, validating"
    if python3 validate_render.py \
      --video out/video.mp4 \
      --report out/validation_report.json \
      --min-duration-sec "$MIN_DURATION_SEC"; then
      log "Fast render and validation passed"
      exit 0
    fi
  fi
  log "Attempt failed for concurrency=$concurrency"
done

log "All fast render attempts failed"
exit 1
