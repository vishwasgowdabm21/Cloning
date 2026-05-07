#!/usr/bin/env python3
"""
trigger_cloud_render.py — Trigger a Claw Bot cloud render job from your Mac.

Usage:
  python3 trigger_cloud_render.py --topic "BoJack Horseman" \\
      --audio /Users/akshaye/Downloads/voiceover.mp3 \\
      --duration 815

  python3 trigger_cloud_render.py --topic "FTX Collapse" --duration 90

  python3 trigger_cloud_render.py --topic "BoJack Horseman" \\
      --audio /path/to/audio.mp3 --duration 815 \\
      --fast --image-topic "horse depression hollywood"

What this does:
  1. Uploads audio file to GCS (if provided)
  2. Triggers the Cloud Run Job with correct env vars
  3. Streams logs in real-time via Cloud Logging
  4. Downloads finished MP4 when complete
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

GCLOUD_CONFIG = "/Users/akshaye/Documents/Claw Bot/.gcloud_config"
PROJECT_ID = "cogent-genre-488914-u2"
REGION = "us-central1"
JOB_NAME = "clawbot-render-job"
RENDER_BUCKET = f"{PROJECT_ID}-renders"


def run(cmd: list, capture=False, check=True) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["CLOUDSDK_CONFIG"] = GCLOUD_CONFIG
    if capture:
        return subprocess.run(cmd, capture_output=True, text=True, env=env, check=check)
    return subprocess.run(cmd, env=env, check=check)


def gcloud(*args, capture=False, check=True):
    return run(["gcloud", "--project", PROJECT_ID] + list(args), capture=capture, check=check)


def upload_audio(local_path: str, slug: str) -> str:
    """Upload audio to GCS and return gs:// URI."""
    blob_name = f"audio/{slug}_{Path(local_path).name}"
    gcs_uri = f"gs://{RENDER_BUCKET}/{blob_name}"
    print(f"[Trigger] Uploading audio → {gcs_uri}")
    run(["gcloud", "storage", "cp", local_path, gcs_uri,
         "--project", PROJECT_ID], capture=False)
    print(f"[Trigger] Upload complete")
    return gcs_uri


def slugify(text: str) -> str:
    import re, hashlib
    slug = re.sub(r"[^a-z0-9 ]", "", text.lower().strip())
    slug = re.sub(r"\s+", "_", slug)[:40]
    h = hashlib.md5(text.encode()).hexdigest()[:6]
    return f"{slug}_{h}"


def trigger_job(env_vars: dict) -> str:
    """Execute Cloud Run Job and return execution name."""
    env_str = ",".join(f"{k}={v}" for k, v in env_vars.items())
    print(f"[Trigger] Executing Cloud Run Job: {JOB_NAME}")
    print(f"[Trigger] Env vars:")
    for k, v in env_vars.items():
        display = v if len(v) < 80 else v[:77] + "..."
        print(f"            {k}={display}")

    result = gcloud(
        "run", "jobs", "execute", JOB_NAME,
        "--region", REGION,
        "--update-env-vars", env_str,
        "--format", "value(metadata.name)",
        capture=True,
    )
    execution_name = result.stdout.strip()
    print(f"[Trigger] Execution started: {execution_name}")
    return execution_name


def stream_logs(execution_name: str, start_time: str):
    """Stream Cloud Logging output for the execution in real-time."""
    print(f"\n[Trigger] Streaming logs (Ctrl+C to stop watching, job continues on cloud)...\n")
    log_filter = (
        f'resource.type="cloud_run_job" '
        f'resource.labels.job_name="{JOB_NAME}" '
        f'labels."run.googleapis.com/execution_name"="{execution_name}"'
    )
    seen_timestamps = set()
    last_status_check = time.time()

    while True:
        # Check job status every 30s
        if time.time() - last_status_check > 30:
            status = get_execution_status(execution_name)
            last_status_check = time.time()
            if status in ("succeeded", "failed", "cancelled"):
                print(f"\n[Trigger] Job {status}.")
                return status

        # Fetch recent log entries
        try:
            result = gcloud(
                "logging", "read",
                log_filter,
                "--freshness", "1h",
                "--order", "asc",
                "--limit", "50",
                "--format", "value(timestamp,textPayload)",
                capture=True,
                check=False,
            )
            for line in result.stdout.splitlines():
                if not line.strip():
                    continue
                parts = line.split("\t", 1)
                if len(parts) == 2:
                    ts, msg = parts
                    key = ts + msg[:50]
                    if key not in seen_timestamps:
                        seen_timestamps.add(key)
                        # Format timestamp nicely
                        try:
                            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                            ts_fmt = dt.strftime("%H:%M:%S")
                        except Exception:
                            ts_fmt = ts[:19]
                        print(f"  [{ts_fmt}] {msg}", flush=True)
        except Exception as e:
            pass  # log fetch errors are non-fatal

        time.sleep(5)


def get_execution_status(execution_name: str) -> str:
    """Return 'succeeded', 'failed', 'running', etc."""
    try:
        result = gcloud(
            "run", "jobs", "executions", "describe", execution_name,
            "--region", REGION,
            "--format", "value(status.conditions[0].type,status.conditions[0].status)",
            capture=True, check=False,
        )
        out = result.stdout.strip().lower()
        if "complete\ttrue" in out or "succeeded" in out:
            return "succeeded"
        if "failed" in out:
            return "failed"
        return "running"
    except Exception:
        return "unknown"


