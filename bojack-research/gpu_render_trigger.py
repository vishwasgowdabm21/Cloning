import os
import argparse
import requests
import time
import base64

API_URL = "http://100.123.229.120:3000/exec"

def run_remote_command(cmd, wait=True):
    print(f"📡 Sending command to Gaming PC: {cmd}")
    try:
        if not wait:
            # Fire and forget
            requests.post(API_URL, json={"cmd": cmd}, timeout=1)
            return None
            
        resp = requests.post(API_URL, json={"cmd": cmd})
        data = resp.json()
        if "error" in data:
            print(f"❌ Error: {data['error']}")
            return False
            
        if data.get("returncode", 1) != 0:
            print(f"❌ Command Failed (Code {data.get('returncode')}):\\n{data.get('stderr')}")
            return False
            
        return data.get("stdout", "")
    except requests.exceptions.ReadTimeout:
        return None
    except Exception as e:
        print(f"❌ Failed to reach Gaming PC: {e}")
        return False

def push_file_to_pc(local_path, remote_path):
    print(f"📦 Uploading {local_path} to Gaming PC at {remote_path}...")
    with open(local_path, "rb") as f:
        content = f.read()
    
    # We use base64 to safely transfer binary files via our simple bash API
    encoded = base64.b64encode(content).decode("utf-8")
    cmd = f"echo '{encoded}' | base64 -d > '{remote_path}'"
    return run_remote_command(cmd) != False

def render_video(audio_path, title):
    print(f"\\n🎬 Initializing Video Pipeline against Gaming PC GPU...\\n")
    
    # 1. Prepare workspace on PC
    run_remote_command("mkdir -p /app/data/bojack-video/public")
    run_remote_command("rm -f /app/data/bojack-video/public/voiceover.mp3")
    
    # 2. Push audio file
    if os.path.exists(audio_path):
        push_file_to_pc(audio_path, "/app/data/bojack-video/public/voiceover.mp3")
    else:
        print(f"⚠️ Audio file {audio_path} not found locally! Pipeline will fail.")
        return

    # 3. Pull frames using Python script directly on the PC (Mocking specific sequence)
    # The actual props generation needs frame paths
    # Assuming frames are already somewhere or we pass a mock sequence for now
    print("✂️ Assembling Remotion properties on Gaming PC...")
    # Generate props.json
    props_json = f"""{{
        \\"audioUrl\\": \\"/voiceover.mp3\\",
        \\"images\\": [\\"/frame_01.jpg\\", \\"/frame_02.jpg\\", \\"/frame_03.jpg\\"],
        \\"title\\": \\"{title}\\",
        \\"durationInFrames\\": 1800
    }}"""
    
    run_remote_command(f"echo '{props_json}' > /app/data/bojack-video/props.json")

    # 4. Trigger the GPU render
    print("🚀 Firing up NVIDIA RTX 3060 Render Engine...")
    print("⏳ This step takes a few minutes. Rendering natively on the GPU...")
    
    # Start the render
    render_cmd = "cd /app/data/bojack-video && npx remotion render src/index.ts BojackEpisode /app/data/renders/final_output.mp4 --props=./props.json"
    
    # We make a blocking call to see the output
    out = run_remote_command(render_cmd)
    
    if out is not False:
        print("✅ Render Complete!")
        print(out)
        print("💾 Video saved successfully to Gaming PC at ✨ C:\\ai-factory\\renders\\final_output.mp4 ✨")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Trigger GPU video rendering on Gaming PC")
    parser.add_argument("--audio", required=True, help="Path to ElevenLabs mp3")
    parser.add_argument("--title", default="BoJack Episode", help="Title for the Video")
    
    args = parser.parse_args()
    render_video(args.audio, args.title)
