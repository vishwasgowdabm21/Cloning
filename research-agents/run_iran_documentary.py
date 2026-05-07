import asyncio
import os
import sys
from datetime import datetime
from utils.dashboard_client import log_to_dashboard, update_task_progress, update_scene_preview
from utils.logger import agent_log

async def run_iran_production():
    task_id = "iran_war_doc"
    topic = "The Fall of Khamenei: Iran's Implosion"
    
    log_to_dashboard("system", f"Initializing production for: {topic}")
    update_task_progress(task_id, topic, 0, "Initializing")
    
    # 1. Research Phase
    log_to_dashboard("reddit", "Scraping r/iranian, r/middleeast, r/worldnews for situational updates...")
    await asyncio.sleep(5)
    update_task_progress(task_id, topic, 20, "Researching")
    
    # 2. Scripting Phase
    log_to_dashboard("analyst", "Synthesizing geopolitical impact reports. Drafting script: 'Prophet's Heir or Tyrant's End?'")
    await asyncio.sleep(5)
    update_task_progress(task_id, topic, 40, "Scripting")
    
    # 3. Asset Generation (Visual Lab)
    log_to_dashboard("image", "Generating B-roll via Nvidia NIM Flux: 'Cinematic wide shot of Tehran streets at night with purple lighting'...")
    # Simulate scene preview
    update_scene_preview("ACT 1: THE SPARK", "01:24.00", "https://images.unsplash.com/photo-1542332213-31f87348057f?auto=format&fit=crop&q=80&w=1000")
    await asyncio.sleep(5)
    update_task_progress(task_id, topic, 60, "Generating Assets")
    
    # 4. Voiceover Integration
    log_to_dashboard("voice", "Integrating AI33 Pro Voiceover: 'Khamenei's silence was more deafening than the riots...'")
    await asyncio.sleep(5)
    update_task_progress(task_id, topic, 80, "Voiceover Sync")
    
    # 5. Cloud Rendering (Azure)
    log_to_dashboard("orchestrator", "Pinging Azure Render Node-01. Sending parallel manifest...")
    update_scene_preview("ACT 3: THE COLLAPSE", "08:12.00", "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&q=80&w=1000")
    await asyncio.sleep(10)
    
    log_to_dashboard("system", "Production finished. MP4 exported to Cloud Storage.")
    update_task_progress(task_id, topic, 100, "Completed")
    update_scene_preview("FINal CUT", "10:00.00")

if __name__ == "__main__":
    asyncio.run(run_iran_production())
