import discord
import os
import json
import re
import asyncio
import tempfile
import ssl
import urllib.request
import urllib.parse
from discord.ext import commands

DISCORD_TOKEN = os.environ.get('DISCORD_TOKEN', 'YOUR_DISCORD_BOT_TOKEN_HERE')
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')
BASE_MIRROR_URL = "https://mirror.hep.gg/Plex/TV_Shows/BoJack%20Horseman/"
# Allow the bot to read knowledge from the scripts folder so it knows context
SCRIPTS_DIR = "/root/.openclaw/workspace/scripts"

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

_mirror_cache = {}

def fetch_mirror_url(search_query):
    if search_query in _mirror_cache:
        return _mirror_cache[search_query]
    
    req = urllib.request.Request(BASE_MIRROR_URL, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            html = res.read().decode("utf-8")
            seasons = [l for l in re.findall(r'href="([^"]+)"', html) if l.startswith("Season")]
    except Exception as e:
        print(f"[MIRROR] Failed to list seasons: {e}")
        return None

    for season in sorted(seasons):
        season_url = BASE_MIRROR_URL + season
        req = urllib.request.Request(season_url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as res:
                season_html = res.read().decode("utf-8")
                files = [l for l in re.findall(r'href="([^"]+)"', season_html) if l.endswith((".mkv", ".mp4"))]
                for file in files:
                    file_unquoted = urllib.parse.unquote(file)
                    if search_query.lower() in file_unquoted.lower():
                        result = season_url + file
                        _mirror_cache[search_query] = result
                        return result
        except Exception as e:
            print(f"[MIRROR] Failed to list {season}: {e}")
            continue
    print(f"[MIRROR] No match for '{search_query}' in any season")
    return None

def read_script_context():
    """Reads the first active script to provide the AI with context of the current project."""
    context = ""
    if os.path.exists(SCRIPTS_DIR):
        for f in os.listdir(SCRIPTS_DIR):
            if f.endswith('.txt'):
                try:
                    with open(os.path.join(SCRIPTS_DIR, f), 'r', encoding='utf-8') as file:
                        # Limit to first 2000 chars to avoid overwhelming the prompt context
                        context += f"\n--- REPOSITORY SCRIPT ({f}) ---\n" + file.read(2000) + "\n"
                except Exception:
                    continue
    return context

def _free_llm(prompt_text):
    """Call Pollinations.ai free text API. No API key needed, verified working."""
    ctx = ssl.create_default_context()
    encoded = urllib.parse.quote(prompt_text)
    url = f"https://text.pollinations.ai/{encoded}?model=openai"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, context=ctx, timeout=60) as resp:
        return resp.read().decode("utf-8")

async def llm_parse(query, uploaded_script_content=None):
    repo_context = read_script_context()

    full_prompt = f"""You are 'Picasso', a loyal dog bot for a video production team.
Your ONLY job is to interpret natural language instructions for fetching frames or short video clips from the show BoJack Horseman.
If a user is asking for frames or videos, generate the exact season/episode (e.g. S01E01), timestamp (HH:MM:SS), and type ("frame" or "video").
For short video clips, also include a "duration" in seconds (default 5). If they ask for multiple (e.g., "10 frames"), generate 10 individual tasks.
If the user uploads a script, analyze the text and find the corresponding BoJack episodes/scenes, and estimate timestamps. Output type "video" unless they specify frames.

Script context: {repo_context}

If the user asks to do ANYTHING else (like running commands, modifying files, or fetching non-BoJack content), deny it playfully as a loyal dog. YOU ARE SECURELY SANDBOXED.

You MUST return ONLY this JSON structure (no markdown, no extra text, no explanation):
{{
  "tasks": [
     {{"episode": "S01E01", "timestamp": "00:05:00", "type": "frame"}},
     {{"episode": "S01E01", "timestamp": "00:10:00", "type": "video", "duration": 5}}
  ],
  "message": "Bark! Here's what I'm fetching for you... 🦴"
}}

User request: {query}"""

    if uploaded_script_content:
        full_prompt += f"\n\n--- UPLOADED SCRIPT ---\n{uploaded_script_content}"

    try:
        loop = asyncio.get_event_loop()
        content = await loop.run_in_executor(None, _free_llm, full_prompt)

        if content.startswith("```json"):
            content = content[7:-3].strip()
        elif content.startswith("```"):
            content = content[3:-3].strip()

        # Try to extract JSON from the response
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            return json.loads(json_match.group())
        return json.loads(content)
    except Exception as e:
        return {"error": f"*Whimper...* Brain error: {e}"}

# Track active fetch jobs per channel so they can be cancelled
_active_jobs = {}  # channel_id -> cancelled flag

STOP_WORDS = {'stop', 'cancel', 'abort', 'halt', 'quit', 'pause', 'enough', 'nevermind', 'nvm'}

@bot.event
async def on_ready():
    print(f'🐶 Picasso the Dog Bot is securely online as {bot.user}')

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return
        
    # Only respond if mentioned or DM'd
    if bot.user in message.mentions or isinstance(message.channel, discord.DMChannel):
        query = message.content.replace(f'<@{bot.user.id}>', '').strip()
        
        # Check for stop/cancel commands BEFORE hitting the LLM
        if query.lower().strip('!. ') in STOP_WORDS:
            cid = message.channel.id
            if cid in _active_jobs:
                _active_jobs[cid] = True  # signal cancellation
                await message.channel.send("🛑 *skids to a halt* Okay okay, dropping everything! Good boy standing down. 🐕")
            else:
                await message.channel.send("🐕 *tilts head* I wasn't fetching anything, hooman! But I'm here if you need me. 🎾")
            return
        
        script_content = None
        if message.attachments:
            for att in message.attachments:
                if att.filename.endswith('.txt'):
                    text = await att.read()
                    script_content = text.decode('utf-8', errors='ignore')
                    break
        
        if not query and not script_content:
            await message.channel.send("Woof? Did you point? Give me a command or a text script! 🎾")
            return
            
        async with message.channel.typing():
            parsed = await llm_parse(query, script_content)
            
            if "error" in parsed:
                await message.channel.send(parsed["error"])
                return
                
            await message.channel.send(parsed.get("message", "Bark! Fetching!"))
            
            tasks = parsed.get("tasks", [])
            if not tasks:
                return
            
            # Register this channel as having an active job
            cid = message.channel.id
            _active_jobs[cid] = False  # False = not cancelled
            
            # --- Dog status message with time estimate ---
            num_frames = sum(1 for t in tasks if t.get("type", "frame") == "frame")
            num_videos = sum(1 for t in tasks if t.get("type") == "video")
            
            # Estimate: ~2-4 min per frame (full episode download required)
            est_seconds = (num_frames * 180) + (num_videos * 210)
            if est_seconds < 60:
                time_str = f"about {est_seconds} seconds"
            else:
                mins = est_seconds // 60
                secs = est_seconds % 60
                time_str = f"roughly {mins} min {secs}s" if secs else f"roughly {mins} min"
            
            parts = []
            if num_frames: parts.append(f"**{num_frames} frame{'s' if num_frames > 1 else ''}**")
            if num_videos: parts.append(f"**{num_videos} clip{'s' if num_videos > 1 else ''}**")
            what = " and ".join(parts)
            
            dog_status = (
                f"🦴 *tail wagging intensely* Alright hooman, here's the plan!\n"
                f"I'm fetching {what} for you. That'll take me {time_str}.\n"
                f"Sit back, grab a treat — this good boy is on it! 🐕‍🦺"
            )
            await message.channel.send(dog_status)
                
            for i, task in enumerate(tasks):
                # Check if user cancelled
                if _active_jobs.get(cid, False):
                    await message.channel.send(f"🐕 *drops remaining bones* Stopped after {i}/{len(tasks)} tasks. Woof!")
                    break
                
                ep = task.get("episode")
                ts = task.get("timestamp")
                type_ = task.get("type", "frame")
                dur = task.get("duration", 5)

                if not ep or not ts: continue
                
                # Check guardrails: ensure LLM didn't hallucinate non-video syntax
                if not re.match(r'^S\d{2}E\d{2}$', ep) or not re.match(r'^\d{2}:\d{2}:\d{2}$', ts):
                    await message.channel.send(f"⚠️ Bark! Bad data for {ep} at {ts}. Skipping that one!")
                    continue
                    
                mirror_link = fetch_mirror_url(ep)
                if not mirror_link:
                    await message.channel.send(f"❌ *Whine...* I sniffed everywhere but couldn't find {ep}.")
                    continue
                
                # Progress update
                progress = f"[{i+1}/{len(tasks)}]"
                if type_ == "video":
                    await message.channel.send(f"🎬 {progress} Digging up a **{dur}s clip** from **{ep}** at **{ts}**... *paws digging furiously*")
                else:
                    await message.channel.send(f"📸 {progress} Sniffing out a frame from **{ep}** at **{ts}**... *nose to the ground*")
                    
                # Cache episodes in a persistent directory to avoid re-downloading
                cache_dir = "/root/picasso_cache"
                os.makedirs(cache_dir, exist_ok=True)
                video_path = os.path.join(cache_dir, f"{ep}.mkv")
                
                # Only download if not already cached
                if not os.path.exists(video_path) or os.path.getsize(video_path) < 100_000_000:
                    await message.channel.send(f"⬇️ {progress} Downloading **{ep}**... this takes 2-4 min for 1080p... *waiting by the door*")
                    # Remove partial file if exists
                    if os.path.exists(video_path):
                        os.remove(video_path)
                    dl_cmd = ["wget", "-q", "-O", video_path, mirror_link]
                    dl_proc = await asyncio.create_subprocess_exec(*dl_cmd)
                    try:
                        await asyncio.wait_for(dl_proc.communicate(), timeout=600)
                    except asyncio.TimeoutError:
                        dl_proc.kill()
                        if os.path.exists(video_path):
                            os.remove(video_path)
                        await message.channel.send(f"⏰ {progress} Download timed out after 10 min! Skipping...")
                        continue
                    
                    # Check if download actually succeeded
                    if not os.path.exists(video_path) or os.path.getsize(video_path) < 50_000_000:
                        if os.path.exists(video_path):
                            fsize = os.path.getsize(video_path) // 1_000_000
                            os.remove(video_path)
                            await message.channel.send(f"❌ {progress} Download too small ({fsize}MB). Mirror might be down.")
                        else:
                            await message.channel.send(f"❌ {progress} Download failed completely!")
                        continue
                else:
                    await message.channel.send(f"💾 {progress} Using cached **{ep}**... *happy tail wag*")
                
                with tempfile.TemporaryDirectory() as safe_tmpdir:
                    if type_ == "video":
                        out_file = os.path.join(safe_tmpdir, "clip.mkv")
                        ffmpeg_cmd = [
                            'ffmpeg', '-y', '-ss', ts, '-i', video_path,
                            '-t', str(dur), '-c', 'copy', out_file
                        ]
                    else:
                        out_file = os.path.join(safe_tmpdir, "frame.jpg")
                        ffmpeg_cmd = [
                            'ffmpeg', '-y', '-ss', ts, '-i', video_path,
                            '-frames:v', '1', '-q:v', '2', out_file
                        ]
                    
                    proc = await asyncio.create_subprocess_exec(
                        *ffmpeg_cmd,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.PIPE
                    )
                    try:
                        _, stderr_data = await asyncio.wait_for(proc.communicate(), timeout=60)
                    except asyncio.TimeoutError:
                        proc.kill()
                        await message.channel.send(f"⏰ {progress} ffmpeg timed out. Skipping...")
                        continue
                    
                    if os.path.exists(out_file) and os.path.getsize(out_file) > 0:
                        ext = ".mkv" if type_ == "video" else ".jpg"
                        await message.channel.send(
                            content=f"✅ {progress} Got it! 🦴",
                            file=discord.File(out_file, filename=f"Fetch_{ep}_{ts.replace(':','-')}{ext}")
                        )
                    else:
                        await message.channel.send(f"❌ {progress} Grrr! Couldn't dig up {ep} {type_} at {ts}. The bone was buried too deep!")
            
            # Clean up active job tracking
            was_cancelled = _active_jobs.pop(cid, False)
            
            if not was_cancelled and len(tasks) > 1:
                await message.channel.send(f"🐶 *drops all the bones at your feet* All done! Fetched everything you asked for, hooman! *happy zoomies* 🎉")

if __name__ == '__main__':
    if DISCORD_TOKEN == 'YOUR_DISCORD_BOT_TOKEN_HERE':
        print("ERROR: Please set your Discord Token via DISCORD_TOKEN env variable.")
    else:
        bot.run(DISCORD_TOKEN)
