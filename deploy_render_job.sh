#!/bin/bash
set -euo pipefail

export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"

PROJECT_ID="${PROJECT_ID:-cogent-genre-488914-u2}"
REGION="${REGION:-us-central1}"
JOB_NAME="${JOB_NAME:-iran-render-job}"
IMAGE_NAME="${IMAGE_NAME:-iran-renderer}"
IMAGE_TAG="${IMAGE_TAG:-v8}"
IMAGE="gcr.io/${PROJECT_ID}/${IMAGE_NAME}:${IMAGE_TAG}"
SERVICE_ACCOUNT="${SERVICE_ACCOUNT:-1020828055223-compute@developer.gserviceaccount.com}"
RENDER_BUCKET="${RENDER_BUCKET:-${PROJECT_ID}-renders}"
RENDER_OUTPUT_FILE="${RENDER_OUTPUT_FILE:-helios_render_${IMAGE_TAG}.mp4}"
RENDER_DURATION_SEC="${RENDER_DURATION_SEC:-60}"
RENDER_TITLE="${RENDER_TITLE:-ClawBot Helios Render}"
RENDER_BACKGROUND_URL="${RENDER_BACKGROUND_URL:-https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png}"
EXECUTE_AFTER_DEPLOY="${EXECUTE_AFTER_DEPLOY:-0}"

SECRET_API_KEY="${SECRET_API_KEY:-nvidia-api-key}"
SECRET_API_KEY_2="${SECRET_API_KEY_2:-nvidia-api-key-2}"
SECRET_BASE_URL="${SECRET_BASE_URL:-nvidia-nim-base-url}"
SECRET_MODEL="${SECRET_MODEL:-nvidia-nim-model}"

echo "🎬 Cloud Run renderer deploy"
echo "   Project : ${PROJECT_ID}"
echo "   Region  : ${REGION}"
echo "   Job     : ${JOB_NAME}"
echo "   Image   : ${IMAGE}"

gcloud config set project "${PROJECT_ID}" 2>&1 | grep -v "lacks an 'environment' tag" || true

echo "🔧 Enabling required APIs..."
gcloud services enable \
  cloudbuild.googleapis.com \
  run.googleapis.com \
  secretmanager.googleapis.com \
  containerregistry.googleapis.com \
  --project "${PROJECT_ID}" \
  --quiet >/dev/null

echo "🔐 Verifying required secrets..."
for secret_name in "${SECRET_API_KEY}" "${SECRET_API_KEY_2}" "${SECRET_BASE_URL}" "${SECRET_MODEL}"; do
  gcloud secrets describe "${secret_name}" --project "${PROJECT_ID}" >/dev/null
done

echo "🏗️  Building renderer image..."
gcloud builds submit . \
  --project "${PROJECT_ID}" \
  --config cloudbuild-render.yaml \
  --substitutions "_IMAGE_NAME=${IMAGE_NAME},_IMAGE_TAG=${IMAGE_TAG}" >/dev/null

echo "🪪 Granting secret access to ${SERVICE_ACCOUNT}..."
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SERVICE_ACCOUNT}" \
  --role="roles/secretmanager.secretAccessor" \
  --quiet >/dev/null 2>&1 || true

SECRETS_ARG="NVIDIA_API_KEY=${SECRET_API_KEY}:latest,NVIDIA_API_KEY_2=${SECRET_API_KEY_2}:latest,NVIDIA_NIM_BASE_URL=${SECRET_BASE_URL}:latest,NVIDIA_NIM_MODEL=${SECRET_MODEL}:latest"
ENV_ARG="GOOGLE_CLOUD_PROJECT=${PROJECT_ID},RENDER_BUCKET=${RENDER_BUCKET},RENDER_OUTPUT_FILE=${RENDER_OUTPUT_FILE},RENDER_DURATION_SEC=${RENDER_DURATION_SEC},RENDER_TITLE=${RENDER_TITLE},RENDER_BACKGROUND_URL=${RENDER_BACKGROUND_URL},RENDER_AUDIO_URL=${RENDER_AUDIO_URL:-}"

if gcloud run jobs describe "${JOB_NAME}" --region "${REGION}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  echo "♻️  Updating existing Cloud Run job..."
  gcloud run jobs update "${JOB_NAME}" \
    --project "${PROJECT_ID}" \
    --region "${REGION}" \
    --image "${IMAGE}" \
    --service-account "${SERVICE_ACCOUNT}" \
    --cpu 4 \
    --memory 8Gi \
    --task-timeout 3600 \
    --set-secrets "${SECRETS_ARG}" \
    --set-env-vars "${ENV_ARG}" >/dev/null
else
  echo "🚀 Creating Cloud Run job..."
  gcloud run jobs create "${JOB_NAME}" \
    --project "${PROJECT_ID}" \
    --region "${REGION}" \
    --image "${IMAGE}" \
    --command /app/render_v2.sh \
    --service-account "${SERVICE_ACCOUNT}" \
    --cpu 4 \
    --memory 8Gi \
    --task-timeout 3600 \
    --set-secrets "${SECRETS_ARG}" \
    --set-env-vars "${ENV_ARG}" >/dev/null
fi

echo "✅ Job ready: ${JOB_NAME}"
echo "   Output bucket: gs://${RENDER_BUCKET}/${RENDER_OUTPUT_FILE}"

if [[ "${EXECUTE_AFTER_DEPLOY}" == "1" ]]; then
  echo "▶️  Executing job..."
  gcloud run jobs execute "${JOB_NAME}" \
    --project "${PROJECT_ID}" \
    --region "${REGION}" >/dev/null
  echo "   Execution started."
fi
