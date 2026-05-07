import os
import sys
import asyncio
from telethon import TelegramClient

API_ID = os.environ.get('TELEGRAM_API_ID', '')
API_HASH = os.environ.get('TELEGRAM_API_HASH', '')
# Reuse original session file
SESSION_FILE = '/root/telegram_pipeline/video_uploader_session'

async def upload_results():
    base_dir = "/root/.openclaw/workspace/final_video_assets"
    
    print("Connecting to Telegram to distribute uncompressed assets...")
    client = TelegramClient(SESSION_FILE, int(API_ID), API_HASH)
    await client.connect()
    
    if not await client.is_user_authorized():
        print("Error: Not authorized to Telegram.")
        return
        
    await client.send_message('me', '🎬 AI Producer has started shipping final frame/video assets for your new script (UNCOMPRESSED):')
    
    # Iterate through all task folders
    for root, dirs, files in os.walk(base_dir):
        if 'task_' in root:
            task_name = os.path.basename(root)
            files.sort()
            for f in files:
                if f.endswith(('.jpg', '.mp4', '.mkv')):
                    path = os.path.join(root, f)
                    print(f"Uploading {path} as uncompressed document...")
                    
                    caption = f"Asset generated from {task_name}: {f}"
                    # Use force_document=True to prevent Telegram from compressing videos
                    try:
                        await client.send_file('me', path, caption=caption, force_document=True)
                    except Exception as e:
                        print(f"Error uploading {path}: {e}")
                    
    print("All final assets delivered to Telegram Saved Messages.")

if __name__ == '__main__':
    asyncio.run(upload_results())
