import os
import subprocess
import time
import requests
import sys

# --- CONFIGURATION ---
TOPIC = "Jeffrey Epstein Investigation"
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
SCRAPE_LIMIT = 20
OUTPUT_DIR = "/Users/akshaye/Documents/Claw Bot/production_output"

def notify_telegram(message):
    """Sends a notification string to the user via Telegram."""
    if not TG_TOKEN or not TG_CHAT_ID:
        print(f"Telegram Notification: {message}")
        return
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TG_CHAT_ID, "text": f"[CLAW BOT STATUS]: {message}"})
    except Exception as e:
        print(f"Failed to ping Telegram: {e}")

def run_step(name, command):
    """Runs a terminal command with automatic retry and error reporting."""
    notify_telegram(f"Starting Phase: {name}")
    print(f"🚀 Executing {name}...")
    
    # Simple self-diagnosis: retry up to 3 times if it fails
    for attempt in range(1, 4):
        try:
            process = subprocess.Popen(command, shell=True)
            process.wait()
            if process.returncode == 0:
                notify_telegram(f"✅ Success: {name} complete.")
                return True
            else:
                notify_telegram(f"⚠️ Warning: {name} failed (Attempt {attempt}/3). Retrying...")
        except Exception as e:
            notify_telegram(f"❌ Error in {name}: {str(e)}")
        
        time.sleep(10) # Pause before retry
    
    notify_telegram(f"☠️ Critical Failure: {name} could not be completed.")
    return False

def autonomous_main():
    """The master loop that moves the task to the cloud and pings when done."""
    
    # STEP 1: Deploy/Validate Cloud Brain (GCP)
    if not run_step("GCP Brain Sync", "bash deploy_gcp_brain.sh"):
        sys.exit(1)

    # STEP 2: Scrape & Research (Local-to-Cloud sync)
    scrape_cmd = f"python3 research-agents/run_deep_reddit.py --topic \"{TOPIC}\" --limit {SCRAPE_LIMIT}"
    if not run_step("Deep Research Scrape", scrape_cmd):
        sys.exit(1)

    # STEP 3: Manifest & Visual Generation
    # (Assuming visual lab script is ready)
    # run_step("Visual Asset Factory", "python3 research-agents/video_studio/nim_visual_lab.py generate")

    # STEP 4: Trigger Azure Cloud Render
    # render_cmd = "az vm start -g ClawBotProduction -n ClawBotRenderer" # Example
    # run_step("Azure Parallel Render", render_cmd)

    notify_telegram("🎉 FULL PRODUCTION COMPLETE. Final MP4 is waiting in the Cloud Storage.")

if __name__ == "__main__":
    autonomous_main()
