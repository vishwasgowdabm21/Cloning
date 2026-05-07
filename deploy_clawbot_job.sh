#!/bin/bash
# deploy_clawbot_job.sh
# Builds the Claw Bot cloud image and creates/updates the Cloud Run Job.
# Run once to deploy; then use trigger_cloud_render.py to execute jobs.
set -euo pipefail

export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"

PROJECT_ID="${PROJECT_ID:-cogent-genre-488914-u2}"
REGION="${REGION:-us-central1}"
JOB_NAME="${JOB_NAME:-clawbot-render-job}"
IMAGE_NAME="${IMAGE_NAME:-clawbot-renderer}"
IMAGE_TAG="${IMAGE_TAG:-v1}"
IMAGE="gcr.io/${PROJECT_ID}/${IMAGE_NAME}:${IMAGE_TAG}"
SERVICE_ACCOUNT="${SERVICE_ACCOUNT:-1020828055223-compute@developer.gserviceaccount.com}"
RENDER_BUCKET="${RENDER_BUCKET:-${PROJECT_ID}-renders}"

echo "🤖 Claw Bot Cloud Deploy"
echo "   Project : ${PROJECT_ID}"
echo "   Region  : ${REGION}"
echo "   Job     : ${JOB_NAME}"
echo "   Image   : ${IMAGE}"
echo ""

gcloud config set project "${PROJECT_ID}" 2>&1 | grep -v "lacks an 'environment' tag" || true

echo "🔧 Enabling required APIs..."
gcloud services enable \
  cloudbuild.googleapis.com \
  run.googleapis.com \
  secretmanager.googleapis.com \
  containerregistry.googleapis.com \
  storage.googleapis.com \
  --project "${PROJECT_ID}" \
  --quiet >/dev/null

echo "🏗️  Building image (this takes ~10-15 min first time)..."
gcloud builds submit . \
  --project "${PROJECT_ID}" \
  --config cloudbuild-clawbot.yaml \
  --substitutions "_IMAGE_NAME=${IMAGE_NAME},_IMAGE_TAG=${IMAGE_TAG}"

echo "🪪 Granting GCS + Secret access to service account..."
for role in roles/secretmanager.secretAccessor roles/storage.objectAdmin; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SERVICE_ACCOUNT}" \
    --role="${role}" \
    --quiet >/dev/null 2>&1 || true
done

# Env vars baked into the job (can be overridden per execution via --update-env-vars)
BASE_ENV="RENDER_BUCKET=${RENDER_BUCKET},PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium,BROWSER_EXECUTABLE_PATH=/usr/bin/chromium"

# Secrets to inject from Secret Manager (create these once via gcloud secrets create)
# If secrets don't exist yet, the job will fall back to env vars set per execution.
SECRETS_ARG=""
for secret_name in nvidia-api-key elevenlabs-api-key pexels-api-key; do
  if gcloud secrets describe "${secret_name}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
    case "${secret_name}" in
      nvidia-api-key)     SECRETS_ARG="${SECRETS_ARG:+${SECRETS_ARG},}NVIDIA_API_KEY=${secret_name}:latest" ;;
      elevenlabs-api-key) SECRETS_ARG="${SECRETS_ARG:+${SECRETS_ARG},}ELEVENLABS_API_KEY=${secret_name}:latest" ;;
      pexels-api-key)     SECRETS_ARG="${SECRETS_ARG:+${SECRETS_ARG},}PEXELS_API_KEY=${secret_name}:latest" ;;
    esac
  fi
done

CREATE_OR_UPDATE_ARGS=(
  --project "${PROJECT_ID}"
  --region "${REGION}"
  --image "${IMAGE}"
  --service-account "${SERVICE_ACCOUNT}"
  --cpu 8
  --memory 16Gi
  --task-timeout 7200
  --set-env-vars "${BASE_ENV}"
  --max-retries 0
)
[[ -n "${SECRETS_ARG}" ]] && CREATE_OR_UPDATE_ARGS+=(--set-secrets "${SECRETS_ARG}")

if gcloud run jobs describe "${JOB_NAME}" --region "${REGION}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  echo "♻️  Updating existing Cloud Run job..."
  gcloud run jobs update "${JOB_NAME}" "${CREATE_OR_UPDATE_ARGS[@]}"
else
  echo "🚀 Creating Cloud Run job..."
  gcloud run jobs create "${JOB_NAME}" "${CREATE_OR_UPDATE_ARGS[@]}"
fi

echo ""
echo "✅ Job deployed: ${JOB_NAME}"
echo ""
echo "To run a job:"
echo "  python3 trigger_cloud_render.py --topic 'BoJack Horseman' --audio /path/to/audio.mp3 --duration 815"
echo ""
echo "Or manually:"
echo "  gcloud run jobs execute ${JOB_NAME} --region ${REGION} \\"
echo "    --update-env-vars 'TOPIC=BoJack Horseman,DURATION=815'"
