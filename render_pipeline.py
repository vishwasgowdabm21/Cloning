import argparse
import subprocess
import json
import os
import sys

def run_render_pipeline(title, audio_url, bg_url, fg_url, duration, fps, output_file, channel="default", execute_cloud=True):
    print(f"🎬 Initializing Video Pipeline for: {title}")
    
    # Fallback Assets
    DEFAULT_AUDIO = "https://upload.wikimedia.org/wikipedia/commons/4/4e/A_major_scale.ogg"
    DEFAULT_BG = "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"
    
    # Enforce fallbacks
    safe_audio = audio_url if audio_url else DEFAULT_AUDIO
    safe_bg = bg_url if bg_url else DEFAULT_BG
    safe_fg = fg_url if fg_url else safe_bg
    
    print(f"✅ Resolved Assets...")
    print(f"   Audio: {safe_audio}")
    print(f"   Background: {safe_bg}")
    
    env_vars = (
        f"RENDER_TITLE={title},"
        f"RENDER_AUDIO_URL={safe_audio},"
        f"RENDER_BACKGROUND_URL={safe_bg},"
        f"RENDER_FOREGROUND_URL={safe_fg},"
        f"RENDER_DURATION_SEC={duration},"
        f"RENDER_FPS={fps},"
        f"RENDER_OUTPUT_FILE={output_file},"
        f"RENDER_CHANNEL={channel}"
    )

    if execute_cloud:
        print("☁️ Triggering Google Cloud Run Job...")
        cmd = [
            "gcloud", "run", "jobs", "execute", "iran-render-job",
            "--project", "cogent-genre-488914-u2",
            "--region", "us-central1",
            "--update-env-vars", env_vars,
            "--format", "json"
        ]
        
        try:
            # Inject gcloud config path
            exec_env = os.environ.copy()
            exec_env["CLOUDSDK_CONFIG"] = "/Users/akshaye/Documents/Claw Bot/.gcloud_config"
            
            result = subprocess.run(cmd, check=True, capture_output=True, text=True, env=exec_env)
            output = json.loads(result.stdout)
            job_name = output[0]['metadata']['name'] if isinstance(output, list) else output.get('metadata', {}).get('name', 'unknown')
            print(f"🚀 Cloud Job successfully triggered: {job_name}")
            return {"status": "success", "job_name": job_name, "channel": channel}
        except subprocess.CalledProcessError as e:
            print(f"❌ Failed to trigger Cloud Run Job: {e.stderr}")
            return {"status": "error", "message": e.stderr}
    else:
        print("💻 Triggering Local Render...")
        # For local testing, set env vars and run helios_v2_engine.py
        env = os.environ.copy()
        env['RENDER_TITLE'] = title
        env['RENDER_AUDIO_URL'] = safe_audio
        env['RENDER_BACKGROUND_URL'] = safe_bg
        env['RENDER_FOREGROUND_URL'] = safe_fg
        env['RENDER_DURATION_SEC'] = str(duration)
        env['RENDER_FPS'] = str(fps)
        env['RENDER_OUTPUT_FILE'] = output_file
        env['UPLOAD_TO_GCS'] = "0"
        
        try:
            subprocess.run([sys.executable, "helios_v2_engine.py"], env=env, check=True)
            print(f"🎉 Local Render Complete: {output_file}")
            return {"status": "success", "output_file": output_file, "channel": channel}
        except subprocess.CalledProcessError as e:
            print(f"❌ Failed local render")
            return {"status": "error", "message": str(e)}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Trigger the ClawBot Video Render Pipeline.")
    parser.add_argument("--title", required=True, help="Title text overlay on the video")
    parser.add_argument("--audio", default="", help="URL to the audio track")
    parser.add_argument("--bg", default="", help="URL to the background image")
    parser.add_argument("--fg", default="", help="URL to the foreground character image")
    parser.add_argument("--duration", type=int, default=60, help="Duration in seconds")
    parser.add_argument("--fps", type=int, default=30, help="Frames per second")
    parser.add_argument("--output", default="render_output.mp4", help="Output filename")
    parser.add_argument("--channel", default="default", help="Channel tag for categorization")
    parser.add_argument("--local", action="store_true", help="Run locally instead of triggering Cloud Run")
    
    args = parser.parse_args()
    
    run_render_pipeline(
        title=args.title,
        audio_url=args.audio,
        bg_url=args.bg,
        fg_url=args.fg,
        duration=args.duration,
        fps=args.fps,
        output_file=args.output,
        channel=args.channel,
        execute_cloud=not args.local
    )
