#!/usr/bin/env python3
import os
import json
import subprocess
import shutil
import sys
from pathlib import Path

def get_audio_duration_ffprobe(audio_path):
    """Uses ffprobe to get the exact duration of an audio file in seconds."""
    cmd = [
        "ffprobe", 
        "-v", "error", 
        "-show_entries", "format=duration", 
        "-of", "default=noprint_wrappers=1:nokey=1", 
        audio_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
    except Exception as e:
        print(f"Error getting duration: {e}")
        print("Make sure ffmpeg/ffprobe is installed on this machine.")
        sys.exit(1)

def main():
    base_dir = Path("/Users/akshaye/Documents/Claw Bot")
    remotion_dir = base_dir / "bojack-video"
    public_dir = remotion_dir / "public"
    
    # 1. Gather Inputs (you can change these variables based on your workflow)
    # Right now, grabbing standard names from previous tools
    audio_path = base_dir / "bojack-research" / "episode_01_voiceover.mp3" # Output from ElevenLabs
    frames_dir = base_dir / "frames" / "s01e01" # Output from Picasso Bot
    
    if not audio_path.exists():
        print(f"Warning: Setup mode. Audio file {audio_path} not found.")
        print("Please place the voiceover MP3 in the bojack-research folder.")
        # We will create a dummy file for the setup to verify the code works
        return
        
    if not frames_dir.exists():
        print(f"Warning: Frames directory {frames_dir} not found.")
        return

    print("Assemble Video Workflow Starts...")
    
    # 2. Cleanup old public data
    if public_dir.exists():
        shutil.rmtree(public_dir)
    os.makedirs(public_dir)
    
    # 3. Copy Audio to public
    print(f"Copying audio: {audio_path.name}")
    shutil.copy(audio_path, public_dir / "voiceover.mp3")
    
    # 4. Copy frames to public & gather paths
    images_list = []
    print(f"Scanning frames in {frames_dir}...")
    valid_exts = {".png", ".jpg", ".jpeg"}
    
    frame_files = sorted([f for f in frames_dir.iterdir() if f.suffix.lower() in valid_exts])
    
    # Keep up to 30 frames for a simple essay format (or all of them)
    # Using a 1:1 image interval for pacing
    for i, frame_file in enumerate(frame_files[:50]):
        dest_name = f"frame_{i:04d}{frame_file.suffix}"
        shutil.copy(frame_file, public_dir / dest_name)
        images_list.append(dest_name) # relative to public/ folder
        
    if not images_list:
        print("No image frames found. Aborting.")
        sys.exit(1)
        
    # 5. Calculate Render Duration
    dur_seconds = get_audio_duration_ffprobe(audio_path)
    fps = 30
    duration_frames = int(dur_seconds * fps) + 30 # adding 1 second buffer
    
    print(f"Audio Duration: {dur_seconds:.2f}s -> {duration_frames} frames")
    
    # 6. Generate props.json
    props = {
        "audioUrl": "/voiceover.mp3", # Remotion reads / from public folder
        "images": [f"/{img}" for img in images_list],
        "title": "BoJack Pilot Analysis",
        "durationInFrames": duration_frames
    }
    
    props_path = remotion_dir / "props.json"
    with open(props_path, "w") as f:
        json.dump(props, f, indent=2)
        
    print(f"Generated {props_path.name} with {len(images_list)} images.")
    
    # 7. Render! (On Mac)
    # Later this exact script runs on the Gaming PC with Windows paths.
    print("Starting Remotion Render Engine...")
    cmd = [
        "npx", 
        "remotion", 
        "render", 
        "src/index.ts", 
        "BojackEpisode", 
        "out/final_video.mp4", 
        "--props=./props.json"
    ]
    
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=remotion_dir, check=True)
    print(f"✅ Render Complete! Output saved to: {remotion_dir / 'out' / 'final_video.mp4'}")

if __name__ == "__main__":
    main()
