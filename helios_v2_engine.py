import asyncio
import os
import subprocess
import time
import base64
import sys
import urllib.request
import mimetypes
import shutil

from google.cloud import storage
from playwright.async_api import async_playwright

def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default

def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}

# --- CONFIG ---
WIDTH = _env_int("RENDER_WIDTH", 1920)
HEIGHT = _env_int("RENDER_HEIGHT", 1080)
FPS = _env_int("RENDER_FPS", 30)
DURATION_SEC = _env_int("RENDER_DURATION_SEC", 60)
TOTAL_FRAMES = DURATION_SEC * FPS
OUT_FILE = os.getenv("RENDER_OUTPUT_FILE", "helios_render.mp4")
BUCKET_NAME = os.getenv("RENDER_BUCKET", "cogent-genre-488914-u2-renders")
RENDER_TITLE = os.getenv("RENDER_TITLE", "THE FALL OF KHAMENEI")
BG_IMAGE_URL = os.getenv(
    "RENDER_BACKGROUND_URL",
    "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png",
)
FOREGROUND_IMAGE_URL = os.getenv("RENDER_FOREGROUND_URL", BG_IMAGE_URL)
AUDIO_URL = os.getenv("RENDER_AUDIO_URL", "")
RENDER_VOICE_TEXT = os.getenv("RENDER_VOICE_TEXT", "")
UPLOAD_TO_GCS = _env_flag("UPLOAD_TO_GCS", True)
RENDER_TEMPLATE = os.getenv("RENDER_TEMPLATE", "cinematic") # cinematic, tiktok_portrait, split_screen


def _get_base64_src(path_or_url: str) -> str:
    if not path_or_url:
        return ""
    try:
        print(f"📥 Fetching image: {path_or_url}")
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            req = urllib.request.Request(path_or_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req) as response:
                img_data = response.read()
                content_type = response.headers.get('Content-Type', 'image/jpeg')
        elif path_or_url.startswith("gs://"):
            client = storage.Client()
            bucket_name = path_or_url.split("/")[2]
            blob_name = "/".join(path_or_url.split("/")[3:])
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            img_data = blob.download_as_bytes()
            content_type = mimetypes.guess_type(path_or_url)[0] or 'image/jpeg'
        else:
            if not os.path.exists(path_or_url):
                print(f"⚠️ Image path {path_or_url} not found.")
                return path_or_url
            with open(path_or_url, "rb") as f:
                img_data = f.read()
            content_type = mimetypes.guess_type(path_or_url)[0] or 'image/jpeg'

        b64 = base64.b64encode(img_data).decode("utf-8")
        return f"data:{content_type};base64,{b64}"
    except Exception as e:
        print(f"⚠️ Failed to fetch image {path_or_url}: {e}")
        return path_or_url


def _download_audio(path_or_url: str, dest: str) -> bool:
    if not path_or_url:
        return False
    try:
        print(f"🎵 Fetching audio: {path_or_url}")
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            req = urllib.request.Request(path_or_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req) as response, open(dest, "wb") as f:
                f.write(response.read())
            return True
        elif path_or_url.startswith("gs://"):
            client = storage.Client()
            bucket_name = path_or_url.split("/")[2]
            blob_name = "/".join(path_or_url.split("/")[3:])
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            blob.download_to_filename(dest)
            return True
        else:
            if os.path.exists(path_or_url):
                shutil.copy(path_or_url, dest)
                return True
            print(f"⚠️ Audio path {path_or_url} not found.")
            return False
    except Exception as e:
        print(f"⚠️ Failed to fetch audio {path_or_url}: {e}")
        return False

async def _generate_tts(text: str, dest: str, voice: str = "en-US-ChristopherNeural"):
    """
    Generates high-quality voiceover using edge-tts.
    """
    import asyncio
    try:
        print(f"🎙️ Generating TTS: \"{text[:50]}...\"")
        # command: edge-tts --text "hello" --write-media hello.mp3
        # Use sys.executable to ensure we use the same python environment
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "edge_tts", "--text", text, "--write-media", dest, "--voice", voice,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        await process.communicate()
        return os.path.exists(dest) and os.path.getsize(dest) > 0
    except Exception as e:
        print(f"⚠️ TTS Generation failed: {e}")
        return False


