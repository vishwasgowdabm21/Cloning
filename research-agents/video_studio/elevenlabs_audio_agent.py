import argparse
import os
import sys
import requests
import time
from pathlib import Path
from dotenv import load_dotenv

# Load env from parent directory if it exists
env_path = Path(__file__).parent.parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

AI33_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
AI33_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")


def generate_audio(text: str, voice_id: str, output_path: Path) -> bool:
    print(f"Generating audio with AI33 using Voice ID: {voice_id}...")
    headers = {
        "Content-Type": "application/json",
        "xi-api-key": AI33_API_KEY
    }
    
    data = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "with_transcript": False,
    }
    
    url = f"https://api.ai33.pro/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    
    print(f"Sending request to AI33 API for {len(text)} characters...")
    response = requests.post(url, json=data, headers=headers)
    
    if response.status_code != 200:
        print(f"❌ Error {response.status_code}: {response.text}")
        return False

    res_json = response.json()
    if not res_json.get("success"):
        print(f"❌ API returned failure: {res_json}")
        return False
        
    task_id = res_json.get("task_id")
    print(f"Task created successfully. Task ID: {task_id}")
    print("Polling for completion...")
    
    # Poll task status
    poll_url = f"https://api.ai33.pro/v1/tasks/{task_id}"  # Assumed endpoint based on standard patterns
    
    max_retries = 60
    for i in range(max_retries):
        time.sleep(2)
        task_response = requests.get(poll_url, headers={"xi-api-key": AI33_API_KEY})
        if task_response.status_code == 200:
            task_data = task_response.json()
            status = task_data.get("status")
            if status == "done":
                audio_url = task_data.get("metadata", {}).get("audio_url")
                if audio_url:
                    print(f"Downloading final audio from {audio_url}...")
                    audio_res = requests.get(audio_url)
                    if audio_res.status_code == 200:
                        output_path.parent.mkdir(parents=True, exist_ok=True)
                        with open(output_path, 'wb') as f:
                            f.write(audio_res.content)
                        print(f"✅ Successfully saved audio to {output_path}")
                        return True
                    else:
                        print(f"Failed to download audio. Status: {audio_res.status_code}")
                        return False
                else:
                    print("Task completed but no audio_url found in metadata.")
                    return False
            elif status == "failed":
                print(f"Task failed: {task_data}")
                return False
            else:
                # Still processing
                sys.stdout.write(".")
                sys.stdout.flush()
        else:
            # Let's try the alternative endpoint /v1/task/ instead of /v1/tasks/
            alt_poll_url = f"https://api.ai33.pro/v1/task/{task_id}"
            task_response = requests.get(alt_poll_url, headers={"xi-api-key": AI33_API_KEY})
            if task_response.status_code == 200:
                poll_url = alt_poll_url # Update for next loop runs
                task_data = task_response.json()
                status = task_data.get("status")
                if status == "done":
                    audio_url = task_data.get("metadata", {}).get("audio_url")
                    if audio_url:
                        print(f"Downloading final audio from {audio_url}...")
                        audio_res = requests.get(audio_url)
                        if audio_res.status_code == 200:
                            output_path.parent.mkdir(parents=True, exist_ok=True)
                            with open(output_path, 'wb') as f:
                                f.write(audio_res.content)
                            print(f"✅ Successfully saved audio to {output_path}")
                            return True
                    print(f"Error finalizing audio: {task_data}")
                    return False
        
    print(f"\n❌ Timeout waiting for task {task_id} to finish.")
    return False

def main():
    parser = argparse.ArgumentParser(description="Generate audio with AI33.")
    parser.add_argument("--script-path", type=Path, required=True, help="Path to the text script")
    parser.add_argument("--output-path", type=Path, required=True, help="Output path for the .mp3 file")
    
    args = parser.parse_args()
    
    if not AI33_API_KEY:
        print("Error: ELEVENLABS_API_KEY not found in .env (using same key mapping)")
        sys.exit(1)
        
    voice_id = AI33_VOICE_ID
    
    if not voice_id:
        print("ElevenLabs/AI33 Voice ID not found in .env.")
        prompt = input("Please enter your target Voice ID now, or type 'skip' to skip generation: ").strip()
        if prompt.lower() == 'skip':
            print("Skipping AI33 generation.")
            sys.exit(0)
        elif prompt:
            voice_id = prompt
        else:
            print("No Voice ID provided. Exiting.")
            sys.exit(1)
            
    try:
        text = args.script_path.read_text(encoding="utf-8")
    except Exception as e:
        print(f"Error reading script file {args.script_path}: {e}")
        sys.exit(1)
        
    generate_audio(text, voice_id, args.output_path)

if __name__ == "__main__":
    main()
