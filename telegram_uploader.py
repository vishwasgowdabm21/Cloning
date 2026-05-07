import os
import sys
import asyncio
try:
    from telethon import TelegramClient
except ImportError:
    print("Telethon is not installed. Please install it using: pip install telethon")
    sys.exit(1)

# You can get these from https://my.telegram.org
API_ID = os.environ.get('TELEGRAM_API_ID', '')
API_HASH = os.environ.get('TELEGRAM_API_HASH', '')
PHONE_NUMBER = os.environ.get('TELEGRAM_PHONE', '')

SESSION_NAME = 'video_uploader_session'

async def upload_video(file_path, custom_caption=None):
    """Uploads a video to your Saved Messages."""
    if not os.path.exists(file_path):
        print(f"File not found: {file_path}")
        return

    print(f"Connecting to Telegram to upload '{file_path}'...")
    
    async with TelegramClient(SESSION_NAME, int(API_ID), API_HASH) as client:
        print("Connected! Uploading video to Saved Messages...")
        
        # We upload to 'me' which is the Saved Messages.
        # telethon handles large files automatically up to 2GB (or 4GB for Premium users)
        def progress_callback(current, total):
            print(f"Uploaded {current * 100 / total:.1f}% ({current}/{total} bytes)", end='\r')

        try:
            final_caption = custom_caption if custom_caption else f"Uploaded via Pipeline from: {os.path.basename(file_path)}"
            await client.send_file(
                'me',
                file_path,
                caption=final_caption,
                progress_callback=progress_callback,
                supports_streaming=True
            )
            print("\nUpload complete! Check your Saved Messages.")
        except Exception as e:
            print(f"\nFailed to upload: {e}")

async def authenticate():
    """Authenticates the user and saves the session."""
    global API_ID, API_HASH, PHONE_NUMBER

    if not API_ID or not API_HASH:
        print("We need your Telegram API ID and API Hash to login as you.")
        print("You can get them by logging in at: https://my.telegram.org")
        API_ID = input("Enter API ID: ").strip()
        API_HASH = input("Enter API Hash: ").strip()

    print("\nInitializing Telegram Client...")
    client = TelegramClient(SESSION_NAME, int(API_ID), API_HASH)
    
    await client.connect()
    if not await client.is_user_authorized():
        if not PHONE_NUMBER:
            PHONE_NUMBER = input("Enter your phone number (with country code, e.g., +1234567890): ").strip()
        await client.send_code_request(PHONE_NUMBER)
        try:
            code = input('Enter the code you received on Telegram: ')
            await client.sign_in(PHONE_NUMBER, code)
        except Exception as e:
            print(f"Authentication failed: {e}")
            return
            
    print("\nAuthentication successful! Your session is saved.")
    print("You can now upload videos using this script.")

if __name__ == '__main__':
    if len(sys.argv) > 1:
        if sys.argv[1] == '--upload':
            if len(sys.argv) < 3:
                print("Usage: python telegram_uploader.py --upload <path_to_video> [--caption <text>]")
                sys.exit(1)
            file_to_upload = sys.argv[2]
            
            custom_caption = None
            if len(sys.argv) > 4 and sys.argv[3] == '--caption':
                custom_caption = sys.argv[4]
                
            # Ensure API values are loaded before uploading if missing
            if not API_ID or not API_HASH:
                print("API ID and Hash must be set as environment variables to upload.")
                sys.exit(1)
            asyncio.run(upload_video(file_to_upload, custom_caption))
        else:
            print("Unknown command.")
    else:
        # Just run authentication
        asyncio.run(authenticate())
