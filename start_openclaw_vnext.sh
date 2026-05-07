#!/usr/bin/env bash
set -euo pipefail

export NODE_OPTIONS="${NODE_OPTIONS:---max-old-space-size=3072}"
CLOUD_PORT="${PORT:-8080}"
OPENCLAW_PORT="${OPENCLAW_PORT:-18789}"
OPENCLAW_STATE_DIR="${OPENCLAW_STATE_DIR:-/root/.openclaw}"
OPENCLAW_TMP_STATE="/tmp/openclaw"
KIMI_WITH_SEARCH_PLUGIN="${KIMI_WITH_SEARCH_PLUGIN:-0}"
KIMI_PLUGIN_ID="${KIMI_PLUGIN_ID:-kimi-claw}"
export OPENCLAW_PORT

echo "ClawBot OpenClaw vNext starting"
echo "Preparing writable OpenClaw state"

mkdir -p "$OPENCLAW_TMP_STATE" /tmp/nginx_logs /tmp/nginx_body
if [ -d "$OPENCLAW_STATE_DIR" ]; then
    cp -r "$OPENCLAW_STATE_DIR"/* "$OPENCLAW_TMP_STATE"/ 2>/dev/null || true
    rm -rf "$OPENCLAW_STATE_DIR"
fi
ln -s "$OPENCLAW_TMP_STATE" "$OPENCLAW_STATE_DIR"
export OPENCLAW_STATE_DIR="$OPENCLAW_STATE_DIR"
find "$OPENCLAW_TMP_STATE" -type d -exec chmod 700 {} +
find "$OPENCLAW_TMP_STATE" -type f -exec chmod 600 {} +

cat > /tmp/nginx.conf <<NGINX_EOF
worker_processes 1;
pid /tmp/nginx.pid;
events { worker_connections 256; }
http {
    access_log /tmp/nginx_logs/access.log;
    client_body_temp_path /tmp/nginx_body;
    server {
        listen ${CLOUD_PORT};
        location / {
            proxy_pass http://localhost:${OPENCLAW_PORT};
            proxy_http_version 1.1;
            proxy_set_header Upgrade \$http_upgrade;
            proxy_set_header Connection \$http_connection;
            proxy_set_header Host \$host;
        }
    }
}
NGINX_EOF

if [ -n "${KIMI_BOT_TOKEN:-}" ]; then
    echo "Configuring preinstalled Kimi bridge plugin"
    OPENCLAW_CONFIG_PATH="$OPENCLAW_STATE_DIR/openclaw.json" \
    KIMI_PLUGIN_ID="$KIMI_PLUGIN_ID" \
    KIMI_BOT_TOKEN="$KIMI_BOT_TOKEN" \
    KIMIAPI_HOST="${KIMIAPI_HOST:-}" \
    KIMI_GATEWAY_URL="${KIMI_GATEWAY_URL:-}" \
    KIMI_GATEWAY_TOKEN="${KIMI_GATEWAY_TOKEN:-}" \
    KIMI_GATEWAY_AGENT_ID="${KIMI_GATEWAY_AGENT_ID:-}" \
    python3 - <<'PY'
import json
import os
from pathlib import Path

config_path = Path(os.environ["OPENCLAW_CONFIG_PATH"])
plugin_id = os.environ.get("KIMI_PLUGIN_ID", "kimi-claw")

payload = json.loads(config_path.read_text())
plugins = payload.setdefault("plugins", {})
entries = plugins.setdefault("entries", {})
entry = entries.setdefault(plugin_id, {})
entry["enabled"] = True
config = entry.setdefault("config", {})
bridge = config.setdefault("bridge", {})
gateway = config.setdefault("gateway", {})

bridge["token"] = os.environ["KIMI_BOT_TOKEN"]
bridge["promptTimeoutMs"] = 1800000

if os.environ.get("KIMIAPI_HOST"):
    bridge["kimiapiHost"] = os.environ["KIMIAPI_HOST"]
if os.environ.get("KIMI_GATEWAY_URL"):
    gateway["url"] = os.environ["KIMI_GATEWAY_URL"]
if os.environ.get("KIMI_GATEWAY_TOKEN"):
    gateway["token"] = os.environ["KIMI_GATEWAY_TOKEN"]
if os.environ.get("KIMI_GATEWAY_AGENT_ID"):
    gateway["agentId"] = os.environ["KIMI_GATEWAY_AGENT_ID"]

config_path.write_text(json.dumps(payload, indent=2) + "\n")
PY
else
    echo "KIMI_BOT_TOKEN not set; skipping Kimi bridge config"
fi

export CI=true
export OPENCLAW_NON_INTERACTIVE=true
export OPENCLAW_HEADLESS="1"
export DEBUG="${DEBUG:-openclaw:*}"
export OPENCLAW_CONFIG_PATH="$OPENCLAW_STATE_DIR/openclaw.json"

probe_gateway_port() {
    python3 - <<'PY'
import os
import socket
import sys

port = int(os.environ["OPENCLAW_PORT"])
targets = [
    (socket.AF_INET, ("127.0.0.1", port)),
    (socket.AF_INET6, ("::1", port, 0, 0)),
]

for family, address in targets:
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        sock.connect(address)
    except OSError:
        sock.close()
        continue
    sock.close()
    sys.exit(0)

sys.exit(1)
PY
}

GATEWAY_LOG_PATH="/tmp/openclaw_gateway.log"
rm -f "$GATEWAY_LOG_PATH"

echo "Starting OpenClaw gateway"
openclaw gateway \
    --port "${OPENCLAW_PORT}" \
    --bind "loopback" \
    --allow-unconfigured \
    --verbose >"$GATEWAY_LOG_PATH" 2>&1 &
GATEWAY_PID=$!

cleanup() {
    if kill -0 "${GATEWAY_PID:-0}" 2>/dev/null; then
        kill "${GATEWAY_PID}" 2>/dev/null || true
    fi
}
trap cleanup EXIT

for _ in $(seq 1 120); do
    if probe_gateway_port; then
        echo "OpenClaw gateway is listening"
        nginx -c /tmp/nginx.conf
        echo "nginx proxy is up"
        wait "$GATEWAY_PID"
        exit $?
    fi

    if ! kill -0 "$GATEWAY_PID" 2>/dev/null; then
        echo "OpenClaw gateway exited before binding"
        sed -n '1,200p' "$GATEWAY_LOG_PATH" || true
        exit 1
    fi

    sleep 2
done

echo "OpenClaw gateway failed to bind before timeout"
sed -n '1,200p' "$GATEWAY_LOG_PATH" || true
ss -ltn || true
exit 1
