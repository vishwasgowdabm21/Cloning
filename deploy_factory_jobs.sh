#!/bin/bash
set -euo pipefail

export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"

PROJECT_ID="cogent-genre-488914-u2"
REGION="us-central1"
IMAGE="gcr.io/${PROJECT_ID}/claw-factory-worker"
BUCKET="${PROJECT_ID}-renders"
DASHBOARD_URL="https://claw-dashboard-1020828055223.us-central1.run.app"
SERVICE_ACCOUNT="1020828055223-compute@developer.gserviceaccount.com"

COMMON_ENV_VARS="GOOGLE_CLOUD_PROJECT=${PROJECT_ID},FACTORY_GCP_PROJECT=${PROJECT_ID},FACTORY_RENDER_BUCKET=${BUCKET},FACTORY_ARTIFACT_BUCKET=${BUCKET},FACTORY_DASHBOARD_URL=${DASHBOARD_URL},FACTORY_DASHBOARD_SERVICE=claw-dashboard,NVIDIA_NIM_VISION_MODEL=meta/llama-3.2-90b-vision-instruct"
SECRET_VARS="NVIDIA_API_KEY=nvidia-api-key:latest,NVIDIA_API_KEY_2=nvidia-api-key-2:latest,NVIDIA_NIM_BASE_URL=nvidia-nim-base-url:latest,NVIDIA_NIM_MODEL=nvidia-nim-model:latest"

echo "🏗️  Building factory worker image..."
gcloud config set project "${PROJECT_ID}" 2>&1 | grep -v "lacks an 'environment' tag" || true
gcloud builds submit . --config cloudbuild-factory-worker.yaml

echo "🔐 Ensuring worker can invoke the private dashboard..."
gcloud run services add-iam-policy-binding claw-dashboard \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --member "serviceAccount:${SERVICE_ACCOUNT}" \
  --role roles/run.invoker \
  --quiet >/dev/null

deploy_job() {
  local job_name="$1"
  local default_args="$2"

  echo "🚀 Deploying ${job_name}..."
  if gcloud run jobs describe "${job_name}" --region "${REGION}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud run jobs update "${job_name}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --image "${IMAGE}" \
      --cpu 2 \
      --memory 4Gi \
      --max-retries 0 \
      --task-timeout 3600 \
      --service-account "${SERVICE_ACCOUNT}" \
      --set-env-vars "${COMMON_ENV_VARS}" \
      --set-secrets "${SECRET_VARS}" \
      --args="${default_args}" \
      --quiet
  else
    gcloud run jobs create "${job_name}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --image "${IMAGE}" \
      --cpu 2 \
      --memory 4Gi \
      --max-retries 0 \
      --task-timeout 3600 \
      --service-account "${SERVICE_ACCOUNT}" \
      --set-env-vars "${COMMON_ENV_VARS}" \
      --set-secrets "${SECRET_VARS}" \
      --args="${default_args}" \
      --quiet
  fi
}

deploy_job "factory-community-job" "--run-id=bootstrap,community-scan"
deploy_job "factory-creator-intel-job" "--run-id=bootstrap,creator-intel,--creator-url=https://www.youtube.com/@JohnnyHarris"
deploy_job "factory-writer-job" "--run-id=bootstrap,--topic=Bootstrap,writer-room"
deploy_job "factory-edit-job" "--run-id=bootstrap,--topic=Bootstrap,edit-plan,--no-vision-asset-annotate"

echo "✅ Factory jobs deployed."
gcloud run jobs list --project "${PROJECT_ID}" --region "${REGION}"
