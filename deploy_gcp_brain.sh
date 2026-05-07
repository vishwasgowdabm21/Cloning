#!/bin/bash
set -euo pipefail

export PATH="/opt/homebrew/bin:$PATH"
export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
PROJECT_ID="${PROJECT_ID:-cogent-genre-488914-u2}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-clawbot-brain}"
IMAGE_NAME="${IMAGE_NAME:-clawbot-brain}"
IMAGE="gcr.io/${PROJECT_ID}/${IMAGE_NAME}"
ACCESS_MODE="${ACCESS_MODE:-private}"
MIN_INSTANCES="${MIN_INSTANCES:-1}"
MAX_INSTANCES="${MAX_INSTANCES:-1}"
TELEGRAM_MODE="${TELEGRAM_MODE:-polling}"
TELEGRAM_MEDIA_BUCKET="${TELEGRAM_MEDIA_BUCKET:-${PROJECT_ID}-renders}"
TELEGRAM_MEDIA_PREFIX="${TELEGRAM_MEDIA_PREFIX:-telegram_media}"
TELEGRAM_STATE_PREFIX="${TELEGRAM_STATE_PREFIX:-telegram_state/${SERVICE_NAME}}"
CLAWBOT_DASHBOARD_URL="${CLAWBOT_DASHBOARD_URL:-https://claw-dashboard-vx4u3uka2a-uc.a.run.app}"
OPENCLAW_INVOKER_SERVICE_ACCOUNT="${OPENCLAW_INVOKER_SERVICE_ACCOUNT:-1020828055223-compute@developer.gserviceaccount.com}"

echo "🧠 ClawBot Brain Deploy"
echo "   Project : ${PROJECT_ID}"
echo "   Region  : ${REGION}"
echo "   Service : ${SERVICE_NAME}"
echo "   Image   : ${IMAGE}"
echo "   Access  : ${ACCESS_MODE}"

gcloud config set project "${PROJECT_ID}" 2>&1 | grep -v "lacks an 'environment' tag" || true

echo "🏗️  Building ClawBot image..."
gcloud builds submit . \
  --config cloudbuild-brain.yaml

# --- Env vars for secrets (set these in your shell before deploying) ---
# Required: TELEGRAM_BOT_TOKEN, NVIDIA_API_KEY
# Optional: TELEGRAM_ALLOWED_CHAT_IDS, NIM_CHAT_MODEL, NIM_REASONING_MODEL, etc.
ENV_VARS="TELEGRAM_BOT_TOKEN=${TELEGRAM_BOT_TOKEN:-}"
ENV_VARS="${ENV_VARS},NVIDIA_API_KEY=${NVIDIA_API_KEY:-}"
ENV_VARS="${ENV_VARS},NVIDIA_NIM_BASE_URL=${NVIDIA_NIM_BASE_URL:-https://integrate.api.nvidia.com/v1}"
[ -n "${TELEGRAM_ALLOWED_CHAT_IDS:-}" ] && ENV_VARS="${ENV_VARS},TELEGRAM_ALLOWED_CHAT_IDS=${TELEGRAM_ALLOWED_CHAT_IDS}"
[ -n "${NIM_CHAT_MODEL:-}" ] && ENV_VARS="${ENV_VARS},NIM_CHAT_MODEL=${NIM_CHAT_MODEL}"
[ -n "${NIM_REASONING_MODEL:-}" ] && ENV_VARS="${ENV_VARS},NIM_REASONING_MODEL=${NIM_REASONING_MODEL}"
[ -n "${NIM_CREATIVE_MODEL:-}" ] && ENV_VARS="${ENV_VARS},NIM_CREATIVE_MODEL=${NIM_CREATIVE_MODEL}"
[ -n "${NIM_VISION_MODEL:-}" ] && ENV_VARS="${ENV_VARS},NIM_VISION_MODEL=${NIM_VISION_MODEL}"
[ -n "${NIM_FALLBACK_MODEL:-}" ] && ENV_VARS="${ENV_VARS},NIM_FALLBACK_MODEL=${NIM_FALLBACK_MODEL}"
[ -n "${TELEGRAM_DOWNLOAD_LIMIT_MB:-}" ] && ENV_VARS="${ENV_VARS},TELEGRAM_DOWNLOAD_LIMIT_MB=${TELEGRAM_DOWNLOAD_LIMIT_MB}"
[ -n "${TELEGRAM_SIGNED_URL_TTL_MIN:-}" ] && ENV_VARS="${ENV_VARS},TELEGRAM_SIGNED_URL_TTL_MIN=${TELEGRAM_SIGNED_URL_TTL_MIN}"
[ -n "${TELEGRAM_HISTORY_TURNS:-}" ] && ENV_VARS="${ENV_VARS},TELEGRAM_HISTORY_TURNS=${TELEGRAM_HISTORY_TURNS}"
[ -n "${TELEGRAM_HISTORY_CHARS:-}" ] && ENV_VARS="${ENV_VARS},TELEGRAM_HISTORY_CHARS=${TELEGRAM_HISTORY_CHARS}"
ENV_VARS="${ENV_VARS},TELEGRAM_MODE=${TELEGRAM_MODE}"
ENV_VARS="${ENV_VARS},TELEGRAM_MEDIA_BUCKET=${TELEGRAM_MEDIA_BUCKET},TELEGRAM_MEDIA_PREFIX=${TELEGRAM_MEDIA_PREFIX}"
ENV_VARS="${ENV_VARS},TELEGRAM_STATE_PREFIX=${TELEGRAM_STATE_PREFIX},CLAWBOT_DASHBOARD_URL=${CLAWBOT_DASHBOARD_URL}"
ENV_VARS="${ENV_VARS},BOJACK_INDEX_PATH=/app/research-agents/output/bojack/bojack_timeline_index.json"

