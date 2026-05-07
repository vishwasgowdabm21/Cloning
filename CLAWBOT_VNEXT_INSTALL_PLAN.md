# ClawBot vNext Fresh Install Plan

## Goal

Build a clean, cloud-first ClawBot stack where:

- `OpenClaw + Kimi` is the operator front door
- the dashboard is the visual control plane
- all sourcing, planning, generation, review, and rendering happen in cloud
- the laptop is only a development machine, never part of production runs

This plan intentionally replaces the older mixed local/cloud setup instead of trying to repair it.

## Product Shape

Use two operator surfaces:

- Chat surface: `OpenClaw + Kimi`
- Review surface: `Claw Dashboard`

Use one execution plane:

- GCP for control plane, jobs, artifact storage, metadata, approvals
- Azure for heavyweight render and GPU-accelerated generation when needed

## What To Keep vs Replace

Keep:

- [Dockerfile.openclaw](/Users/akshaye/Documents/Claw%20Bot/Dockerfile.openclaw)
- [deploy_openclaw_gcp.sh](/Users/akshaye/Documents/Claw%20Bot/deploy_openclaw_gcp.sh)
- [dashboard/server.py](/Users/akshaye/Documents/Claw%20Bot/dashboard/server.py)
- [factory/stage_runner.py](/Users/akshaye/Documents/Claw%20Bot/factory/stage_runner.py)
- [factory/gcp_runtime.py](/Users/akshaye/Documents/Claw%20Bot/factory/gcp_runtime.py)
- [epstein-video/open_source_asset_broker.py](/Users/akshaye/Documents/Claw%20Bot/epstein-video/open_source_asset_broker.py)
- [epstein-video/editorial_asset_planner.py](/Users/akshaye/Documents/Claw%20Bot/epstein-video/editorial_asset_planner.py)
- [epstein-video/prepare_epstein_run.py](/Users/akshaye/Documents/Claw%20Bot/epstein-video/prepare_epstein_run.py)

Retire from production:

- [brain_server.py](/Users/akshaye/Documents/Claw%20Bot/brain_server.py)

Reason:

- `brain_server.py` duplicates the operator entrypoint role already served better by `OpenClaw + Kimi`
- vNext should have one front door, not multiple competing brains

## Target Services

### GCP Services

- `clawbot-openclaw-vnext`
  - Cloud Run service
  - operator entrypoint
  - Kimi extension installed
  - NVIDIA fallback models preserved

- `clawbot-dashboard-vnext`
  - Cloud Run service
  - run list, asset review, preview review, logs, approvals, download links

- `factory-community-vnext`
  - Cloud Run job
  - community scan, Reddit/GitHub/forum discovery

- `factory-creator-vnext`
  - Cloud Run job
  - creator intelligence and reference-style analysis

- `factory-writer-vnext`
  - Cloud Run job
  - script generation and refinement

- `factory-edit-vnext`
  - Cloud Run job
  - asset planning, search requests, vision ranking, manifest generation

- `factory-review-vnext`
  - Cloud Run job
  - post-render QA, blank-frame checks, readability checks, vision review

- `factory-preview-render-vnext`
  - optional Cloud Run job for short previews or low-cost quick renders

### Azure Services

- `clawbot-render-pool-vnext`
  - Azure VM or VM scale set
  - long-form Remotion renders
  - detachable background workers

- `clawbot-gpu-gen-vnext`
  - Azure GPU worker lane if NIM/vision/image workloads need dedicated compute

## Storage Layout

Use fresh storage instead of reusing ad hoc old paths.

### GCS Buckets

- `gs://clawbot-vnext-uploads`
  - operator uploads
  - script files
  - narration audio
  - reference docs

- `gs://clawbot-vnext-artifacts`
  - run artifacts
  - manifests
  - timestamps
  - reports
  - structured metadata

- `gs://clawbot-vnext-assets`
  - downloaded source assets
  - generated stills
  - optimized render stills
  - sidecar metadata

- `gs://clawbot-vnext-renders`
  - preview MP4s
  - final MP4s
  - thumbnails
  - proof sheets