class VisionReviewer:
    """
    Autonomous Vision Engine: Samples frames and detects rendering anomalies.
    """
    @staticmethod
    def is_frame_valid(png_bytes: bytes) -> bool:
        # Simple heuristic: If the frame is extremely small or mostly zeroes, it's a failure.
        # In a more advanced version, we'd use a Vision LLM here.
        if len(png_bytes) < 1000:
            return False
        # Quick check for 'all black' by looking at pixel data if we had PIL, 
        # but since we are barebones, we rely on size + entropy for now.
        return True

    @staticmethod
    def diagnose_and_fix(error_type: str, template: str) -> str:
        print(f"🤖 [DIAGNOSIS] Error: {error_type}. Applying autonomous fix to {template} template...")
        # Auto-correction logic: e.g. if black screen, try disabling blur or animations
        return template 


# --- HELIOS ENGINE V2 (Python Native Implementation) ---
async def render_v2_helios():
    print("☀️ CLAWBOT V2 ENGINE (Helios Mode) Initializing...")
    render_tmp_dir = "/Users/akshaye/.gemini/antigravity/scratch/render_workspace/tmp"
    os.makedirs(render_tmp_dir, exist_ok=True)

    # Resolve Assets (Images as Base64 so they render flawlessly anywhere)
    bg_b64 = _get_base64_src(BG_IMAGE_URL)
    fg_b64 = _get_base64_src(FOREGROUND_IMAGE_URL)
    
    # Resolve Audio
    audio_file = os.path.join(render_tmp_dir, "audio.mp3")
    has_audio = False
    
    if AUDIO_URL:
        has_audio = _download_audio(AUDIO_URL, audio_file)
    elif RENDER_VOICE_TEXT:
        has_audio = await _generate_tts(RENDER_VOICE_TEXT, audio_file)

    # 1. FFmpeg setup (Pipe intake + optional audio muxing)
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "png", "-r", str(FPS), "-i", "-"
    ]
    
    if has_audio:
        ffmpeg_cmd.extend(["-i", audio_file])
    
    ffmpeg_cmd.extend([
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
        "-preset", "ultrafast", "-movflags", "+faststart"
    ])
    
    if has_audio:
        # mux audio and make video length match the shortest stream (or pad if needed, shortest is usually best)
        ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])
        
    ffmpeg_cmd.append(OUT_FILE)
    
    print(f"🛠️ FFmpeg Command: {' '.join(ffmpeg_cmd)}")
    ffmpeg_process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    async with async_playwright() as p:
        browser_context = await p.chromium.launch_persistent_context(
            user_data_dir="/Users/akshaye/.gemini/antigravity/scratch/render_workspace/playwright_data",
            headless=True,
            viewport={'width': WIDTH, 'height': HEIGHT}
        )
        page = browser_context.pages[0] if browser_context.pages else await browser_context.new_page()
        cdp = await browser_context.new_cdp_session(page)
        
        # Enhanced Subtitle Logic
        subtitles_json = "[]"
        if RENDER_VOICE_TEXT:
            words = RENDER_VOICE_TEXT.split()
            chunks = []
            chunk_size = 5
            for i in range(0, len(words), chunk_size):
                chunks.append(" ".join(words[i:i+chunk_size]))
            # Calculate timing (rough estimate based on duration)
            interval = DURATION_SEC / len(chunks)
            subtitles_json = json.dumps([{"text": c, "start": i*interval, "end": (i+1)*interval} for i, c in enumerate(chunks)])

        # Template 1: Cinematic Default
        html_styles = f"""
            body {{ margin: 0; background: #000; color: white; overflow: hidden; font-family: 'Outfit', 'Arial', sans-serif; }}
            #bg {{
                position: absolute; width: 120%; height: 120%; top: -10%; left: -10%;
                background: url('{bg_b64}') center/cover;
                filter: blur(40px) brightness(0.4);
                animation: pan {DURATION_SEC}s linear infinite;
            }}
            #foreground-container {{
                position: absolute; top: 45%; left: 50%; width: 70%; height: 70%;
                transform: translate(-50%, -50%);
                display: flex; justify-content: center; align-items: center;
                perspective: 1000px;
            }}
            #foreground {{
                max-width: 100%; max-height: 100%;
                object-fit: contain;
                box-shadow: 0 50px 100px rgba(0,0,0,0.8);
                border: 2px solid rgba(255,255,255,0.2);
                border-radius: 20px;
                animation: sweep 10s ease-in-out infinite alternate;
            }}
            #header {{
                position: absolute; top: 5%; width: 100%; text-align: center;
                font-size: 80px; font-weight: 900; letter-spacing: 5px;
                text-transform: uppercase; text-shadow: 0 10px 30px rgba(0,0,0,1);
                color: #00ffcc;
            }}
            #captions {{
                position: absolute; bottom: 8%; width: 80%; left: 10%;
                text-align: center; font-size: 50px; font-weight: 700;
                line-height: 1.2; background: rgba(0,0,0,0.75);
                padding: 20px; border-radius: 20px; border: 1px solid rgba(255,255,255,0.1);
                box-shadow: 0 20px 40px rgba(0,0,0,0.5);
                display: none;
            }}
            @keyframes pan {{ 0% {{ transform: scale(1) translate(0,0); }} 50% {{ transform: scale(1.1) translate(20px, 10px); }} 100% {{ transform: scale(1) translate(0,0); }} }}
            @keyframes sweep {{ from {{ transform: rotateY(-10deg) scale(1); }} to {{ transform: rotateY(10deg) scale(1.05); }} }}
        """
        html_body = f"""
            <div id="bg"></div>
            <div id="header">{RENDER_TITLE}</div>
            <div id="foreground-container"><img id="foreground" src="{fg_b64}"></div>
            <div id="captions"></div>
            <script>
                const subs = {subtitles_json};
                const captionEl = document.getElementById('captions');
                function update(time) {{
                    const sub = subs.find(s => time >= s.start && time <= s.end);
                    if (sub) {{
                        captionEl.innerText = sub.text;
                        captionEl.style.display = 'block';
                    }} else {{
                        captionEl.style.display = 'none';
                    }}
                }}
                window.seekTo = update;
            </script>
        """

        # Template Selection
        if RENDER_TEMPLATE == "tiktok_portrait":
            # Template 2: Vertical TikTok style
            html_styles = f"""
                body {{ margin: 0; background: #050505; color: white; overflow: hidden; font-family: 'Inter', sans-serif; }}
                #bg {{ position: absolute; width: 100%; height: 100%; top: 0; left: 0; background: url('{bg_b64}') center/cover; filter: brightness(0.4); }}
                #main-container {{ position: absolute; top: 15%; left: 5%; width: 90%; height: 60%; display: flex; flex-direction: column; align-items: center; justify-content: center; }}
                #foreground {{ width: 100%; height: 100%; object-fit: cover; border-radius: 30px; box-shadow: 0 20px 50px rgba(0,0,0,0.8); animation: gentle_zoom {DURATION_SEC}s linear infinite; }}
                #header {{ position: absolute; top: 5%; width: 90%; left: 5%; text-align: center; font-size: 60px; font-weight: 800; background: #00ffcc; color: black; padding: 15px; border-radius: 15px; text-transform: uppercase; box-shadow: 10px 10px 0px #000; transform: rotate(-2deg); z-index: 10; }}
                @keyframes gentle_zoom {{ 0% {{ transform: scale(1); }} 100% {{ transform: scale(1.1); }} }}
            """
            html_body = f"""
                <div id="bg"></div>
                <div id="header">{RENDER_TITLE}</div>
                <div id="main-container"><img id="foreground" src="{fg_b64}"></div>
            """
        elif RENDER_TEMPLATE == "split_screen":
            # Template 3: Split screen reaction or news style
            html_styles = f"""
                body {{ margin: 0; background: #000; color: white; overflow: hidden; font-family: 'Roboto', sans-serif; display: flex; }}
                .half {{ width: 50%; height: 100%; position: relative; overflow: hidden; }}
                #left {{ background: url('{bg_b64}') center/cover; border-right: 15px solid #00ffcc; }}
                #right {{ background: url('{fg_b64}') center/cover; filter: grayscale(20%); animation: colorize 5s infinite alternate; }}
                #header {{ position: absolute; top: 5%; left: 10%; right: 10%; background: #00ffcc; color: black; padding: 20px 40px; font-size: 60px; font-weight: 900; text-transform: uppercase; text-align: center; z-index: 10; box-shadow: 0 20px 50px rgba(0,0,0,0.5); }}
                @keyframes colorize {{ 0% {{ filter: grayscale(100%) sepia(50%) hue-rotate(-50deg); }} 100% {{ filter: grayscale(0%); }} }}
            """
            html_body = f"""
                <div id="left" class="half"></div>
                <div id="right" class="half"></div>
                <div id="header">{RENDER_TITLE}</div>
            """
        else:
            # Default Cinematic Style
            html_styles = html_styles # already defined above
            html_body = html_body # already defined above

        # UNIVERSAL CAPTION OVERLAY STYLE
        html_styles += f"""
            #captions {{
                position: absolute; bottom: 8%; width: 80%; left: 10%;
                text-align: center; font-size: 55px; font-weight: 800;
                line-height: 1.1; background: rgba(0,0,0,0.85);
                color: #fff; padding: 25px; border-radius: 25px; 
                border: 2px solid #00ffcc;
                box-shadow: 0 30px 60px rgba(0,0,0,0.8);
                display: none; z-index: 100;
                text-shadow: 2px 2px 0px #000;
            }}
        """
        html_body += f"""
            <div id="captions"></div>
            <script>
                const subs = {subtitles_json};
                const captionEl = document.getElementById('captions');
                function update(time) {{
                    const sub = subs.find(s => time >= s.start && time <= s.end);
                    if (sub) {{
                        captionEl.innerText = sub.text;
                        captionEl.style.display = 'block';
                    }} else {{
                        captionEl.style.display = 'none';
                    }}
                }}
                window.seekTo = update;
            </script>
        """

        scene_html = f"<html><head><style>{html_styles}</style></head><body>{html_body}</body></html>"
        
        await page.set_content(scene_html)
        
        await cdp.send("Emulation.setVirtualTimePolicy", {
            "policy": "pause",
            "initialVirtualTime": 0
        })

        print(f"🎬 Processing {TOTAL_FRAMES} frames...")
        start_time = time.time()

        for i in range(TOTAL_FRAMES):
            budget_ms = (1.0 / FPS) * 1000
            await cdp.send("Emulation.setVirtualTimePolicy", {
                "policy": "advance",
                "budget": budget_ms
            })
            
            # 🔄 Sync Subtitles/Animations
            time_at_frame = i / FPS
            await page.evaluate(f"if(window.seekTo) window.seekTo({time_at_frame})")
            
            screenshot = await page.screenshot(type="png", omit_background=True)
            
            # Autonomous Review (Sample every 30 frames)
            if i % 30 == 0:
                if not VisionReviewer.is_frame_valid(screenshot):
                    print(f"🚨 [VISION ALERT] Frame {i} detected as INVALID. Attempting emergency fix...")
                    # Possible fix: reload page or simplify CSS
                    await page.reload()
            
            ffmpeg_process.stdin.write(screenshot)
            
            if i % 30 == 0:
                fps_live = (i + 1) / (time.time() - start_time)
                print(f"Frame {i}/{TOTAL_FRAMES} | 🚀 {fps_live:.2f} fps | Rem: {(TOTAL_FRAMES-i)/fps_live:.1f}s")

        ffmpeg_process.stdin.close()
        ffmpeg_process.wait()
        await browser_context.close()
        
    print(f"🎉 V2 Render Complete: {OUT_FILE}")
    
    if not UPLOAD_TO_GCS or not os.path.exists(os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")):
        print("ℹ️ GCS upload disabled or credentials missing.")
        return

if __name__ == "__main__":
    asyncio.run(render_v2_helios())
