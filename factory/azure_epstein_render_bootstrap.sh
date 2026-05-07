#!/usr/bin/env bash
set -euo pipefail

LOG_PATH="${LOG_PATH:-/home/clawadmin/epstein_overnight_v2.log}"
WORK_ROOT="${WORK_ROOT:-/home/clawadmin/work}"
BUNDLE_PATH="${BUNDLE_PATH:-/home/clawadmin/epstein-video-bundle.tar.gz}"
APP_DIR="${APP_DIR:-$WORK_ROOT/epstein-video}"
MIN_DURATION_SEC="${MIN_DURATION_SEC:-600}"
CONCURRENCY_LADDER="${CONCURRENCY_LADDER:-8 6 4 2 1}"

timestamp() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

log() {
  echo "[$(timestamp)] $*"
}

pick_package() {
  for candidate in "$@"; do
    if apt-cache show "$candidate" >/dev/null 2>&1; then
      echo "$candidate"
      return 0
    fi
  done
  return 1
}

exec > >(tee -a "$LOG_PATH") 2>&1

export DEBIAN_FRONTEND=noninteractive

log "Bootstrap starting"
sudo apt-get update
LIBASOUND_PKG="$(pick_package libasound2t64 libasound2)"
LIBCUPS_PKG="$(pick_package libcups2t64 libcups2)"
sudo apt-get install -y \
  ffmpeg \
  curl \
  wget \
  git \
  ca-certificates \
  python3-pil \
  fonts-dejavu-core \
  fonts-liberation \
  "$LIBASOUND_PKG" \
  libatk-bridge2.0-0 \
  libatk1.0-0 \
  "$LIBCUPS_PKG" \
  libdbus-1-3 \
  libdrm2 \
  libgbm1 \
  libglib2.0-0 \
  libgtk-3-0 \
  libnspr4 \
  libnss3 \
  libx11-xcb1 \
  libxcomposite1 \
  libxdamage1 \
  libxext6 \
  libxfixes3 \
  libxkbcommon0 \
  libxrandr2 \
  xdg-utils

if ! command -v node >/dev/null 2>&1; then
  log "Installing Node.js 20"
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

log "Runtime versions: node=$(node -v) npm=$(npm -v) python=$(python3 --version 2>&1)"

mkdir -p "$WORK_ROOT"
rm -rf "$APP_DIR"
tar -xzf "$BUNDLE_PATH" -C "$WORK_ROOT"

cd "$APP_DIR"
mkdir -p out

log "Installing project dependencies"
npm ci --ignore-scripts --no-audit --no-fund

log "Ensuring Remotion browser"
npx remotion browser ensure

log "Optimizing still assets for headless render"
python3 optimize_render_assets.py

for concurrency in $CONCURRENCY_LADDER; do
  log "Render attempt with concurrency=$concurrency"
  rm -f out/video.mp4 out/validation_report.json
  if npx remotion render src/index.ts EpsteinPsychologyVideo out/video.mp4 --concurrency="$concurrency"; then
    log "Render succeeded, validating output"
    if python3 validate_render.py \
      --video out/video.mp4 \
      --report out/validation_report.json \
      --min-duration-sec "$MIN_DURATION_SEC"; then
      log "Render and validation passed"
      exit 0
    fi
  fi
  log "Attempt failed for concurrency=$concurrency"
done

log "All render attempts failed"
exit 1