### Prefix Convention

Every run should live under one stable prefix:

`runs/{run_id}/`

Suggested child layout:

- `runs/{run_id}/input/`
- `runs/{run_id}/research/`
- `runs/{run_id}/assets/raw/`
- `runs/{run_id}/assets/annotated/`
- `runs/{run_id}/assets/generated/`
- `runs/{run_id}/manifest/`
- `runs/{run_id}/preview/`
- `runs/{run_id}/render/`
- `runs/{run_id}/review/`

## Database

Move run state out of local SQLite and into a production database.

### Recommended

- Cloud SQL Postgres

Core tables:

- `runs`
- `run_inputs`
- `run_stages`
- `run_artifacts`
- `asset_candidates`
- `asset_selections`
- `render_jobs`
- `review_events`
- `operator_feedback`

Use SQLite only for local development.

## Secrets

All secrets should move to Secret Manager or Azure Key Vault. Do not keep them in checked-in config files.

### GCP Secret Manager

- `clawbot-kimi-bot-token`
- `clawbot-nvidia-api-key`
- `clawbot-nvidia-api-key-2`
- `clawbot-nvidia-nim-base-url`
- `clawbot-nim-chat-model`
- `clawbot-nim-reasoning-model`
- `clawbot-nim-creative-model`
- `clawbot-nim-vision-model`
- `clawbot-elevenlabs-api-key`
- `clawbot-openai-api-key`
- `clawbot-google-api-key`
- `clawbot-hf-token`
- `clawbot-telegram-bot-token`
- `clawbot-dashboard-signing-key`
- `clawbot-db-url`

### Azure Key Vault

- Azure VM bootstrap credentials if needed
- render worker secrets that must stay Azure-local

### Immediate Security Action

Rotate any token already pasted into chat or committed in config.

This includes reviewing:

- [openclaw_gcp.json](/Users/akshaye/Documents/Claw%20Bot/openclaw_gcp.json)

## Operator Flow

### Chat Flow

The operator uses Kimi/OpenClaw to say:

- `new documentary on X`
- `use this script and audio`
- `rerun sourcing for scenes 8-12`
- `show preview`
- `approve full render`

OpenClaw should call the dashboard API, not execute local scripts directly.

### Dashboard Flow

The dashboard should support:

- create run
- upload script/audio/reference files
- inspect sourced assets
- approve/reject generated illustrations
- review 30-60 second preview
- launch full render
- inspect QA report
- download final video

## Execution Flow

### End-to-End Pipeline

1. Operator creates run.
2. Inputs land in `clawbot-vnext-uploads`.
3. Dashboard creates DB records and a `run_id`.
4. `factory-community-vnext` and optional reference jobs collect context.
5. `factory-edit-vnext` performs:
   - editorial asset planning
   - asset-source querying
   - vision metadata enrichment
   - dedupe and quality scoring
   - cue-level selection
   - manifest generation
6. Generated images, if needed, are created in cloud and written to `clawbot-vnext-assets`.
7. Preview render runs.
8. `factory-review-vnext` scores preview readability, blank frames, clutter, contextual fit.
9. Operator approves.
10. Full render dispatches to Azure render pool.
11. Final MP4 and QA report write to `clawbot-vnext-renders`.
12. Dashboard marks run complete and shows download/stream links.

## Integration Contract

The OpenClaw layer should not own pipeline state. It should only:

- create runs
- query run status
- request stage launches
- fetch summaries
- post approvals

The dashboard API should own:

- run creation
- artifact registration
- stage orchestration
- approval state
- status aggregation

## Repo Refactor Plan

### Phase 1: Control Plane Cleanup

- Keep [dashboard/server.py](/Users/akshaye/Documents/Claw%20Bot/dashboard/server.py) as the first API surface
- Add authenticated endpoints for:
  - create run
  - upload input metadata
  - launch stage
  - fetch asset review data
  - approve preview
  - launch full render

- Remove production dependency on [brain_server.py](/Users/akshaye/Documents/Claw%20Bot/brain_server.py)

