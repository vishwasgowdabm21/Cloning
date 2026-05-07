from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESOURCE_GROUP = "ClawBotGlobal"
VM_NAME = "ClawBotRenderer"
APP_DIR = "/opt/telegram-media-operator"

FILES = [
    ".env",
    "requirements.txt",
    "operator_bot/__init__.py",
    "operator_bot/config.py",
    "operator_bot/db.py",
    "operator_bot/planner.py",
    "operator_bot/workers.py",
    "operator_bot/bot.py",
    "operator_bot/main.py",
    "workflows/image_workflow.json",
    "workflows/video_workflow.json",
    "workflows/edit_workflow.json",
]


def build_remote_script() -> str:
    payload = {}
    for rel_path in FILES:
        file_path = ROOT / rel_path
        payload[rel_path] = base64.b64encode(file_path.read_bytes()).decode("ascii")

    script = f"""
python3 - <<'PY'
import base64
from pathlib import Path

app_dir = Path({APP_DIR!r})
files = {json.dumps(payload)}
app_dir.mkdir(parents=True, exist_ok=True)
for rel_path, b64 in files.items():
    target = app_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(base64.b64decode(b64))
PY

sudo apt-get update
sudo apt-get install -y python3-venv python3-pip
sudo chown -R clawadmin:clawadmin {APP_DIR}
cd {APP_DIR}
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
mkdir -p state
sudo tee /etc/systemd/system/telegram-media-operator.service >/dev/null <<'UNIT'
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
"""
    return script


def main() -> int:
    script = build_remote_script()
    cmd = [
        "az",
        "vm",
        "run-command",
        "invoke",
        "-g",
        RESOURCE_GROUP,
        "-n",
        VM_NAME,
        "--command-id",
        "RunShellScript",
        "--scripts",
        script,
        "-o",
        "json",
    ]
    completed = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    print(completed.stdout)
    if completed.returncode != 0:
        print(completed.stderr)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
