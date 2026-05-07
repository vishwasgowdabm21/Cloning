#!/bin/bash
# setup_cloud.sh — Run ONCE. Grants every permission, stores every secret,
# enables every API. After this you never see an IAM error again.
set -euo pipefail

export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
PROJECT_ID="cogent-genre-488914-u2"
SA="1020828055223-compute@developer.gserviceaccount.com"
BUCKET="${PROJECT_ID}-renders"

echo ""
echo "🔧 Claw Bot — One-time cloud setup"
echo "   Project: ${PROJECT_ID}"
echo ""

gcloud config set project "${PROJECT_ID}" --quiet 2>/dev/null || true

echo "▶  Enabling APIs..."
gcloud services enable \
  cloudbuild.googleapis.com \
  run.googleapis.com \
  secretmanager.googleapis.com \
  containerregistry.googleapis.com \
  storage.googleapis.com \
  logging.googleapis.com \
  --project "${PROJECT_ID}" --quiet

echo "▶  Granting service account ALL required roles..."
ROLES=(
  roles/storage.objectAdmin
  roles/secretmanager.secretAccessor
  roles/run.invoker
  roles/logging.logWriter
  roles/artifactregistry.reader
)
for role in "${ROLES[@]}"; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SA}" --role="${role}" --quiet 2>/dev/null || true
  echo "   ✓ ${role}"
done

echo "▶  Creating GCS render bucket (if missing)..."
gcloud storage buckets create "gs://${BUCKET}" \
  --project "${PROJECT_ID}" --location=us-central1 2>/dev/null || echo "   (already exists)"

echo "▶  Storing secrets (your API keys)..."

store_secret() {
  local name="$1" value="$2"
  if gcloud secrets describe "${name}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
    echo "${value}" | gcloud secrets versions add "${name}" \
      --project "${PROJECT_ID}" --data-file=- --quiet 2>/dev/null
  else
    echo "${value}" | gcloud secrets create "${name}" \
      --project "${PROJECT_ID}" --data-file=- --replication-policy=automatic --quiet
  fi
  echo "   ✓ ${name}"
}

store_secret "nvidia-api-key"     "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"
store_secret "nvidia-api-key-2"   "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"
store_secret "elevenlabs-api-key" "sk_pq3db4rz4lp4tsmqlslvrfbj0o4eur9onpo1efy52j5jorha"
store_secret "pexels-api-key"     "mAHHY5uwBoq2o0OgkO1qLXCiIo6dUHhPigP1fBMuGzB2NS7cDxUTaE1U"
store_secret "google-api-key"     "AIzaSyCL_3mR6BHwTMp3TijLXrNNbXko1LSpAZ8"

echo ""
echo "✅ Setup complete. You're good to go."
echo "   Next: bash deploy_clawbot_job.sh   (builds the Docker image, ~15 min)"
echo "   Then: ./claw \"Your Topic\" audio.mp3"
echo ""
