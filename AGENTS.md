# AGENTS.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

## Project Overview

Claw Bot is an autonomous AI-native media factory that programmatically researches, scripts, edits, and renders documentary-grade video essays. It uses a "Brain-and-Body" hybrid cloud architecture:

- **Brain (GCP Cloud Run):** Telegram bot (`brain_server.py`), web scraping, multi-agent research orchestration, dashboard UI
- **Body (Azure GPUs / GCP Jobs):** Generative B-roll via NVIDIA NIM Flux, vision-based QA, Remotion parallel rendering

All video production is code-native using Remotion/React. No manual clip editing.

## Key Environment Variables

- `NVIDIA_API_KEY` — Required for all NIM LLM/vision/image calls
- `NVIDIA_NIM_BASE_URL` — Defaults to `https://integrate.api.nvidia.com/v1`
- `TELEGRAM_BOT_TOKEN` — For the brain server Telegram webhook
- `AZURE_SUBSCRIPTION_ID` — For Azure cost guard
- `CLOUDSDK_CONFIG` — Points to `.gcloud_config` in repo root for GCP CLI
- `CLAW_MEMORY_DB_PATH` — SQLite path for persistent memory (defaults to `dashboard/data/second_brain.db`)

NIM model routing env vars: `NIM_CHAT_MODEL`, `NIM_REASONING_MODEL`, `NIM_CREATIVE_MODEL`, `NIM_VISION_MODEL`, `NIM_FALLBACK_MODEL`.

## Python Environments

There are **two separate virtualenvs**:

- `venv/` — Used by the dashboard server (`dashboard/server.py`). Needs `fastapi`, `uvicorn`, `google-cloud-storage`.
- `.venv/` — Used by research agents and the video studio. Needs `openai`, `playwright`, `praw`, `rich`, etc.

Requirements files are split by service:
- `requirements_brain.txt` — Brain server (FastAPI + NIM)
- `requirements_dashboard.txt` — Dashboard server
- `requirements_factory_worker.txt` — Factory Cloud Run jobs
- `research-agents/requirements.txt` — Research agent swarm

## Common Commands

### Dashboard (Second Brain UI)
```bash
bash start_second_brain.sh            # Starts on http://127.0.0.1:8000
```
The startup script auto-detects `.venv/` or `venv/` and sources `research-agents/.env`.

### Research Pipeline
```bash
# Run multi-agent research swarm (configured via research-agents/research_config.json)
python research-agents/run_deep_reddit.py --topic "Your Topic"

# Run orchestrator directly
python research-agents/orchestrator.py
```

### Video Studio (NIM Editing Brain + Visual Lab)
```bash
# Generate edit manifest from script + assets
python research-agents/video_studio/nim_editing_brain.py plan \
  --title "Episode Title" \
  --script-path notes/script.txt \
  --public-dir mobster-video/public \
  --assets-dir mobster-video/public/images \
  --audio-path path/to/narration.mp3 \
  --output-manifest mobster-video/public/manifests/generated_manifest.json \
  --output-report research-agents/output/production/editing_brain_plan.json

# Vision QA review of rendered video
python research-agents/video_studio/nim_editing_brain.py review \
  --video-path mobster-video/out/scrapbook.mp4

# Generate B-roll images via NIM Flux
python research-agents/video_studio/nim_visual_lab.py generate \
  --output-dir mobster-video/public/generated \
  --prompts-file notes/visual_prompts.txt

# Background removal for scrapbook cutouts
python research-agents/video_studio/nim_visual_lab.py cutout \
  --input-dir mobster-video/public/generated \
  --output-dir mobster-video/public/cutouts
```

### Remotion Rendering (local)
```bash
cd mobster-video
npm run dev                           # Remotion Studio preview
npm run render:scrapbook              # Render ScrapbookDocuEssay composition
npm run render:scrapbook:manifest     # Render with generated manifest props
```

### Factory Pipeline (Cloud Run Jobs)
```bash
# Run a factory stage via stage_runner.py
python -m factory.stage_runner --run-id my-run --topic "Topic" community-scan
python -m factory.stage_runner --run-id my-run --topic "Topic" creator-intel --creator-url "https://youtube.com/@channel"
python -m factory.stage_runner --run-id my-run --topic "Topic" writer-room
python -m factory.stage_runner --run-id my-run --topic "Topic" edit-plan
```

### Cloud Deployment
```bash
bash deploy_gcp_brain.sh              # Build + deploy brain to Cloud Run
bash deploy_render_job.sh             # Deploy render job
bash deploy_factory_jobs.sh           # Deploy factory worker jobs
bash deploy_global_dashboard.sh       # Deploy dashboard
```

### Smoke Tests
```bash
python smoke_tests/run_second_brain_smoke.py --port 8123
```
This runs: NIM connectivity check, memory store tests, dashboard API tests, YouTube agent live pass, script writer agent, and editing brain plan generation.

### Azure Cost Guard
```bash
python azure_cost_guard.py
```
Hard limit at $900/month. Auto-deallocates all VMs if exceeded.

