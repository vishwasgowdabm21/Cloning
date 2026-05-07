#!/usr/bin/env bash
set -euo pipefail

RESOURCE_GROUP="${RESOURCE_GROUP:-ClawBotGlobal}"
VM_NAME="${VM_NAME:-ClawBotRenderer}"
APP_DIR="${APP_DIR:-/opt/telegram-media-operator}"
ARCHIVE_PATH="$(mktemp /tmp/tg-media-operator.XXXXXX.tar.gz)"
PAYLOAD_PATH="$(mktemp /tmp/tg-media-operator.XXXXXX.b64)"

cleanup() {
  rm -f "$ARCHIVE_PATH" "$PAYLOAD_PATH"
}
trap cleanup EXIT

if [ ! -f ".env" ]; then
  echo ".env is missing. Copy .env.example to .env and fill secrets first." >&2
  exit 1
fi

tar \
  --exclude='.venv' \
  --exclude='__pycache__' \
  --exclude='state' \
  --exclude='.git' \
  -czf "$ARCHIVE_PATH" .

base64 < "$ARCHIVE_PATH" | tr -d '\n' > "$PAYLOAD_PATH"
PAYLOAD="$(cat "$PAYLOAD_PATH")"

SCRIPT=$(cat <<'EOF'
bash -lc '
set -euo pipefail
APP_DIR="$1"
PAYLOAD="$2"
TMP_ARCHIVE="$(mktemp /tmp/tg-media-operator.XXXXXX.tar.gz)"

sudo apt-get update
sudo apt-get install -y python3-venv python3-pip

sudo mkdir -p "$APP_DIR"
sudo chown -R clawadmin:clawadmin "$APP_DIR"

echo "$PAYLOAD" | base64 -d > "$TMP_ARCHIVE"
tar -xzf "$TMP_ARCHIVE" -C "$APP_DIR"
rm -f "$TMP_ARCHIVE"

cd "$APP_DIR"

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

mkdir -p state

sudo tee /etc/systemd/system/telegram-media-operator.service >/dev/null <<'"'"'UNIT'"'"'
[Unit]
Description=Telegram Media Operator
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=clawadmin
WorkingDirectory=/opt/telegram-media-operator
EnvironmentFile=/opt/telegram-media-operator/.env
ExecStart=/opt/telegram-media-operator/.venv/bin/python -m operator_bot.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable telegram-media-operator
sudo systemctl restart telegram-media-operator
sudo systemctl status telegram-media-operator --no-pager || true
'
EOF
)

az vm run-command invoke \
  -g "$RESOURCE_GROUP" \
  -n "$VM_NAME" \
  --command-id RunShellScript \
  --scripts "$SCRIPT" \
  --parameters "$APP_DIR" "$PAYLOAD" \
  -o json
