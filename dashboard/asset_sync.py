import os
import json
import time
import requests

DASHBOARD_URL = "http://localhost:8000"
ASSETS_DIR = "/Users/akshaye/Documents/Claw Bot/mobster-video/public/images"

def sync_assets():
    while True:
        try:
            if os.path.exists(ASSETS_DIR):
                files = os.listdir(ASSETS_DIR)
                # Filter for images
                images = [f for f in files if f.endswith(('.png', '.jpg', '.jpeg', '.webp'))]
                
                # Mocking URLs for the local dashboard (since we aren't serving them via web yet)
                # In a real setup, these would be served by the FastAPI server
                assets = []
                for img in images[:20]: # Show last 20
                    assets.append({
                        "id": img,
                        "url": f"https://source.unsplash.com/random/200x200?sig={img}" # Fallback for visual flair
                    })
                
                # Update state
                state_file = "dashboard/data/state.json"
                if os.path.exists(state_file):
                    with open(state_file, "r") as f:
                        state = json.load(f)
                    state["assets"] = assets
                    with open(state_file, "w") as f:
                        json.dump(state, f)
            
            time.sleep(10)
        except Exception as e:
            print(f"Asset Sync Error: {e}")
            time.sleep(30)

if __name__ == "__main__":
    sync_assets()
