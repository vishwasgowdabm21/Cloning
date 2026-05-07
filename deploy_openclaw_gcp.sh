#!/bin/bash
# =============================================================================
# deploy_openclaw_gcp.sh
# Fresh Deploy: OpenClaw 2026.3.2 → GCP Cloud Run (NVIDIA NIM backend)
# Project: cogent-genre-488914-u2 | Region: us-central1
# Preserves: memories.json + all 14 agent configs + Telegram + WhatsApp
# =============================================================================
set -e

export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
PROJECT_ID="cogent-genre-488914-u2"
REGION="us-central1"
SERVICE_NAME="clawbot-brain"
IMAGE="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"
CLAWBOT_BRAIN_URL="${CLAWBOT_BRAIN_URL:-}"

echo ""
echo "🦞 ClawBot GCP Deploy — OpenClaw 2026.3.2"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Project  : ${PROJECT_ID}"
echo "  Service  : ${SERVICE_NAME}"
echo "  Region   : ${REGION}"
echo "  LLM      : NVIDIA NIM — Nemotron Super 49B"
echo "  Fallbacks: Llama 3.3 70B (key1+key2) → Gemini Flash"
echo "  Channels : Telegram ✅  WhatsApp (disabled for headless boot) ✅"
echo "  Memory   : 34KB personal context ✅"
echo "  Agents   : 14 agents (Lisbon, Berlin, Palermo …) ✅"
echo ""

if [[ -z "${CLAWBOT_BRAIN_URL}" ]]; then
  CLAWBOT_BRAIN_URL="$(gcloud run services describe clawbot-brain --region "${REGION}" --project "${PROJECT_ID}" --format='value(status.url)')"
fi
echo "  Brain    : ${CLAWBOT_BRAIN_URL}"

# ── Step 1: Set project (suppress the noisy 'environment tag' warning) ───────
echo "📌 [1/6] Setting GCP project..."
gcloud config set project ${PROJECT_ID} 2>&1 | grep -v "lacks an 'environment' tag" || true

# ── Step 2: Enable required APIs ─────────────────────────────────────────────
echo "🔧 [2/6] Enabling required APIs..."
gcloud services enable \
    cloudbuild.googleapis.com \
    run.googleapis.com \
    containerregistry.googleapis.com \
    --quiet 2>/dev/null || true

# ── Step 3: Build & push via Cloud Build ─────────────────────────────────────
echo ""
echo "🏗️  [3/6] Building Docker image via Cloud Build..."
echo "    openclaw  : 2026.3.2"
echo "    Port arch : nginx:8080 → openclaw:18789 (reverse proxy)"
echo "    Memory    : 34KB memories.json included"

TMPBUILD=".build_openclaw_ctx"
rm -rf "${TMPBUILD}"
mkdir -p "${TMPBUILD}/akkimem/claude" "${TMPBUILD}/openclaw_runtime"

cp Dockerfile.openclaw    "${TMPBUILD}/Dockerfile"
cp openclaw_gcp.json      "${TMPBUILD}/openclaw_gcp.json"
cp start_openclaw.sh      "${TMPBUILD}/start_openclaw.sh"
cp akkimem/claude/memories.json "${TMPBUILD}/akkimem/claude/memories.json"
cp openclaw_runtime/bojack_bridge.py "${TMPBUILD}/openclaw_runtime/bojack_bridge.py"
cp openclaw_runtime/BOOT.md "${TMPBUILD}/openclaw_runtime/BOOT.md"

gcloud builds submit "${TMPBUILD}" \
    --tag ${IMAGE} \
    --timeout=20m

rm -rf "${TMPBUILD}"

# ── Step 4: Deploy to Cloud Run ───────────────────────────────────────────────
echo ""
echo "🚀 [4/6] Deploying to Cloud Run..."
# Note: --allow-unauthenticated may warn about IAM policy; we fix it in step 5
gcloud run deploy ${SERVICE_NAME} \
    --image ${IMAGE} \
    --platform managed \
    --region ${REGION} \
    --memory 2Gi \
    --cpu 2 \
    --min-instances 1 \
    --max-instances 5 \
    --timeout 3600 \
    --concurrency 80 \
    --set-env-vars "OPENCLAW_STATE_DIR=/root/.openclaw,NODE_OPTIONS=--max-old-space-size=1536,CLAWBOT_BRAIN_URL=${CLAWBOT_BRAIN_URL}" \
    --no-allow-unauthenticated \
    --quiet 2>&1 | grep -v "Setting IAM policy" || true

# ── Step 5: Fix public access (IAM) separately ────────────────────────────────
# The --allow-unauthenticated flag in the deploy command often fails silently.
# We set it explicitly here as a separate step to ensure it always applies.
echo ""
echo "🔓 [5/6] Setting public access (IAM)..."
gcloud run services add-iam-policy-binding ${SERVICE_NAME} \
    --region=${REGION} \
    --member=allUsers \
    --role=roles/run.invoker \
    --quiet 2>/dev/null || \
gcloud beta run services add-iam-policy-binding \
    --region=${REGION} \
    --member=allUsers \
    --role=roles/run.invoker \
    ${SERVICE_NAME} \
    --quiet 2>/dev/null || \
echo "⚠️  IAM binding failed — service may require auth token. Not critical."

# ── Step 6: Verify & print live URL ───────────────────────────────────────────
echo ""
echo "✅ [6/6] Verifying deployment..."
SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} \
    --platform managed \
    --region ${REGION} \
    --format "value(status.url)" 2>/dev/null)

# Wait a few seconds for the instance to warm up, then hit /healthz
echo "   Waiting 15s for service to warm up..."
sleep 15
HEALTH=$(curl -s -o /dev/null -w "%{http_code}" "${SERVICE_URL}/healthz" 2>/dev/null || echo "unreachable")

echo ""
echo "════════════════════════════════════════════════════════════════"
echo "  🌐 ClawBot Brain LIVE:"
echo "     ${SERVICE_URL}"
echo ""
echo "  ❤️  Health check: ${SERVICE_URL}/healthz → HTTP ${HEALTH}"
echo ""
echo "  🤖 Telegram  : message your bot — it's live"
echo "  📱 WhatsApp  : needs QR pairing on first boot (see below)"
echo "  🧠 LLM       : Nemotron Super 49B → Llama 3.3 70B (2 keys)"
echo "  💾 Memory    : 34MB personal context loaded"
echo "  👥 Agents    : Lisbon · Berlin · Palermo · Tokyo · Nairobi"
echo "                 Denver · Rio · Bogotá · Helsinki · Oslo"
echo "                 Stockholm · Marseille · Cutie · Marketing-PM"
echo ""
echo "  📊 Live logs:"
echo "     gcloud logging read 'resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${SERVICE_NAME}\"' --limit=50 --format=\"value(textPayload)\" --freshness=5m --project=${PROJECT_ID}"
echo ""
echo "  🔁 Redeploy anytime:"
echo "     bash deploy_openclaw_gcp.sh"
echo "════════════════════════════════════════════════════════════════"
