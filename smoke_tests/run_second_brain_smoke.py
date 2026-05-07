#!/usr/bin/env python3
import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from openai import OpenAI

ROOT_DIR = Path(__file__).resolve().parents[1]
RESEARCH_DIR = ROOT_DIR / "research-agents"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(RESEARCH_DIR) not in sys.path:
    sys.path.insert(0, str(RESEARCH_DIR))

from claw_memory import MemoryStore
from agents.script_writer_agent import ScriptWriterAgent
from agents.youtube_agent import YouTubeAgent
from utils.storage import ResultStore


def ok(message: str) -> None:
    print(f"[OK] {message}")


def fail(message: str) -> None:
    print(f"[FAIL] {message}")
    raise SystemExit(1)


def require(condition: bool, message: str) -> None:
    if not condition:
        fail(message)
    ok(message)


def start_server(port: int) -> subprocess.Popen:
    env = os.environ.copy()
    env["PORT"] = str(port)
    process = subprocess.Popen(
        [str(ROOT_DIR / "venv" / "bin" / "python"), str(ROOT_DIR / "dashboard" / "server.py")],
        cwd=ROOT_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.time() + 20
    url = f"http://127.0.0.1:{port}/api/state"
    while time.time() < deadline:
        try:
            response = requests.get(url, timeout=1)
            if response.ok:
                ok(f"Server booted on port {port}")
                return process
        except Exception:
            time.sleep(0.5)
    output = ""
    if process.stdout:
        try:
            output = process.stdout.read()
        except Exception:
            output = ""
    process.kill()
    fail(f"Server failed to boot on port {port}. Output: {output}")
    return process


def stop_server(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


def test_nim_connectivity() -> None:
    api_key = os.getenv("NVIDIA_API_KEY")
    require(bool(api_key), "NVIDIA_API_KEY is loaded")
    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
    )
    response = client.chat.completions.create(
        model=os.getenv("NVIDIA_NIM_MODEL", "meta/llama-3.1-70b-instruct"),
        messages=[{"role": "user", "content": "Reply with exactly: NIM_SMOKE_OK"}],
        temperature=0,
        max_tokens=8,
    )
    text = (response.choices[0].message.content or "").strip()
    require(text == "NIM_SMOKE_OK", "NIM completion returned the expected payload")


def test_memory_store() -> None:
    store = MemoryStore()
    snapshot = store.snapshot()
    require("board" in snapshot and "channel_bibles" in snapshot, "Memory snapshot returns core second-brain structures")
    ctx = store.build_writer_context()
    require("OPERATOR MEMORY" in ctx and "LEARNED RULES" in ctx, "Writer context is assembled from persistent memory")


def test_api_smoke(port: int) -> None:
    base = f"http://127.0.0.1:{port}"
    state = requests.get(f"{base}/api/state", timeout=5).json()
    require("board" in state and "feedback_engine" in state, "API /api/state returns second-brain payload")

    brief_resp = requests.post(
        f"{base}/api/brief",
        json={
            "title": "Smoke Test Brief",
            "angle": "Prove the orchestration path works end to end.",
            "goal": "Return a valid run and board card.",
            "target_creators": ["Johnny Harris"],
            "constraints": ["hook in 15 seconds"],
        },
        timeout=10,
    ).json()
    require(brief_resp.get("status") == "queued", "API /api/brief queues a run")

    feedback_resp = requests.post(
        f"{base}/api/feedback",
        json={
            "change": "Tightened the opening.",
            "lesson": "Lead with stakes before exposition.",
            "channels": ["Smoke Channel"],
            "systems": ["writer-room"],
        },
        timeout=10,
    ).json()
    require(feedback_resp.get("status") == "learned", "API /api/feedback persists a lesson")

    profile_resp = requests.post(
        f"{base}/api/creator-profile",
        json={
            "creator": "Smoke Creator",
            "videos_analyzed": 3,
            "transcript_count": 2,
            "avg_title_length": 48.2,
            "question_title_ratio": 0.33,
            "top_title_phrases": [["why this", 2]],
            "sample_hooks": ["You think this story starts here. It does not."],
        },
        timeout=10,
    ).json()
    require(profile_resp.get("status") == "ok", "API /api/creator-profile persists creator intel")

    bible_resp = requests.post(
        f"{base}/api/channel-bible",
        json={
            "name": "Smoke Channel",
            "thesis": "Stress test the channel doctrine path.",
            "voice": "Sharp and clear.",
            "current_experiment": "Short hooks.",
            "guardrails": ["No lecture mode"],
        },
        timeout=10,
    ).json()
    require(bible_resp.get("status") == "ok", "API /api/channel-bible persists doctrine")

    generated = requests.post(
        f"{base}/api/channel-bible/generate",
        json={"creator": "Smoke Creator", "channel_name": "Smoke Generated"},
        timeout=180,
    ).json()
    require(generated.get("status") == "ok", "API /api/channel-bible/generate synthesizes doctrine from creator intel")

    writer_context = requests.get(f"{base}/api/writer-context", timeout=10).json().get("context", "")
    require("Lead with stakes before exposition." in writer_context, "API /api/writer-context reflects persisted lessons")


async def run_youtube_agent_smoke(temp_output: str) -> None:
    memory = MemoryStore()
    before = len(memory.list_collection("creator_profiles"))
    store = ResultStore(temp_output, "YouTube Agent Smoke")
    agent = YouTubeAgent(
        {
            "topic": "Johnny Harris",
            "youtube_creator_seeds": ["https://www.youtube.com/@JohnnyHarris"],
            "youtube_analyze_creators": True,
            "max_videos_per_channel": 1,
            "youtube_sub_lang": "en",
        },
        store,
    )
    count = await agent.start()
    store.save_to_disk()
    after = len(memory.list_collection("creator_profiles"))
    require(count >= 1 or after > before, "YouTube agent completed a live creator-intel pass")


async def run_script_writer_smoke(temp_output: str) -> None:
    store = ResultStore(temp_output, "Script Writer Smoke")
    store.add(
        "web_scraper",
        {
            "type": "web_page",
            "url": "https://example.com/economy",
            "title": "Example economy brief",
            "content": (
                "Economic stress spreads through attention before it appears in official data. "
                "Creators who package uncertainty as consequence can own the narrative. "
                "A mortgage shock in one town can become a proxy for national anxiety."
            ),
        },
    )
    store.add(
        "youtube",
        {
            "type": "creator_profile",
            "creator": "Johnny Harris",
            "top_title_phrases": [["why the", 6], ["the real reason", 4]],
            "sample_hooks": [
                "Most people think this story starts here. It does not.",
                "This border should not exist the way it does.",
            ],
        },
    )

    agent = ScriptWriterAgent(
        {
            "topic": "Economic narrative shock",
            "script_word_count": 180,
            "script_channel": "Smoke Generated",
            "script_tone": "urgent, intelligent, cinematic",
            "script_research_model": "meta/llama-3.3-70b-instruct",
            "script_reasoning_model": "meta/llama-3.3-70b-instruct",
            "script_creative_model": "meta/llama-3.3-70b-instruct",
            "script_request_timeout_sec": 30,
            "script_research_max_tokens": 600,
            "script_structure_max_tokens": 700,
            "script_creative_max_tokens": 1200,
            "script_polish_max_tokens": 1200,
        },
        store,
    )
    count = await agent.start()
    script_path = Path(store.base_dir) / "script.md"
    require(count == 1 and script_path.exists(), "Script writer produced a script file")
    text = script_path.read_text(encoding="utf-8")
    require("[Script generation failed:" not in text and len(text.split()) > 120, "Script writer returned a substantive draft")


def test_editing_brain_plan(temp_output: str) -> None:
    manifest = Path(temp_output) / "generated_manifest.json"
    report = Path(temp_output) / "editing_plan_report.json"
    cmd = [
        str(ROOT_DIR / ".venv" / "bin" / "python"),
        str(ROOT_DIR / "research-agents" / "video_studio" / "nim_editing_brain.py"),
        "plan",
        "--title",
        "Editing Brain Smoke",
        "--script-path",
        str(ROOT_DIR / "notes" / "mobster_script_from_downloads.txt"),
        "--public-dir",
        str(ROOT_DIR / "mobster-video" / "public"),
        "--assets-dir",
        str(ROOT_DIR / "mobster-video" / "public" / "images"),
        "--assets-dir",
        str(ROOT_DIR / "mobster-video" / "public" / "assets" / "generated"),
        "--audio-path",
        str(ROOT_DIR / "research-agents" / "output" / "production" / "assets" / "audio" / "voiceover.mp3"),
        "--output-manifest",
        str(manifest),
        "--output-report",
        str(report),
        "--max-scenes",
        "4",
        "--no-vision-asset-annotate",
    ]
    result = subprocess.run(cmd, cwd=ROOT_DIR, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        fail(f"Editing brain plan failed: {result.stderr or result.stdout}")
    require(manifest.exists() and report.exists(), "Editing brain generated manifest and plan report")
    manifest_payload = json.loads(manifest.read_text(encoding="utf-8"))
    report_payload = json.loads(report.read_text(encoding="utf-8"))
    require(bool(manifest_payload.get("scenes")), "Editing brain manifest contains scenes")
    first_scene = manifest_payload["scenes"][0]
    design = first_scene.get("design", {})
    require(bool(design.get("stylePack")), "Editing brain manifest includes per-scene style packs")
    require(bool(design.get("captionStyle")), "Editing brain manifest includes caption style metadata")
    require(bool(design.get("fontPair")), "Editing brain manifest includes font pair metadata")
    require(bool(report_payload.get("style_pack_counts")), "Editing brain report tracks style-pack counts")
    require(bool(report_payload.get("scene_designs")), "Editing brain report includes scene design summaries")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8123)
    args = parser.parse_args()

    load_dotenv(RESEARCH_DIR / ".env")
    require((ROOT_DIR / "venv" / "bin" / "python").exists(), "Server virtualenv exists")
    require((ROOT_DIR / ".venv" / "bin" / "python").exists(), "Research virtualenv exists")

    test_nim_connectivity()
    test_memory_store()

    server = start_server(args.port)
    try:
        test_api_smoke(args.port)
    finally:
        stop_server(server)

    temp_root = tempfile.mkdtemp(prefix="claw-smoke-")
    try:
        asyncio.run(run_youtube_agent_smoke(temp_root))
        asyncio.run(run_script_writer_smoke(temp_root))
        test_editing_brain_plan(temp_root)
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)

    ok("All smoke tests passed")


if __name__ == "__main__":
    main()
