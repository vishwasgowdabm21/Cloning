#!/bin/bash
set -euo pipefail

export PATH="/opt/homebrew/bin:$PATH"
export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
PROJECT_ID="${PROJECT_ID:-cogent-genre-488914-u2}"
REGION="${REGION:-us-central1}"
IMAGE="gcr.io/${PROJECT_ID}/lexicon-ingester:latest"

echo "🏛️  Lexicon Cloud Deployment"
echo "   Project: ${PROJECT_ID}"
echo "   Region : ${REGION}"
echo "   Image  : ${IMAGE}"

# Set project
gcloud config set project "${PROJECT_ID}" --quiet || true

# 1. Build & Push
echo "🏗️  Building Lexicon image..."
gcloud builds submit . --config cloudbuild-lexicon.yaml

# 2. Extract Secrets from .env.local
ENV_LOCAL="name-map/.env.local"
if [ ! -f "$ENV_LOCAL" ]; then
    echo "❌ Missing $ENV_LOCAL. Please ensure keys are present."
    exit 1
fi

EXTRACT_KEY() {
    grep "^$1=" "$ENV_LOCAL" | cut -d'=' -f2 | sed 's/^"//;s/"$//'
}

NVIDIA_KEY=$(EXTRACT_KEY "NVIDIA_API_KEY")
PINECONE_KEY=$(EXTRACT_KEY "PINECONE_API_KEY")
PINECONE_HOST=$(EXTRACT_KEY "PINECONE_HOST")

if [ -z "$NVIDIA_KEY" ] || [ -z "$PINECONE_KEY" ] || [ -z "$PINECONE_HOST" ]; then
    echo "❌ Vital keys missing from $ENV_LOCAL"
    exit 1
fi

ENV_VARS="NVIDIA_API_KEY=${NVIDIA_KEY},PINECONE_API_KEY=${PINECONE_KEY},PINECONE_HOST=${PINECONE_HOST}"

DEPLOY_JOB() {
    local JOB_NAME=$1
    local SCRIPT=$2
    echo "🚀 Deploying Job: ${JOB_NAME}..."
    
    # Try to create, update if exists
    gcloud run jobs deploy "${JOB_NAME}" \
      --image "${IMAGE}" \
      --tasks 1 \
      --cpu 1 \
      --memory 512Mi \
      --region "${REGION}" \
      --set-env-vars "${ENV_VARS}" \
      --command "node" \
      --args "${SCRIPT}" \
      --max-retries 0 \
      --task-timeout 3600 \
      --quiet || \
    gcloud run jobs replace "${JOB_NAME}" --quiet # Fallback if update signature differs
}

# Deploy the 3 core cognitive workers
DEPLOY_JOB "lexicon-crawler" "scripts/crawler.js"
DEPLOY_JOB "lexicon-culture" "scripts/culture_ingester.js"
DEPLOY_JOB "lexicon-deep-reader" "scripts/deep_reader.js"

echo ""
echo "✅ All Lexicon Ingesters deployed to GCP Cloud Run Jobs."
echo "   You can run them manually with: gcloud run jobs execute <job-name>"
echo "   Example: gcloud run jobs execute lexicon-culture --region ${REGION}"
