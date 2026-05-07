#!/usr/bin/env python3
"""
run_video.py — Single entry point to make a video from any topic.

Usage:
  python run_video.py "The fall of FTX" --duration 90 --style editorial-documentary
  python run_video.py "FTX" --audio /path/to/my_voiceover.mp3   # bring your own audio
  python run_video.py "FTX" --tts                                # auto-generate with open-source TTS
  python run_video.py "BoJack Horseman S1" --show bojack --duration 600
  python run_video.py --status                  # Show all projects
  python run_video.py --project <slug>          # Resume or inspect a project

This replaces the scattered scripts. One command, full pipeline.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "research-agents"))

# Load environment variables from research-agents/.env
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT_DIR / "research-agents" / ".env")
except ImportError:
    pass  # dotenv not installed — env vars must be set manually

from project_manager import create_project, list_projects, print_projects, get_project
from creative_director import CreativeDirector


async def run_research_pipeline(project, config: dict):
    """Run image download → (optional vision QA) → asset selection."""
    from utils.storage import ResultStore
    from agents.image_agent import ImageAgent
    from agents.vision_agent import VisionAgent
    from agents.asset_selector import AssetSelector

    project.advance_stage("researching", 10)
    assets_dir = str(project.assets_dir())
    fast_mode = config.get("fast", False)
    image_topic = config.get("image_topic") or project.state.topic

    print(f"\n[Pipeline] 🔍 Fetching images: {image_topic[:60]}")

    research_config = {
        "topic": image_topic,
        "max_images": config.get("max_images", 40),
        "search_images": True,
        "vision_analyze_downloaded": not fast_mode,
        "min_documentary_score": 2 if fast_mode else 4,
    }

    store = ResultStore(output_dir=assets_dir, topic=image_topic)

    # Phase 1: Download images
    img_agent = ImageAgent(config=research_config, store=store)
    img_count = await img_agent.run()
    print(f"[Pipeline]   Downloaded: {img_count} images")
    store.save_to_disk()

    if fast_mode:
        # Skip vision QA — treat all downloaded images as approved
        print(f"[Pipeline] ⚡ Fast mode: skipping vision QA, using all {img_count} images")
        image_results = store.get("image")
        for item in image_results:
            store.add("vision", {
                "type": "image_analysis",
                "image_path": item.get("filepath"),
                "filename": Path(item.get("filepath", "")).name,
                "analysis": "",
                "structured": {"documentary_score": 5, "evidence_value": "medium",
                               "clutter": "low", "human_presence": "unknown", "usable": True},
                "caption": item.get("caption", ""),
                "tags": [],
                "best_use": "background",
                "documentary_score": 5,
                "evidence_value": "medium",
                "usable": True,
            })
        store.save_to_disk()
    else:
        # Full vision QA
        project.advance_stage("vision_qa", 40)
        print(f"[Pipeline] 🎨 Running vision QA ({img_count} images, ~{img_count*15}s)...")
        vision_agent = VisionAgent(config=research_config, store=store)
        await vision_agent.start()
        store.save_to_disk()

    # Asset selection
    project.advance_stage("asset_select", 60)
    selector = AssetSelector(
        config=research_config,
        store=store,
        project_assets_dir=assets_dir,
    )
    approved_count = await selector.run()
    # The AssetSelector already saved the manifest to assets_dir/assets_manifest.json
    print(f"[Pipeline] ✅ {approved_count} assets approved")
    return approved_count


async def generate_audio(project, script: str, voice_id: str = None):
    """Generate voiceover using ElevenLabs."""
    elevenlabs_key = os.getenv("ELEVENLABS_API_KEY")
    if not elevenlabs_key:
        print("[Pipeline] ⚠ No ELEVENLABS_API_KEY. Skipping audio generation.")
        return None

    try:
        import aiohttp
        voice = voice_id or os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")  # Rachel default

        # Strip [VISUAL:] and [BEAT] tags from script for TTS
        import re
        clean_script = re.sub(r"\[VISUAL:[^\]]+\]", "", script)
        clean_script = re.sub(r"\[BEAT\]", "...", clean_script)
        clean_script = re.sub(r"\n{3,}", "\n\n", clean_script).strip()

        audio_path = project.audio_dir() / "voiceover.mp3"
        project.advance_stage("audio_gen", 70)
        print(f"[Pipeline] 🎙 Generating voiceover ({len(clean_script.split())} words)")

        headers = {
            "xi-api-key": elevenlabs_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": clean_script,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                headers=headers,
                json=payload,
            ) as resp:
                if resp.status == 200:
                    audio_data = await resp.read()
                    audio_path.write_bytes(audio_data)
                    project.state.audio_path = str(audio_path.relative_to(project.dir))
                    project.save()
                    print(f"[Pipeline] ✅ Audio saved: {audio_path}")
                    return str(audio_path)
                else:
                    error = await resp.text()
                    print(f"[Pipeline] ✗ ElevenLabs error: {resp.status} {error[:200]}")
                    return None
    except Exception as e:
        print(f"[Pipeline] ✗ Audio generation failed: {e}")
        return None


_ASSET_SERVER = None

def _start_asset_server(serve_dir: str, port: int = 9876) -> int:
    """Start a local HTTP server so Remotion can load images via http://localhost:PORT/."""
    import http.server, threading

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=serve_dir, **kwargs)
        def log_message(self, fmt, *args):
            pass  # silence request logs

    global _ASSET_SERVER
    if _ASSET_SERVER:
        try:
            _ASSET_SERVER.shutdown()
        except Exception:
            pass
    server = http.server.HTTPServer(("localhost", port), QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _ASSET_SERVER = server
    return port


def build_remotion_props(project, assets_manifest: list, audio_path: str = None) -> dict:
    """Stage all media into a flat serve dir, spin up HTTP server, return props."""
    import shutil
    duration_sec = project.state.duration_sec

    # Flat staging dir — all images + audio in one place for the HTTP server
    serve_dir = project.dir / "render_assets"
    serve_dir.mkdir(exist_ok=True)

    if not assets_manifest:
        raise ValueError("No approved assets to render with.")

    # Copy images to serve_dir
    scenes = []
    total_score = sum(a.get("selection_score", 1.0) for a in assets_manifest)

    for asset in assets_manifest:
        fp = asset.get("filepath") or asset.get("image_path")
        image_url = ""

        if fp and Path(fp).exists():
            dest_name = Path(fp).name
            shutil.copy(fp, serve_dir / dest_name)
            image_url = f"http://localhost:9876/{dest_name}"
        elif asset.get("source_url"):
            image_url = asset["source_url"]  # remote URL, no server needed

        weight = asset.get("selection_score", 1.0) / max(total_score, 0.001)
        scene_duration = max(3.0, duration_sec * weight)

        scenes.append({
            "imageUrl": image_url,
            "durationSec": round(scene_duration, 2),
            "caption": asset.get("caption", ""),
            "motionPreset": _pick_motion(asset),
            "transitionIn": "soft-fade",
        })

    # Filter out scenes with no image URL
    scenes = [s for s in scenes if s["imageUrl"]]
    if not scenes:
        raise ValueError("No usable image URLs in manifest.")

    # Copy audio to serve_dir
    audio_url = ""
    if audio_path and Path(audio_path).exists():
        audio_dest = serve_dir / Path(audio_path).name
        shutil.copy(audio_path, audio_dest)
        audio_url = f"http://localhost:9876/{Path(audio_path).name}"
        print(f"[Remotion] 🎵 Audio staged: {Path(audio_path).name}")

    # Start HTTP server serving the staging dir
    _start_asset_server(str(serve_dir), port=9876)
    print(f"[Remotion] 🌐 Asset server: http://localhost:9876/ ({len(scenes)} images)")

    # Normalize scene durations to fill exact video duration
    total = sum(s["durationSec"] for s in scenes)
    scale = duration_sec / total
    for s in scenes:
        s["durationSec"] = round(s["durationSec"] * scale, 2)

    print(f"[Remotion] 🖼  {len(scenes)} scenes → {duration_sec}s video")

    return {
        "audioUrl": audio_url,
        "scenes": scenes,
        "title": project.state.title,
        "stylePack": project.state.style_pack,
        "showTitle": True,
        "captionWords": [],
    }


def _pick_motion(asset: dict) -> str:
    best_use = (asset.get("best_use") or "").lower()
    if "hero" in best_use or "feature" in best_use:
        return "documentary-push"
    if "archive" in best_use or "document" in best_use:
        return "slow-drift"
    if "background" in best_use:
        return "parallax-glide"
    return "documentary-push"


def trigger_remotion_render(project, props: dict) -> bool:
    """Write props.json and run Remotion render CLI. Media already copied by build_remotion_props."""
    import subprocess
    remotion_dir = ROOT_DIR / "bojack-video"
    props_path = remotion_dir / "props.json"

    with open(props_path, "w") as f:
        json.dump(props, f, indent=2)

    output_path = project.output_dir() / f"{project.slug}.mp4"

    # On cloud (Linux container) we need software WebGL + no sandbox.
    # Detected by PUPPETEER_EXECUTABLE_PATH being set in the Docker env.
    is_cloud = bool(os.getenv("PUPPETEER_EXECUTABLE_PATH"))
    concurrency = "4" if is_cloud else "2"

    cmd = [
        "npx", "remotion", "render",
        "src/index.ts",
        "DocumentaryMain",
        str(output_path),
        "--props=./props.json",
        f"--concurrency={concurrency}",
        "--jpeg-quality=60",
    ]
    if is_cloud:
        cmd += [
            "--gl=swiftshader",
            "--chrome-flag=--no-sandbox",
            "--chrome-flag=--disable-setuid-sandbox",
        ]

    project.advance_stage("rendering", 80)
    print(f"\n[Pipeline] 🎬 Rendering: {output_path.name}")
    print(f"[Pipeline]    cmd: {' '.join(cmd[:6])} ...")

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(remotion_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                print(f"  [remotion] {line}")
        proc.wait()
        if proc.returncode == 0:
            print(f"\n[Pipeline] ✅ Render complete: {output_path}")
            project.complete(output_path=str(output_path.relative_to(project.dir)))
            return True
        else:
            print(f"\n[Pipeline] ✗ Render exited with code {proc.returncode}")
            project.fail(f"Render failed (exit {proc.returncode})")
            return False
    except Exception as e:
        print(f"[Pipeline] ✗ Render error: {e}")
        project.fail(f"Render error: {e}")
        return False


async def make_video(
    topic: str,
    duration: int = 60,
    style: str = "editorial-documentary",
    show: str = None,
    skip_research: bool = False,
    audio_file: str = None,
    use_tts: bool = False,
    fast: bool = False,
    image_topic: str = None,
):
    """Full pipeline: topic → script → assets → audio → render."""
    print(f"\n{'='*60}")
    print(f" CLAW BOT — Making: {topic}")
    print(f" Duration: {duration}s | Style: {style}")
    print(f"{'='*60}\n")

    # 1. Create project
    project = create_project(topic, duration_sec=duration, style_pack=style, show_source=show)
    print(f"[Pipeline] 📁 Project: {project.slug}")

    # 2. Generate script (or use pre-written override from cloud job)
    project.advance_stage("scripting", 20)
    script_override = os.getenv("SCRIPT_OVERRIDE", "").strip()
    if script_override and Path(script_override).exists():
        voice_text = Path(script_override).read_text(encoding="utf-8").strip()
        script = {"title": topic[:80], "voice_text": voice_text, "visual_cues": []}
        print(f"[Pipeline] ✍️  Using pre-written script ({len(voice_text.split())} words)")
    else:
        print(f"[Pipeline] ✍️  Generating script...")
        cd = CreativeDirector()
        scripts = cd.generate_scripts(topic=topic, count=1, duration=duration)
        if not scripts:
            project.fail("Script generation failed")
            return
        script = scripts[0]

    project.write_script(script["voice_text"])
    project.state.title = script["title"]
    project.save()
    print(f"[Pipeline] ✅ Script: {script['title']}")
    print(f"[Pipeline]    {len(script['voice_text'].split())} words")

    # 3. Frame splice (if show provided) OR image search
    if show and not skip_research:
        project.advance_stage("frame_splice", 35)
        print(f"[Pipeline] 🎞  Splicing frames from show: {show}")
        from video_studio.frame_splicer import splice
        manifest = splice(
            script_path=str(project.script_file()),
            show_name=show,
            output_dir=str(project.frames_dir()),
        )
        project.state.frames_extracted = manifest.get("extracted", 0)
        project.save()

        # Use extracted frames as assets
        assets = [
            {
                "filepath": f["frame_path"],
                "caption": f["cue"],
                "selection_score": f["match_score"] + 0.5,
                "approved": True,
                "best_use": "hero",
            }
            for f in manifest.get("frames", [])
            if f.get("frame_path")
        ]
        project.write_assets_manifest(assets)
        print(f"[Pipeline] ✅ {len(assets)} frames extracted")
    elif not skip_research:
        approved_count = await run_research_pipeline(project, {
            "max_images": 40,
            "fast": fast,
            "image_topic": image_topic,
        })
        if approved_count < 3:
            print(f"[Pipeline] ⚠ Only {approved_count} assets approved. Video may look sparse.")

    # 4. Audio — manual file, open-source TTS, or ElevenLabs
    if audio_file and Path(audio_file).exists():
        import shutil
        dest = project.audio_dir() / Path(audio_file).name
        shutil.copy(audio_file, dest)
        project.state.audio_path = str(dest.relative_to(project.dir))
        project.save()
        audio_path = str(dest)
        print(f"[Pipeline] 🎙 Using provided audio: {Path(audio_file).name}")
    elif use_tts:
        from tts_engine import generate_async as tts_generate
        audio_path = str(project.audio_dir() / "voiceover.mp3")
        project.advance_stage("audio_gen", 70)
        print(f"[Pipeline] 🎙 Generating open-source TTS voiceover...")
        ok = await tts_generate(script["voice_text"], audio_path)
        if ok:
            project.state.audio_path = str(Path(audio_path).relative_to(project.dir))
            project.save()
        else:
            audio_path = None
            print("[Pipeline] ⚠ TTS failed. Continuing without audio.")
    else:
        audio_path = await generate_audio(project, script["voice_text"])

    # 5. Load assets manifest and build props
    project.advance_stage("rendering", 75)
    assets_manifest_path = project.assets_manifest()
    if not assets_manifest_path.exists():
        project.fail("No assets manifest found")
        return

    with open(assets_manifest_path) as f:
        manifest_data = json.load(f)
    approved_assets = manifest_data.get("assets", []) if isinstance(manifest_data, dict) else manifest_data

    props = build_remotion_props(project, approved_assets, audio_path)

    # 6. Render
    success = trigger_remotion_render(project, props)

    if success:
        print(f"\n✅ DONE: {project.state.title}")
        print(f"   Output: {project.dir / project.state.output_path}")
        print(f"   Project: {project.slug}")
    else:
        print(f"\n❌ FAILED: Check project {project.slug} for details")


def main():
    parser = argparse.ArgumentParser(description="Claw Bot — Make AI video essays")
    parser.add_argument("topic", nargs="?", help="Topic for the video")
    parser.add_argument("--duration", type=int, default=60, help="Duration in seconds")
    parser.add_argument("--style", default="editorial-documentary",
                        choices=["editorial-documentary", "hybrid-social-explainer", "bold-motion-explainer"])
    parser.add_argument("--show", help="Show name for frame splicer (e.g. 'bojack')")
    parser.add_argument("--skip-research", action="store_true", help="Skip image research (use existing assets)")
    parser.add_argument("--audio", help="Path to existing voiceover MP3 — skip TTS entirely")
    parser.add_argument("--tts", action="store_true", help="Auto-generate voiceover using open-source TTS")
    parser.add_argument("--fast", action="store_true", help="Skip vision QA — use all images directly (much faster)")
    parser.add_argument("--image-topic", help="Override Pexels search topic (e.g. 'horse depression loneliness')")
    parser.add_argument("--status", action="store_true", help="Show all projects")
    parser.add_argument("--project", help="Inspect or resume a specific project slug")

    args = parser.parse_args()

    if args.status:
        print_projects()
        return

    if args.project:
        proj = get_project(args.project)
        print(json.dumps(
            {k: v for k, v in proj.state.__dict__.items() if v is not None},
            indent=2
        ))
        return

    if not args.topic:
        parser.print_help()
        return

    asyncio.run(make_video(
        topic=args.topic,
        duration=args.duration,
        style=args.style,
        show=args.show,
        skip_research=args.skip_research,
        audio_file=args.audio,
        use_tts=args.tts,
        fast=args.fast,
        image_topic=args.image_topic,
    ))


if __name__ == "__main__":
    main()