### Phase 2: Cloud-First Artifact Handling

Refactor these to read/write cloud paths, not local folders:

- [epstein-video/prepare_epstein_run.py](/Users/akshaye/Documents/Claw%20Bot/epstein-video/prepare_epstein_run.py)
- [epstein-video/open_source_asset_broker.py](/Users/akshaye/Documents/Claw%20Bot/epstein-video/open_source_asset_broker.py)
- [epstein-video/editorial_asset_planner.py](/Users/akshaye/Documents/Claw%20Bot/epstein-video/editorial_asset_planner.py)
- [research-agents/video_studio/nim_editing_brain.py](/Users/akshaye/Documents/Claw%20Bot/research-agents/video_studio/nim_editing_brain.py)

The local filesystem should become a dev-only adapter.

### Phase 3: Rendering Separation

- quick preview renders may stay on GCP Cloud Run
- full documentary renders should dispatch to Azure
- render workers must pull only from cloud storage
- render output must stream back to cloud storage automatically

### Phase 4: OpenClaw + Kimi Wiring

- install `kimi-claw` inside the OpenClaw runtime
- inject `KIMI_BOT_TOKEN` from Secret Manager
- add tool endpoints from OpenClaw to the dashboard API
- keep Kimi as the conversational shell only

## Fresh Deploy Order

### Step 1

Create fresh secrets and rotate exposed keys.

### Step 2

Deploy `clawbot-dashboard-vnext` first.

Reason:

- OpenClaw should have a stable API target from day one.

### Step 3

Deploy `factory-*-vnext` jobs and confirm they can read secrets and write to buckets.

### Step 4

Deploy `clawbot-openclaw-vnext` with Kimi installed and the dashboard base URL configured.

### Step 5

Provision Azure render pool and confirm cloud-only bundle/artifact fetch.

### Step 6

Run a smoke test:

- upload short script
- generate asset plan
- source contextual assets
- preview render
- full render
- review pass

## Migration Steps From Current Repo

1. Freeze the old production entrypoints.
   - stop treating [brain_server.py](/Users/akshaye/Documents/Claw%20Bot/brain_server.py) as the primary operator brain

2. Create `vnext` config files instead of mutating old ones.

3. Move checked-in secrets out of:
   - [openclaw_gcp.json](/Users/akshaye/Documents/Claw%20Bot/openclaw_gcp.json)

4. Add cloud storage adapters for:
   - uploads
   - artifacts
   - asset metadata
   - render outputs

5. Add DB-backed run state.

6. Change all stage launchers to operate on `run_id` + cloud URIs, not local paths.

7. Add dashboard approval screens for:
   - asset review
   - generated image review
   - preview approval

8. Cut over OpenClaw to call only vNext endpoints.

9. Decommission old ad hoc deployment paths after one stable production week.

## Day-1 Acceptance Criteria

- An operator can start a run from Kimi/OpenClaw
- The run appears in the dashboard immediately
- Script/audio upload does not touch the laptop
- Assets are sourced in cloud and stored in cloud
- Preview render can be approved from the dashboard
- Full render runs detached on cloud workers
- Final MP4 is downloadable from cloud storage
- A rerun can target only selected scenes

## What Not To Do

- do not keep secrets in checked-in JSON
- do not let OpenClaw write pipeline files directly into local workspaces in production
- do not use local tarballs as the normal render handoff mechanism
- do not keep two competing front doors
- do not let render output exist only on a VM disk

## Recommended First Build Sprint

Build these first, in order:

1. vNext dashboard API for run creation and stage launch
2. cloud artifact storage adapter
3. DB-backed run registry
4. OpenClaw to dashboard API integration
5. cloud-only sourcing and manifest generation
6. detached Azure full render worker

## Decision

The right vNext architecture is:

- `OpenClaw + Kimi` for command
- `Dashboard` for visibility and approval
- `GCP` for control plane
- `Azure` for heavyweight render and GPU lanes
- `cloud storage + database` as the source of truth

That gives you one clean operator experience without keeping the laptop in the production loop.
