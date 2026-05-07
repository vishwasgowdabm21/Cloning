#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/telegram-media-operator}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

sudo apt-get update
sudo apt-get install -y python3-venv python3-pip rsync

sudo mkdir -p "$APP_DIR"
sudo chown -R "$USER":"$USER" "$APP_DIR"

cd "$APP_DIR"

if [ ! -d .venv ]; then
  "$PYTHON_BIN" -m venv .venv
fi

source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

mkdir -p state

sudo tee /etc/systemd/system/telegram-media-operator.service >/dev/null <<'EOF'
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
EOF

sudo systemctl daemon-reload
sudo systemctl enable telegram-media-operator
sudo systemctl restart telegram-media-operator || true

echo "Remote install complete."

