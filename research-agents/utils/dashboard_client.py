import requests
from datetime import datetime

DASHBOARD_URL = "https://claw-dashboard-1020828055223.us-central1.run.app"

def log_to_dashboard(agent, message):
    try:
        requests.post(f"{DASHBOARD_URL}/api/log", json={
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "agent": agent.upper(),
            "message": message
        }, timeout=2)
    except:
        pass # Silent fail if dashboard is down

def update_task_progress(task_id, title, progress, status="Running"):
    try:
        requests.post(f"{DASHBOARD_URL}/api/task", json={
            "id": task_id,
            "title": title,
            "progress": progress,
            "status": status
        }, timeout=2)
    except:
        pass

def update_scene_preview(title, timestamp, preview_url=None):
    try:
        requests.post(f"{DASHBOARD_URL}/api/scene", json={
            "title": title,
            "timestamp": timestamp,
            "preview_url": preview_url
        }, timeout=2)
    except:
        pass