## Architecture

### Research Agent Swarm (`research-agents/`)

Two-phase execution via `orchestrator.py`:

1. **Phase 1 — Collection (concurrent):** `RedditAgent`, `WebScraperAgent`, `EmailAgent`, `ImageAgent`, `YouTubeAgent`
2. **Phase 2 — Analysis (sequential):** `VisionAgent` → `AnalystAgent` → `ScriptWriterAgent`, plus `EditingBrainAgent`

All agents extend `BaseAgent` (in `research-agents/agents/base_agent.py`), which provides:
- `run()` — abstract async method returning item count
- `start()` — lifecycle wrapper with logging
- `save()` / `save_many()` — writes results to a shared `ResultStore`

Configuration is driven by `research-agents/research_config.json`. The `ResultStore` (in `research-agents/utils/storage.py`) collects results in-memory and flushes to disk.

### Video Studio (`research-agents/video_studio/`)

- `nim_editing_brain.py` — `NimEditingBrain` class: builds scene-level edit manifests from scripts + assets using NIM LLM, annotates assets with NIM vision, produces Remotion-compatible JSON manifests
- `nim_visual_lab.py` — Image generation via NIM Flux endpoint + batch background removal via `rembg`
- `edge_audio_agent.py` / `elevenlabs_audio_agent.py` — TTS voiceover generation

### Factory (`factory/`)

Cloud-native pipeline runner for GCP Cloud Run Jobs:
- `stage_runner.py` — CLI dispatcher for stages: `community-scan`, `creator-intel`, `writer-room`, `edit-plan`
- `artifact_store.py` — `FactoryArtifactStore` wraps GCS for reading/writing run artifacts under `factory_runs/{run_id}/stages/{stage}/`
- `gcp_runtime.py` — `GCPFactoryRuntime` manages Cloud Run job/service state, executions, and render output listing

### Dashboard / Second Brain (`dashboard/`)

FastAPI server (`dashboard/server.py`) serving a control-plane UI (`dashboard/static/`):
- Kanban board with lanes: Spark Vault → Trend Safari → Evidence Constellation → Writer's Fever Dream → Visual Mischief → Edit Oracle → Launch Theater
- Brief intake, feedback engine, channel bible management, creator profile storage, agent roster
- Backed by `claw_memory/store.py` — `MemoryStore` using SQLite (`dashboard/data/second_brain.db`) with singleton docs + collection items tables

### Helios V2 Engine (`helios_v2_engine.py`)

Python-native renderer using Playwright CDP virtual time + FFmpeg pipe. Renders HTML/CSS templates frame-by-frame to MP4. Supports templates: `cinematic`, `tiktok_portrait`, `split_screen`. Includes TTS via `edge-tts` and GCS upload. This is the non-Remotion rendering path used for quick autonomous renders.

### Remotion Video Projects

Multiple Remotion projects exist as independent npm packages:
- `mobster-video/` — Primary active project (ScrapbookDocuEssay composition)
- `iran-video/`, `epstein-video/`, `bojack-video/` — Past/parallel video projects

Each has its own `package.json`, `src/`, `public/`, and `remotion.config.ts`. Manifests in `public/manifests/` drive scene composition.

### NIM Model Routing

Different NIM models serve different roles:
- Research synthesis: `deepseek-ai/deepseek-v3.2`
- Structural reasoning: `qwen/qwq-32b`
- Script writing: `writer/palmyra-creative-122b` or `meta/llama-3.3-70b-instruct`
- Vision QA: `meta/llama-3.2-90b-vision-instruct`
- Image generation: `black-forest-labs/flux.1-schnell`
- Fallback chat: `meta/llama-3.1-70b-instruct`

The brain server (`brain_server.py`) auto-routes to reasoning/creative models based on intent keywords and falls back automatically on model failure.

## GCP Configuration

- Project ID: `cogent-genre-488914-u2`
- Region: `us-central1`
- GCS Bucket: `gs://cogent-genre-488914-u2-renders/`
- Cloud Run services: `clawbot-brain`, `claw-dashboard`
- Cloud Run jobs: `factory-community-job`, `factory-creator-intel-job`, `factory-writer-job`, `factory-edit-job`, `iran-render-job`
- gcloud config lives in `.gcloud_config/` (set `CLOUDSDK_CONFIG` before using `gcloud`)

## Dockerfiles

- `Dockerfile.gcp` — Brain server (FastAPI + NIM)
- `Dockerfile.render` — Remotion render job (Node 18 + Chromium + FFmpeg + Playwright)
- `Dockerfile.dashboard` — Dashboard server
- `Dockerfile.factory-worker` — Factory stage runner
- `Dockerfile.openclaw` — OpenClaw variant

## Operational Rules

1. `azure_cost_guard.py` must stay active — emergency VM shutdown at $900 spend
2. Cloud resources (Azure GPUs) must be spun down immediately after rendering
3. All NIM calls should include automatic fallback logic (see `call_nim()` in `brain_server.py`)
4. The `.env` file for secrets lives at `research-agents/.env` — never commit it