echo "🚀 Deploying brain to Cloud Run..."
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE}" \
  --platform managed \
  --region "${REGION}" \
  --memory 1Gi \
  --cpu 1 \
  --min-instances "${MIN_INSTANCES}" \
  --max-instances "${MAX_INSTANCES}" \
  --no-cpu-throttling \
  --set-env-vars "${ENV_VARS}" \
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
  echo "🔐 Leaving brain private. Use an identity token to access it."
fi

if [[ -n "${OPENCLAW_INVOKER_SERVICE_ACCOUNT}" ]]; then
  echo "🤝 Granting private invoke access to ${OPENCLAW_INVOKER_SERVICE_ACCOUNT}..."
  gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
    --region="${REGION}" \
    --member="serviceAccount:${OPENCLAW_INVOKER_SERVICE_ACCOUNT}" \
    --role=roles/run.invoker \
    --quiet >/dev/null 2>&1 || \
  echo "⚠️  Could not bind run.invoker for ${OPENCLAW_INVOKER_SERVICE_ACCOUNT}."
fi

SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --format "value(status.url)")

echo "✅ Deployment complete."
echo "   URL: ${SERVICE_URL}"

# --- Register Telegram webhook ---
if [[ -n "${TELEGRAM_BOT_TOKEN:-}" ]]; then
  if [[ "${ACCESS_MODE}" == "public" ]]; then
    echo "🔗 Registering Telegram webhook..."
    curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
      -H 'Content-Type: application/json' \
      -d "{\"url\": \"${SERVICE_URL}/webhook\", \"allowed_updates\": [\"message\"]}" | python3 -m json.tool
  else
    echo "⚠️  Brain is private. To register webhook, make it public or use an auth proxy."
    echo "   Manual webhook setup:"
    echo "   curl -X POST 'https://api.telegram.org/bot<TOKEN>/setWebhook' \\"
    echo "     -d '{\"url\": \"${SERVICE_URL}/webhook\"}'"
  fi
else
  echo "⚠️  TELEGRAM_BOT_TOKEN not set — skipping webhook registration."
fi

if [[ "${ACCESS_MODE}" != "public" ]]; then
  echo ""
  echo "   Auth test:"
  echo "   TOKEN=\$(gcloud auth print-identity-token)"
  echo "   curl -H \"Authorization: Bearer \$TOKEN\" ${SERVICE_URL}/health"
fi
