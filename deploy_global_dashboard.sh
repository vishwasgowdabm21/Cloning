#!/bin/bash
set -euo pipefail

export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
PROJECT_ID="cogent-genre-488914-u2"
REGION="us-central1"
SERVICE_NAME="claw-dashboard"
IMAGE="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"
ACCESS_MODE="${ACCESS_MODE:-private}"
RENDER_JOB_NAME="${RENDER_JOB_NAME:-iran-render-job}"
RENDER_BUCKET="${RENDER_BUCKET:-${PROJECT_ID}-renders}"
FACTORY_ENV_VARS="FACTORY_GCP_PROJECT=${PROJECT_ID},FACTORY_GCP_REGION=${REGION},FACTORY_RENDER_JOB=${RENDER_JOB_NAME},FACTORY_RENDER_BUCKET=${RENDER_BUCKET},FACTORY_DASHBOARD_SERVICE=${SERVICE_NAME},FACTORY_BRAIN_SERVICE=clawbot-brain"

echo "🌐 Claw Dashboard Deploy"
echo "   Project : ${PROJECT_ID}"
echo "   Region  : ${REGION}"
echo "   Service : ${SERVICE_NAME}"
echo "   Access  : ${ACCESS_MODE}"
echo "   Render  : ${RENDER_JOB_NAME}"

echo "📌 Setting GCP project..."
gcloud config set project "${PROJECT_ID}" 2>&1 | grep -v "lacks an 'environment' tag" || true

echo "🏗️  Building dashboard image..."
gcloud builds submit . \
  --config cloudbuild-dashboard.yaml

echo "🚀 Deploying dashboard to Cloud Run..."
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE}" \
  --platform managed \
  --region "${REGION}" \
  --memory 512Mi \
  --cpu 1 \
  --timeout 300 \
  --max-instances 3 \
  --set-env-vars "${FACTORY_ENV_VARS}" \
  --no-allow-unauthenticated \
  --quiet 2>&1 | grep -v "Setting IAM policy" || true

if [[ "${ACCESS_MODE}" == "public" ]]; then
  echo "🔓 Applying public invoker IAM binding..."
  gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
    --region="${REGION}" \
    --member=allUsers \
    --role=roles/run.invoker \
    --quiet 2>/dev/null || \
  gcloud beta run services add-iam-policy-binding \
    --region="${REGION}" \
    --member=allUsers \
    --role=roles/run.invoker \
    "${SERVICE_NAME}" \
    --quiet 2>/dev/null || \
  echo "⚠️  IAM binding failed — org policy likely blocks public access."
else
  echo "🔐 Leaving dashboard private. Use an identity token to access it."
fi

SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --format "value(status.url)")

echo "✅ Dashboard deploy complete"
echo "   URL: ${SERVICE_URL}"
if [[ "${ACCESS_MODE}" != "public" ]]; then
  echo "   Auth test:"
  echo "   TOKEN=\$(gcloud auth print-identity-token)"
  echo "   curl -H \"Authorization: Bearer \$TOKEN\" ${SERVICE_URL}/"
fi
