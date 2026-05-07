#!/bin/bash
set -e

PROJECT_ID="cogent-genre-488914-u2"
BUCKET="gs://${PROJECT_ID}-renders"
OUTPUT_FILE="iran_documentary_final.mp4"

echo "=== ClawBot Cloud Renderer ==="
echo "🎬 Starting Iran documentary render on GCP..."

# Step 1: Generate assets (voiceover + edit_map)
echo "🎙️  Generating voiceover and edit map..."
cd /app/iran-video
python3 generate_iran_assets_full.py

# Step 2: Render with Remotion using system Chromium (no Mac nonsense)
echo "🎞️  Rendering with Remotion (concurrency=4)..."
TMPDIR=/tmp/remotion-tmp
mkdir -p $TMPDIR
npx remotion render src/index.ts VideoEssay out/${OUTPUT_FILE} \
  --concurrency=4 \
  --browser-executable=${BROWSER_EXECUTABLE_PATH} \
  --log=verbose

echo "✅ Render complete. Output: out/${OUTPUT_FILE}"
ls -lh out/${OUTPUT_FILE}

# Step 3: Upload to GCS bucket using Python client (lighter than gcloud CLI)
echo "☁️  Uploading to Cloud Storage bucket..."
cp /app/upload_to_gcs.py .
python3 upload_to_gcs.py ${PROJECT_ID}-renders out/${OUTPUT_FILE} ${OUTPUT_FILE}

PUBLIC_URL="https://storage.googleapis.com/${PROJECT_ID}-renders/${OUTPUT_FILE}"
echo ""
echo "🌐 PUBLIC LINK: ${PUBLIC_URL}"
echo ""
