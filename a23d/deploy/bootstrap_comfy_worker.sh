#!/usr/bin/env bash
set -euo pipefail

COMFY_DIR="${COMFY_DIR:-/opt/ComfyUI}"

sudo apt-get update
sudo apt-get install -y git python3-venv python3-pip

if [ ! -d "$COMFY_DIR" ]; then
  sudo git clone https://github.com/comfyanonymous/ComfyUI.git "$COMFY_DIR"
  sudo chown -R "$USER":"$USER" "$COMFY_DIR"
fi

cd "$COMFY_DIR"

if [ ! -d venv ]; then
  python3 -m venv venv
fi

source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

cat <<'EOF'
ComfyUI bootstrap finished.
You still need to install the correct torch build, models, custom nodes, and systemd unit for your GPU VM.
EOF
