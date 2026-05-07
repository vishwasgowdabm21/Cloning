# Telegram Media Operator

Small headless Telegram-first operator for remote image/video generation and worker ops.

What this MVP does:

- remembers per-chat context in SQLite
- understands plain-English requests with rule-based routing
- optionally uses NVIDIA NIM as a planner for better intent extraction
- can target NVIDIA-hosted image/video endpoints or remote ComfyUI workers
- submits image, edit, and video jobs to remote ComfyUI-compatible workers
- stores the last asset and last prompt so follow-ups like "make 4 more" work
- exposes admin-only ops actions like `status`, `update`, `restart image worker`

## Quick start

1. Create a virtualenv and install deps:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Copy the env file and fill it:

```bash
cp .env.example .env
```

Minimum required:

- `TELEGRAM_BOT_TOKEN`
- `ADMIN_USER_IDS`

Optional but recommended:

- `COMFYUI_IMAGE_URL`
- `COMFYUI_VIDEO_URL`
- `NVIDIA_API_KEY`
- `NVIDIA_IMAGE_ENDPOINT`
- `NVIDIA_VIDEO_ENDPOINT`

3. Run it:

```bash
source .venv/bin/activate
python3 -m operator_bot.main
```

## Telegram usage

Plain English:

- `make a moody luxury ad with this face`
- `same but 4 variations`
- `turn the last image into a 5 second cinematic video`
- `make this more realistic`
- `remember: default to 9:16 and cinematic noir`
- `restart the image worker`
- `pull the latest workflows`

Slash commands:

- `/start`
- `/help`
- `/status`
- `/memory`
- `/reset`

## Worker expectations

This service supports three backend styles:

1. ComfyUI-like `/prompt` submission with a workflow template.
2. Generic `/generate` JSON endpoint returning `job_id`, `outputs`, or both.
3. NVIDIA-hosted API endpoint for image/video generation.
4. Dry-run mode when no backend URL is configured.

If you use NVIDIA-hosted APIs, set:

- `GENERATION_BACKEND=nvidia`
- `NVIDIA_API_KEY`
- `NVIDIA_IMAGE_ENDPOINT`
- `NVIDIA_VIDEO_ENDPOINT`

The bot can fan out burst requests in parallel up to `MAX_PARALLEL_JOBS`.

Workflow templates are plain JSON files with placeholders such as:

- `{{PROMPT}}`
- `{{NEGATIVE_PROMPT}}`
- `{{SEED}}`
- `{{WIDTH}}`
- `{{HEIGHT}}`
- `{{REFERENCE_IMAGE}}`

Replace the sample workflow files with real ones for your image and video stacks.

## Notes

- This is an MVP bootstrap, not a full production deployment.
- The bot is designed so the same code can run entirely on an Azure VM with no local UI.
