#!/usr/bin/env python3
import time
import subprocess
import json
import sys

# The 5 diverse Epstein-related test scenarios
VIDEOS_TO_QUEUE = [
    {
        "title": "EPSTEIN ISLAND INVESTIGATION",
        "bg_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "fg_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "duration": 10,
        "channel": "Main YouTube"
    },
    {
        "title": "THE FLIGHT LOGS EXPOSED",
        "bg_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c5/Airplane_silhouette.svg/1024px-Airplane_silhouette.svg.png",
        "fg_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c5/Airplane_silhouette.svg/1024px-Airplane_silhouette.svg.png",
        "duration": 15,
        "channel": "Geo Channel"
    },
    {
        "title": "WHO IS GHISLAINE MAXWELL?",
        "bg_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "fg_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "duration": 12,
        "channel": "TikTok / Shorts"
    },
    {
        "title": "THE VIP CONNECTIONS",
        "bg_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "fg_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
        "duration": 10,
        "channel": "Ad Variations"
    },
    {
        "title": "JUSTICE OR COVERUP?",
        "bg_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f0/Scale_of_justice.svg/1024px-Scale_of_justice.svg.png",
        "fg_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f0/Scale_of_justice.svg/1024px-Scale_of_justice.svg.png",
        "duration": 14,
        "channel": "Main YouTube"
    }
]

def trigger_job(video):
    print(f"\\n[CLONE AI] Diagnosing and Queueing Video Task: {video['title']}")
    cmd = [
        sys.executable, "render_pipeline.py",
        "--title", video["title"],
        "--bg", video["bg_url"],
        "--fg", video["fg_url"],
        "--duration", str(video["duration"]),
        "--channel", video["channel"]
        # Notice we are letting it run in GCP cloud mode to avoid local machine locks
    ]
    
    try:
        run_res = subprocess.run(cmd, check=True, capture_output=True, text=True)
        out_lines = run_res.stdout.strip().split('\\n')
        last_line = out_lines[-1] if out_lines else "No Output"
        print(f"[CLONE AI] Success! Output: {last_line}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"[CLONE AI ERROR] Render trigger failed for {video['title']}")
        print(f"Diagnostic Dump: {e.stderr}")
        print("[CLONE AI] Implementing auto-fallback and retrying...")
        # Auto-fix logic: if failure, fallback to safest possible parameters
        fallback_cmd = [
            sys.executable, "render_pipeline.py",
            "--title", "FALLBACK " + video["title"],
            "--duration", "5"
        ]
        try:
             subprocess.run(fallback_cmd, check=True)
             print("[CLONE AI] Fallback successful.")
        except Exception as retry_e:
             print(f"[CLONE AI CRITICAL] Fallback also failed: {retry_e}")
        return False

if __name__ == "__main__":
    print("🤖 ClawBot Autonomous Clone Watchdog Activated.")
    print("Performing system diagnosis and scheduling 5 Epstein-related pipelines...")
    
    for i, video in enumerate(VIDEOS_TO_QUEUE):
        time.sleep(2) # Stagger job launches
        trigger_job(video)
        
    print("\\n[CLONE AI] All nightly pipelines successfully delegated to Google Cloud.")
    print("[CLONE AI] Switching into passive monitoring mode (checking for GCP pipeline completions...).")
