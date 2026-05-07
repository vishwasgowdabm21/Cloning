#!/bin/sh
set -x  # Trace everything

export NODE_OPTIONS="--max-old-space-size=3072"
CLOUD_PORT="${PORT:-8080}"
OPENCLAW_PORT=18789

echo "🦞 OpenClaw GCP — Starting up (4GB RAM mode)"

# ── Prepare Writable State Dir ────────────────────────────────────────────────
# Config has hardcoded /root/.openclaw paths, so we symlink /root/.openclaw → /tmp/openclaw
echo "📂 Preparing writable state dir via symlink..."
mkdir -p /tmp/openclaw /tmp/nginx_logs /tmp/nginx_body
if [ -d "/root/.openclaw" ]; then
    cp -r /root/.openclaw/* /tmp/openclaw/
    rm -rf /root/.openclaw
fi
ln -s /tmp/openclaw /root/.openclaw
export OPENCLAW_STATE_DIR=/root/.openclaw
chmod -R 777 /tmp/openclaw

# ── Nginx ──────────────────────────────────────────────────────────────────
# ... (nginx config is the same)
cat > /tmp/nginx.conf << NGINX_EOF
worker_processes 1;
pid /tmp/nginx.pid;
events { worker_connections 256; }
http {
    access_log /tmp/nginx_logs/access.log;
    client_body_temp_path /tmp/nginx_body;
    server {
        listen ${CLOUD_PORT};
        location / {
            proxy_pass http://127.0.0.1:${OPENCLAW_PORT};
            proxy_http_version 1.1;
            proxy_set_header Upgrade \$http_upgrade;
            proxy_set_header Connection \$http_connection;
            proxy_set_header Host \$host;
        }
    }
}
NGINX_EOF

nginx -c /tmp/nginx.conf
echo "✅ nginx is up"

# ── OpenClaw ──────────────────────────────────────────────────────────────
export CI=true
export OPENCLAW_NON_INTERACTIVE=true
export OPENCLAW_HEADLESS="1"
export DEBUG="openclaw:*"

echo "🚀 Starting OpenClaw..."
node /usr/local/bin/openclaw gateway run \
    --port "${OPENCLAW_PORT}" \
    --bind "lan" \
    --allow-unconfigured \
    --log-level "info" \
    2>&1

EXIT_CODE=$?
echo "❌ openclaw exited with code ${EXIT_CODE}"
exit ${EXIT_CODE}