def wait_for_completion(execution_name: str, timeout_min: int = 120) -> bool:
    """Poll until job completes. Returns True on success."""
    print(f"[Trigger] Waiting for completion (timeout: {timeout_min}min)...")
    deadline = time.time() + timeout_min * 60
    last_dot = time.time()

    while time.time() < deadline:
        status = get_execution_status(execution_name)
        if status == "succeeded":
            return True
        if status in ("failed", "cancelled"):
            print(f"\n[Trigger] Job {status}.")
            return False
        if time.time() - last_dot > 30:
            print(f"  ... still running ({int((time.time() - (deadline - timeout_min*60))/60)}min elapsed)", flush=True)
            last_dot = time.time()
        time.sleep(10)

    print(f"[Trigger] Timed out after {timeout_min}min.")
    return False


def download_output(blob_name: str, output_dir: str = "."):
    """Download finished MP4 from GCS."""
    gcs_uri = f"gs://{RENDER_BUCKET}/{blob_name}"
    local_path = Path(output_dir) / Path(blob_name).name
    print(f"[Trigger] Downloading output: {gcs_uri}")
    run(["gcloud", "storage", "cp", gcs_uri, str(local_path),
         "--project", PROJECT_ID])
    size_mb = local_path.stat().st_size / 1_048_576
    print(f"[Trigger] Downloaded: {local_path} ({size_mb:.1f} MB)")
    return str(local_path)


def main():
    parser = argparse.ArgumentParser(description="Trigger Claw Bot cloud render")
    parser.add_argument("--topic", required=True, help="Video topic")
    parser.add_argument("--duration", type=int, default=60, help="Duration in seconds")
    parser.add_argument("--audio", help="Local path to MP3 voiceover")
    parser.add_argument("--image-topic", help="Override Pexels search keyword")
    parser.add_argument("--style", default="editorial-documentary")
    parser.add_argument("--fast", action="store_true", help="Skip vision QA")
    parser.add_argument("--script", help="Path to pre-written script .txt file")
    parser.add_argument("--output-dir", default=".", help="Where to download finished MP4")
    parser.add_argument("--no-download", action="store_true", help="Don't download output")
    parser.add_argument("--no-logs", action="store_true", help="Don't stream logs (just trigger and exit)")
    args = parser.parse_args()

    slug = slugify(args.topic)
    output_file = f"{slug}.mp4"

    print(f"\n{'='*60}")
    print(f" CLAW BOT CLOUD TRIGGER")
    print(f" Topic   : {args.topic}")
    print(f" Duration: {args.duration}s")
    print(f" Output  : gs://{RENDER_BUCKET}/{output_file}")
    print(f"{'='*60}\n")

    # 1. Upload audio to GCS if provided
    audio_gcs_url = ""
    if args.audio:
        if not Path(args.audio).exists():
            print(f"[Trigger] ERROR: Audio file not found: {args.audio}")
            sys.exit(1)
        audio_gcs_url = upload_audio(args.audio, slug)

    # 2. Load pre-written script if provided
    script_text = ""
    if args.script:
        if not Path(args.script).exists():
            print(f"[Trigger] ERROR: Script file not found: {args.script}")
            sys.exit(1)
        script_text = Path(args.script).read_text(encoding="utf-8")
        print(f"[Trigger] Script loaded: {len(script_text.split())} words")

    # 3. Build env vars for Cloud Run Job
    env_vars = {
        "TOPIC": args.topic,
        "DURATION": str(args.duration),
        "STYLE": args.style,
        "OUTPUT_FILE": output_file,
        "RENDER_BUCKET": RENDER_BUCKET,
        "FAST": "1" if args.fast else "0",
    }
    if audio_gcs_url:
        env_vars["AUDIO_GCS_URL"] = audio_gcs_url
    if args.image_topic:
        env_vars["IMAGE_TOPIC"] = args.image_topic
    if script_text:
        # URL-encode so commas/newlines don't break --update-env-vars parsing
        env_vars["SCRIPT_TEXT"] = urllib.parse.quote_plus(script_text)

    # 4. Trigger job
    start_ts = datetime.now(timezone.utc).isoformat()
    execution_name = trigger_job(env_vars)

    if args.no_logs:
        print(f"\n[Trigger] Job triggered. Not streaming logs (--no-logs).")
        print(f"[Trigger] Monitor at: https://console.cloud.google.com/run/jobs/details/{REGION}/{JOB_NAME}/executions")
        print(f"[Trigger] Output will be at: gs://{RENDER_BUCKET}/{output_file}")
        return

    # 5. Stream logs
    print(f"[Trigger] Execution: {execution_name}")
    print(f"[Trigger] Console  : https://console.cloud.google.com/run/jobs/details/{REGION}/{JOB_NAME}/executions\n")

    try:
        stream_logs(execution_name, start_ts)
    except KeyboardInterrupt:
        print(f"\n[Trigger] Log streaming stopped (job still running on cloud).")
        print(f"[Trigger] Output will appear at: gs://{RENDER_BUCKET}/{output_file}")
        return

    # 6. Final status check + download
    success = wait_for_completion(execution_name, timeout_min=150)

    if success and not args.no_download:
        local = download_output(output_file, args.output_dir)
        print(f"\n✅ DONE! Video saved: {local}")
    elif success:
        print(f"\n✅ DONE! Video at: gs://{RENDER_BUCKET}/{output_file}")
    else:
        print(f"\n❌ Job failed. Check logs:")
        print(f"   gcloud logging read 'resource.type=\"cloud_run_job\" labels.\"run.googleapis.com/execution_name\"=\"{execution_name}\"' --project {PROJECT_ID}")
        sys.exit(1)


if __name__ == "__main__":
    main()
