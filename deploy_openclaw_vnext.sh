#!/usr/bin/env bash
set -euo pipefail

export CLOUDSDK_CONFIG="${CLOUDSDK_CONFIG:-/Users/akshaye/Documents/Claw Bot/.gcloud_config}"

PROJECT_ID="${PROJECT_ID:-cogent-genre-488914-u2}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-clawbot-openclaw-vnext}"
IMAGE="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"
ACCESS_MODE="${ACCESS_MODE:-private}"
TMPBUILD=".build_openclaw_vnext_ctx"
SERVICE_ACCOUNT="${SERVICE_ACCOUNT:-1020828055223-compute@developer.gserviceaccount.com}"
CLAWBOT_BRAIN_URL="${CLAWBOT_BRAIN_URL:-}"

SECRET_KIMI_TOKEN="${SECRET_KIMI_TOKEN:-clawbot-kimi-bot-token}"
SECRET_NVIDIA_API_KEY="${SECRET_NVIDIA_API_KEY:-nvidia-api-key}"
SECRET_NVIDIA_API_KEY_2="${SECRET_NVIDIA_API_KEY_2:-nvidia-api-key-2}"
SECRET_GOOGLE_API_KEY="${SECRET_GOOGLE_API_KEY:-clawbot-google-api-key}"
SECRET_HF_TOKEN="${SECRET_HF_TOKEN:-clawbot-hf-token}"
SECRET_ELEVENLABS_API_KEY="${SECRET_ELEVENLABS_API_KEY:-clawbot-elevenlabs-api-key}"

echo "ClawBot OpenClaw vNext deploy"
echo "  Project : ${PROJECT_ID}"
echo "  Region  : ${REGION}"
echo "  Service : ${SERVICE_NAME}"
echo "  Access  : ${ACCESS_MODE}"
echo "  Runtime : ${SERVICE_ACCOUNT}"

gcloud config set project "${PROJECT_ID}" 2>&1 | grep -v "lacks an 'environment' tag" || true

if [[ -z "${CLAWBOT_BRAIN_URL}" ]]; then
  CLAWBOT_BRAIN_URL="$(gcloud run services describe clawbot-brain --region "${REGION}" --project "${PROJECT_ID}" --format='value(status.url)')"
fi
echo "  Brain   : ${CLAWBOT_BRAIN_URL}"

echo "Enabling APIs"
gcloud services enable \
  cloudbuild.googleapis.com \
  run.googleapis.com \
  secretmanager.googleapis.com \
  containerregistry.googleapis.com \
  --project "${PROJECT_ID}" \
  --quiet >/dev/null

echo "Checking required secrets"
for secret_name in \
  "${SECRET_KIMI_TOKEN}" \
  "${SECRET_NVIDIA_API_KEY}" \
  "${SECRET_NVIDIA_API_KEY_2}" \
  "${SECRET_GOOGLE_API_KEY}" \
  "${SECRET_HF_TOKEN}" \
  "${SECRET_ELEVENLABS_API_KEY}"; do
  gcloud secrets describe "${secret_name}" --project "${PROJECT_ID}" >/dev/null
done

echo "Granting secret access to runtime service account"
for secret_name in \
  "${SECRET_KIMI_TOKEN}" \
  "${SECRET_NVIDIA_API_KEY}" \
  "${SECRET_NVIDIA_API_KEY_2}" \
  "${SECRET_GOOGLE_API_KEY}" \
  "${SECRET_HF_TOKEN}" \
  "${SECRET_ELEVENLABS_API_KEY}"; do
  gcloud secrets add-iam-policy-binding "${secret_name}" \
    --project "${PROJECT_ID}" \
    --member="serviceAccount:${SERVICE_ACCOUNT}" \
    --role="roles/secretmanager.secretAccessor" \
    --quiet >/dev/null 2>&1 || true
done

rm -rf "${TMPBUILD}"
mkdir -p "${TMPBUILD}/akkimem/claude" "${TMPBUILD}/openclaw_runtime"

cp Dockerfile.openclaw-vnext "${TMPBUILD}/Dockerfile"
cp openclaw_gcp.json "${TMPBUILD}/openclaw_gcp.json"
cp start_openclaw_vnext.sh "${TMPBUILD}/start_openclaw_vnext.sh"
cp akkimem/claude/memories.json "${TMPBUILD}/akkimem/claude/memories.json"
cp openclaw_runtime/bojack_bridge.py "${TMPBUILD}/openclaw_runtime/bojack_bridge.py"
cp openclaw_runtime/BOOT.md "${TMPBUILD}/openclaw_runtime/BOOT.md"

echo "Building image"
gcloud builds submit "${TMPBUILD}" --tag "${IMAGE}" --project "${PROJECT_ID}" --timeout=20m

rm -rf "${TMPBUILD}"

SECRETS_ARG="KIMI_BOT_TOKEN=${SECRET_KIMI_TOKEN}:latest,NVIDIA_API_KEY=${SECRET_NVIDIA_API_KEY}:latest,NVIDIA_API_KEY_2=${SECRET_NVIDIA_API_KEY_2}:latest,GOOGLE_API_KEY=${SECRET_GOOGLE_API_KEY}:latest,HF_TOKEN=${SECRET_HF_TOKEN}:latest,ELEVENLABS_API_KEY=${SECRET_ELEVENLABS_API_KEY}:latest"
ENV_ARG="OPENCLAW_STATE_DIR=/root/.openclaw,NODE_OPTIONS=--max-old-space-size=1536,KIMI_WITH_SEARCH_PLUGIN=0,CLAWBOT_BRAIN_URL=${CLAWBOT_BRAIN_URL}"

echo "Deploying service"
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE}" \
  --platform managed \
  --region "${REGION}" \
  --service-account "${SERVICE_ACCOUNT}" \
  --memory 2Gi \
  --cpu 2 \
  --min-instances 1 \
  --max-instances 3 \
  --timeout 3600 \
  --concurrency 40 \
  --set-env-vars "${ENV_ARG}" \
  --set-secrets "${SECRETS_ARG}" \
  --no-allow-unauthenticated \
  --quiet 2>&1 | grep -v "Setting IAM policy" || true

if [[ "${ACCESS_MODE}" == "public" ]]; then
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
  echo "Public IAM binding failed; service may still require auth."
fi

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --region "${REGION}" --project "${PROJECT_ID}" --format 'value(status.url)')"

echo "OpenClaw vNext deployed"
echo "  URL: ${SERVICE_URL}"
if [[ "${ACCESS_MODE}" != "public" ]]; then
  echo "  Token test:"
  echo "  TOKEN=\$(gcloud auth print-identity-token)"
  echo "  curl -H \"Authorization: Bearer \$TOKEN\" ${SERVICE_URL}/healthz"
fi
