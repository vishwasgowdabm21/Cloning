#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-20.238.50.144}"
USER_NAME="${USER_NAME:-clawadmin}"
APP_DIR="${APP_DIR:-/opt/telegram-media-operator}"

if [ -n "${SSH_KEY:-}" ]; then
  KEY_PATH="$SSH_KEY"
elif [ -f "$HOME/.ssh/akshaye-vps" ]; then
  KEY_PATH="$HOME/.ssh/akshaye-vps"
elif [ -f "$HOME/.ssh/id_ed25519" ]; then
  KEY_PATH="$HOME/.ssh/id_ed25519"
else
  echo "No usable SSH key found. Set SSH_KEY explicitly." >&2
  exit 1
fi

if [ ! -f ".env" ]; then
  echo ".env is missing. Copy .env.example to .env and fill secrets first." >&2
  exit 1
fi

ssh -i "$KEY_PATH" -o StrictHostKeyChecking=accept-new "$USER_NAME@$HOST" "mkdir -p '$APP_DIR'"
rsync -avz --delete \
  -e "ssh -i $KEY_PATH -o StrictHostKeyChecking=accept-new" \
  --exclude '.venv' \
  --exclude '__pycache__' \
  --exclude 'state' \
  ./ "$USER_NAME@$HOST:$APP_DIR/"

ssh -i "$KEY_PATH" -o StrictHostKeyChecking=accept-new "$USER_NAME@$HOST" "cd '$APP_DIR' && chmod +x deploy/install_remote.sh && APP_DIR='$APP_DIR' ./deploy/install_remote.sh"

echo "Deployment finished. Check with:"
echo "ssh -i $KEY_PATH $USER_NAME@$HOST 'sudo systemctl status telegram-media-operator --no-pager'"
