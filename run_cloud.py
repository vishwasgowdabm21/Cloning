#!/usr/bin/env python3
"""
run_cloud.py — Cloud Run Job entry point for Claw Bot.

Reads job parameters from environment variables, runs the full pipeline,
then uploads the finished MP4 to GCS.

Required env vars:
  TOPIC           - Video topic string (e.g. "BoJack Horseman Season 1")

Optional env vars:
  DURATION        - Duration in seconds (default: 60)
  AUDIO_GCS_URL   - GCS URI to pre-uploaded audio file (e.g. gs://bucket/audio.mp3)
  IMAGE_TOPIC     - Override Pexels search keyword (default: same as TOPIC)
  STYLE           - Style pack (default: editorial-documentary)
  FAST            - "1" to skip vision QA (default: "0")
  RENDER_BUCKET   - GCS bucket for output (default: cogent-genre-488914-u2-renders)
  OUTPUT_FILE     - Output blob name (default: {slug}.mp4)
  SCRIPT_TEXT     - Pre-written script — skip LLM generation (newlines URL-encoded as %0A)
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "research-agents"))

# ── Environment setup ────────────────────────────────────────────────────────
# On cloud, secrets are injected as env vars via Cloud Run Job.
# Fall back to .env file if present (useful for local testing).
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT_DIR / "research-agents" / ".env", override=False)
except ImportError:
    pass


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"[Cloud] FATAL: Required env var '{name}' is not set.", flush=True)
        sys.exit(1)
    return val


def download_audio_from_gcs(gcs_uri: str) -> str:
    """Download audio from GCS to /tmp/audio.mp3 and return local path."""
    from google.cloud import storage as gcs

    if not gcs_uri.startswith("gs://"):
        raise ValueError(f"Invalid GCS URI: {gcs_uri}")

    path = gcs_uri[len("gs://"):]
    bucket_name, blob_path = path.split("/", 1)

    print(f"[Cloud] Downloading audio: {gcs_uri}", flush=True)
    client = gcs.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)

    local_path = "/tmp/audio.mp3"
    blob.download_to_filename(local_path)
    size_mb = Path(local_path).stat().st_size / 1_048_576
    print(f"[Cloud] Audio downloaded: {size_mb:.1f} MB → {local_path}", flush=True)
    return local_path


def upload_output_to_gcs(local_path: str, bucket_name: str, blob_name: str):
    """Upload the finished MP4 to GCS."""
    from google.cloud import storage as gcs

    print(f"[Cloud] Uploading output → gs://{bucket_name}/{blob_name}", flush=True)
    client = gcs.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_name)
    blob.upload_from_filename(local_path)
    size_mb = Path(local_path).stat().st_size / 1_048_576
    print(f"[Cloud] Upload complete: {size_mb:.1f} MB", flush=True)
    print(f"[Cloud] gs://{bucket_name}/{blob_name}", flush=True)


async def main():
    # ── Read job parameters ──────────────────────────────────────────────────
    topic = _require_env("TOPIC")
    duration = int(os.environ.get("DURATION", "60"))
    audio_gcs_url = os.environ.get("AUDIO_GCS_URL", "").strip()
    image_topic = os.environ.get("IMAGE_TOPIC", "").strip() or None
    style = os.environ.get("STYLE", "editorial-documentary")
    fast = os.environ.get("FAST", "0") == "1"
    render_bucket = os.environ.get("RENDER_BUCKET", "cogent-genre-488914-u2-renders")
    script_text_raw = os.environ.get("SCRIPT_TEXT", "").strip()

    print(f"\n{'='*60}", flush=True)
    print(f" CLAW BOT CLOUD JOB", flush=True)
    print(f" Topic    : {topic}", flush=True)
    print(f" Duration : {duration}s", flush=True)
    print(f" Audio    : {audio_gcs_url or '(none — will generate via ElevenLabs)'}", flush=True)
    print(f" Fast mode: {fast}", flush=True)
    print(f"{'='*60}\n", flush=True)

    # ── Download audio from GCS if provided ─────────────────────────────────
    audio_file = None
    if audio_gcs_url:
        audio_file = download_audio_from_gcs(audio_gcs_url)

    # ── Run the full pipeline ────────────────────────────────────────────────
    from run_video import make_video

    # If a pre-written script was passed, inject it via env so creative_director uses it.
    # (We patch this by writing a temp file and setting SCRIPT_OVERRIDE env var;
    #  make_video reads this when available.)
    if script_text_raw:
        script_text = urllib.parse.unquote_plus(script_text_raw)
        script_override_path = "/tmp/script_override.txt"
        Path(script_override_path).write_text(script_text, encoding="utf-8")
        os.environ["SCRIPT_OVERRIDE"] = script_override_path
        print(f"[Cloud] Script override loaded: {len(script_text.split())} words", flush=True)

    await make_video(
        topic=topic,
        duration=duration,
        style=style,
        audio_file=audio_file,
        fast=fast,
        image_topic=image_topic,
    )

    # ── Upload output to GCS ─────────────────────────────────────────────────
    from project_manager import list_projects, PROJECTS_DIR

    completed = list_projects(status="complete")
    if not completed:
        # Check for any project (might have failed mid-way but still produced output)
        completed = list_projects()

    if not completed:
        print("[Cloud] ERROR: No projects found after pipeline run.", flush=True)
        sys.exit(1)

    latest = completed[0]
    if not latest.output_path:
        print(f"[Cloud] ERROR: Project {latest.slug} has no output_path.", flush=True)
        sys.exit(1)

    output_local = PROJECTS_DIR / latest.slug / latest.output_path
    if not output_local.exists():
        print(f"[Cloud] ERROR: Output file missing: {output_local}", flush=True)
        sys.exit(1)

    blob_name = os.environ.get("OUTPUT_FILE", f"{latest.slug}.mp4")
    upload_output_to_gcs(str(output_local), render_bucket, blob_name)

    print(f"\n[Cloud] DONE. Output available at:", flush=True)
    print(f"[Cloud]   gs://{render_bucket}/{blob_name}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
