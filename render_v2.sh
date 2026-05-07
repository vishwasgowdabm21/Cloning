#!/bin/bash
set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-cogent-genre-488914-u2}"
BUCKET="gs://${RENDER_BUCKET:-${PROJECT_ID}-renders}"
OUTPUT_FILE="${RENDER_OUTPUT_FILE:-helios_render.mp4}"
DURATION_SEC="${RENDER_DURATION_SEC:-60}"
RENDER_TITLE="${RENDER_TITLE:-ClawBot Helios Render}"

echo "=== ☀️ CLAWBOT V2 ENGINE (HELIOS MODE) ==="
echo "🎬 Rendering browser-native motion piece..."
echo "   Project : ${PROJECT_ID}"
echo "   Output  : ${OUTPUT_FILE}"
echo "   Bucket  : ${BUCKET}"
echo "   Runtime : ${DURATION_SEC}s"
echo "   Title   : ${RENDER_TITLE}"

# Step 1: Run the V2 Engine
# This uses Playwright-Chromium (native) and CDP to drive animations
python3 /app/helios_v2_engine.py

echo "✅ V2 Render complete."
