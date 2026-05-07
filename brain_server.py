"""
ClawBot Brain — Telegram webhook bot on Cloud Run, powered by NVIDIA NIM.

Receives Telegram messages via webhook, interprets commands using NIM LLMs,
and dispatches research/production tasks.  Also exposes /health for readiness.
"""

import asyncio
import base64
import hashlib
import json
import logging
import mimetypes
import os
import re
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request
from pydantic import BaseModel

APP_ROOT = Path(__file__).resolve().parent
RESEARCH_AGENTS_DIR = APP_ROOT / "research-agents"
if RESEARCH_AGENTS_DIR.exists():
    sys.path.insert(0, str(RESEARCH_AGENTS_DIR))

# ---------------------------------------------------------------------------
# LLM helpers (NVIDIA NIM via OpenAI-compatible SDK)
# ---------------------------------------------------------------------------
try:
    from openai import OpenAI

    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    from google.cloud import storage

    STORAGE_AVAILABLE = True
except ImportError:
    STORAGE_AVAILABLE = False

try:
    import google.auth
    from google.auth.transport.requests import Request as GoogleAuthRequest
    from google.oauth2 import id_token as google_id_token

    GOOGLE_AUTH_AVAILABLE = True
except ImportError:
    GOOGLE_AUTH_AVAILABLE = False

try:
    from video_studio.bojack_timeline_tool import (
        ensure_local_video as bojack_ensure_local_video,
        extract_clip as bojack_extract_clip,
        load_index as bojack_load_index,
        lookup_query as bojack_lookup_query,
        match_script as bojack_match_script,
        retrieve_frames as bojack_retrieve_frames,
    )

    BOJACK_AVAILABLE = True
except ImportError as exc:
    BOJACK_AVAILABLE = False
    BOJACK_IMPORT_ERROR = str(exc)

# ---------------------------------------------------------------------------
# Config from env — NO hardcoded secrets
# ---------------------------------------------------------------------------
TG_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
NVIDIA_API_KEY = os.environ.get("NVIDIA_API_KEY", "")
NVIDIA_NIM_BASE_URL = os.environ.get(
    "NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"
)
# Model routing: different models for different tasks
NIM_CHAT_MODEL = os.environ.get(
    "NIM_CHAT_MODEL", "meta/llama-3.3-70b-instruct"
)
NIM_REASONING_MODEL = os.environ.get(
    "NIM_REASONING_MODEL", "deepseek-ai/deepseek-r1"
)
NIM_CREATIVE_MODEL = os.environ.get(
    "NIM_CREATIVE_MODEL", "writer/palmyra-creative-122b"
)
NIM_VISION_MODEL = os.environ.get(
    "NIM_VISION_MODEL", "meta/llama-3.2-90b-vision-instruct"
)
NIM_FALLBACK_MODEL = os.environ.get(
    "NIM_FALLBACK_MODEL", "meta/llama-3.1-70b-instruct"
)
GOOGLE_CLOUD_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "cogent-genre-488914-u2")
TELEGRAM_API_BASE_URL = os.environ.get("TELEGRAM_API_BASE_URL", "https://api.telegram.org").rstrip("/")
TELEGRAM_FILE_BASE_URL = os.environ.get("TELEGRAM_FILE_BASE_URL", TELEGRAM_API_BASE_URL).rstrip("/")
TELEGRAM_MEDIA_BUCKET = os.environ.get(
    "TELEGRAM_MEDIA_BUCKET",
    os.environ.get("FACTORY_RENDER_BUCKET", f"{GOOGLE_CLOUD_PROJECT}-renders"),
)
TELEGRAM_MEDIA_PREFIX = os.environ.get("TELEGRAM_MEDIA_PREFIX", "telegram_media").strip("/") or "telegram_media"
TELEGRAM_DOWNLOAD_LIMIT_MB = int(os.environ.get("TELEGRAM_DOWNLOAD_LIMIT_MB", "20"))
TELEGRAM_DOWNLOAD_LIMIT_BYTES = TELEGRAM_DOWNLOAD_LIMIT_MB * 1024 * 1024
TELEGRAM_SIGNED_URL_TTL_MIN = int(os.environ.get("TELEGRAM_SIGNED_URL_TTL_MIN", "1440"))
TELEGRAM_HISTORY_TURNS = max(2, int(os.environ.get("TELEGRAM_HISTORY_TURNS", "6")))
TELEGRAM_HISTORY_CHARS = max(200, int(os.environ.get("TELEGRAM_HISTORY_CHARS", "700")))
TELEGRAM_STATE_PREFIX = os.environ.get("TELEGRAM_STATE_PREFIX", "telegram_state").strip("/") or "telegram_state"
CLAWBOT_DASHBOARD_URL = os.environ.get("CLAWBOT_DASHBOARD_URL", "https://claw-dashboard-vx4u3uka2a-uc.a.run.app").rstrip("/")

ALLOWED_CHAT_IDS: set[int] = set()
_raw = os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS", "")
if _raw:
    ALLOWED_CHAT_IDS = {int(c.strip()) for c in _raw.split(",") if c.strip()}

PORT = int(os.environ.get("PORT", "8080"))
TELEGRAM_MODE = os.environ.get("TELEGRAM_MODE", "polling").strip().lower() or "polling"

log = logging.getLogger("brain")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
telegram_poller_task: asyncio.Task | None = None
storage_client: "storage.Client | None" = None
signing_credentials = None
chat_context_cache: dict[int, dict] = {}
bojack_index_cache: dict | None = None
BOJACK_INDEX_PATH = Path(
    os.environ.get(
        "BOJACK_INDEX_PATH",
        str(APP_ROOT / "research-agents/output/bojack/bojack_timeline_index.json"),
    )
).expanduser()
BOJACK_FRAME_OUTPUT_DIR = Path(
    os.environ.get(
        "BOJACK_FRAME_OUTPUT_DIR",
        str(APP_ROOT / "research-agents/output/bojack/frame_pulls/runtime"),
    )
).expanduser()
BOJACK_CLIP_OUTPUT_DIR = Path(
    os.environ.get(
        "BOJACK_CLIP_OUTPUT_DIR",
        str(APP_ROOT / "research-agents/output/bojack/clips"),
    )
).expanduser()
BOJACK_CACHE_DIR = Path(
    os.environ.get(
        "BOJACK_CACHE_DIR",
        str(APP_ROOT / "research-agents/output/bojack/video_cache"),
    )
).expanduser()

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(title="ClawBot Brain")

SYSTEM_PROMPT = """You are ClawBot Brain — an autonomous AI media factory assistant.
You help your operator (Akshaye) manage video production pipelines.

You can:
• Answer questions about the production pipeline status
• Help plan new video essays — research → script → edit plan → render
• Trigger research scrapes, script generation, or rendering tasks
• Provide status updates on running cloud jobs
• Discuss editorial and creative decisions

When the operator sends a command, interpret their intent and respond helpfully.
If a message is casual/conversational, respond naturally but stay concise.
Always reply in plain text suitable for Telegram (no markdown headers, use plain formatting).

Available pipeline stages:
1. community_scan — Scrape Reddit/GitHub for trending topics
2. creator_intel — Analyze YouTube creators for style reference
3. writer_room — Generate video essay scripts (uses DeepSeek + Palmyra Creative)
4. edit_plan — Create Remotion editing manifest from script + assets
5. render — Cloud-render final video via Remotion on Azure/GCP

When asked to trigger a stage, confirm what you'll do and note any missing inputs.

You also have a BoJack timeline retrieval system for episode/script/frame lookup.
When the operator asks for BoJack frame pulls, timeline verification, or exact episode matches,
use the dedicated BoJack tools instead of guessing."""

TELEGRAM_COMMANDS = [
    {"command": "help", "description": "Show command menu"},
    {"command": "status", "description": "Show cloud pipeline status"},
    {"command": "runs", "description": "List recent production runs"},
    {"command": "use", "description": "Set client/project/channel context"},
    {"command": "run", "description": "Pin the current run id"},
    {"command": "context", "description": "Show current context"},
    {"command": "reset", "description": "Clear saved context"},
    {"command": "pipeline", "description": "Start a new cloud pipeline"},
    {"command": "community", "description": "Run community scan stage"},
    {"command": "creator", "description": "Run creator intel stage"},
    {"command": "writer", "description": "Run writer room stage"},
    {"command": "edit", "description": "Run edit plan stage"},
    {"command": "renderjob", "description": "Run cloud render stage"},
    {"command": "stage", "description": "Trigger a stage for a run"},
    {"command": "render", "description": "Queue a cloud render"},
    {"command": "uploadlink", "description": "Mint a big-file cloud upload URL"},
    {"command": "bojack", "description": "BoJack lookup, frames, clips, and timeline status"},
    {"command": "lexicon", "description": "View Living Lexicon cloud job status and intelligence metrics"},
]


# ---------------------------------------------------------------------------
# Telegram helpers
# ---------------------------------------------------------------------------
TG_API = f"{TELEGRAM_API_BASE_URL}/bot{TG_BOT_TOKEN}"
TG_FILE_API = f"{TELEGRAM_FILE_BASE_URL}/file/bot{TG_BOT_TOKEN}"


def clamp_text(text: str, limit: int = 3500) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def safe_slug(value: str, *, default: str = "asset") -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", (value or "").strip()).strip("-._")
    return slug or default


def sizeof_fmt(value: int) -> str:
    size = float(max(value, 0))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} TB"


def get_storage_client() -> "storage.Client | None":
    global storage_client
    if not STORAGE_AVAILABLE:
        return None
    if storage_client is None:
        storage_client = storage.Client(project=GOOGLE_CLOUD_PROJECT)
    return storage_client


def get_signing_kwargs() -> dict:
    global signing_credentials
    if not GOOGLE_AUTH_AVAILABLE:
        return {}
    if signing_credentials is None:
        signing_credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    if not signing_credentials:
        return {}
    try:
        signing_credentials.refresh(GoogleAuthRequest())
    except Exception as exc:
        log.warning("Could not refresh signing credentials: %s", exc)
        return {}

    service_account_email = getattr(signing_credentials, "service_account_email", "")
    access_token = getattr(signing_credentials, "token", "")
    if service_account_email and access_token:
        return {
            "service_account_email": service_account_email,
            "access_token": access_token,
        }
    return {}


async def get_service_id_token(audience: str) -> str:
    if not GOOGLE_AUTH_AVAILABLE:
        raise RuntimeError("google-auth is not available in the brain runtime")
    token = await asyncio.to_thread(
        lambda: google_id_token.fetch_id_token(GoogleAuthRequest(), audience)
    )
    return token


async def dashboard_request(method: str, path: str, payload: dict | None = None) -> dict:
    url = f"{CLAWBOT_DASHBOARD_URL}{path}"
    headers = {}
    if CLAWBOT_DASHBOARD_URL.startswith("https://"):
        headers["Authorization"] = f"Bearer {await get_service_id_token(CLAWBOT_DASHBOARD_URL)}"
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.request(method, url, json=payload, headers=headers)
        response.raise_for_status()
        return response.json() if response.content else {}


def _context_blob_path(chat_id: int) -> str:
    return f"{TELEGRAM_STATE_PREFIX}/contexts/chat_{chat_id}.json"


def _read_chat_context_sync(chat_id: int) -> dict:
    client = get_storage_client()
    if client is None:
        return {}
    blob = client.bucket(TELEGRAM_MEDIA_BUCKET).blob(_context_blob_path(chat_id))
    if not blob.exists():
        return {}
    try:
        payload = json.loads(blob.download_as_text() or "{}")
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


async def load_chat_context(chat_id: int) -> dict:
    if chat_id in chat_context_cache:
        return chat_context_cache[chat_id]
    context = await asyncio.to_thread(_read_chat_context_sync, chat_id)
    chat_context_cache[chat_id] = context
    return context


def _write_chat_context_sync(chat_id: int, context: dict) -> None:
    client = get_storage_client()
    if client is None:
        return
    blob = client.bucket(TELEGRAM_MEDIA_BUCKET).blob(_context_blob_path(chat_id))
    blob.upload_from_string(json.dumps(context, indent=2) + "\n", content_type="application/json")


async def save_chat_context(chat_id: int, context: dict) -> None:
    chat_context_cache[chat_id] = context
    await asyncio.to_thread(_write_chat_context_sync, chat_id, context)


async def clear_chat_context(chat_id: int) -> None:
    chat_context_cache.pop(chat_id, None)
    client = get_storage_client()
    if client is None:
        return
    blob = client.bucket(TELEGRAM_MEDIA_BUCKET).blob(_context_blob_path(chat_id))
    if await asyncio.to_thread(blob.exists):
        await asyncio.to_thread(blob.delete)


def format_context(context: dict) -> str:
    lines = []
    labels = {
        "client": "Client",
        "project": "Project",
        "channel": "Channel",
        "run_id": "Run",
    }
    for key in ("client", "project", "channel", "run_id"):
        value = (context.get(key) or "").strip()
        if value:
            lines.append(f"{labels[key]}: {value}")
    history = context.get("chat_history") or []
    if isinstance(history, list) and history:
        lines.append(f"Memory: {len(history)} cached messages")
    if not lines:
        return "No client/project/channel/run context is set."
    return "\n".join(lines)


def apply_context_to_notes(notes: str, context: dict) -> str:
    parts = []
    base = (notes or "").strip()
    if base:
        parts.append(base)
    context_lines = []
    for key in ("client", "project", "channel"):
        value = (context.get(key) or "").strip()
        if value:
            context_lines.append(f"{key}: {value}")
    if context_lines:
        parts.append("Context:\n" + "\n".join(context_lines))
    return "\n\n".join(parts).strip()


def split_command_fields(arg_text: str) -> list[str]:
    if "|" in arg_text:
        return [part.strip() for part in arg_text.split("|") if part.strip()]
    return [part.strip() for part in arg_text.split() if part.strip()]


def normalize_chat_history(context: dict) -> list[dict]:
    history = context.get("chat_history") or []
    if not isinstance(history, list):
        return []
    cleaned: list[dict] = []
    for item in history:
        if not isinstance(item, dict):
            continue
        role = (item.get("role") or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue
        content = clamp_text(item.get("content") or "", limit=TELEGRAM_HISTORY_CHARS)
        if not content:
            continue
        cleaned.append({"role": role, "content": content})
    return cleaned[-(TELEGRAM_HISTORY_TURNS * 2) :]


def append_chat_history(context: dict, role: str, content: str) -> None:
    history = normalize_chat_history(context)
    normalized_role = (role or "").strip().lower()
    if normalized_role not in {"user", "assistant"}:
        return
    text = clamp_text(content or "", limit=TELEGRAM_HISTORY_CHARS)
    if not text:
        return
    history.append({"role": normalized_role, "content": text})
    context["chat_history"] = history[-(TELEGRAM_HISTORY_TURNS * 2) :]


def command_help_text() -> str:
    return (
        "ClawBot commands\n\n"
        "/help or /commands\n"
        "Show this menu.\n\n"
        "/status\n"
        "Show cloud services, jobs, and latest runs.\n\n"
        "/runs\n"
        "List recent production runs.\n\n"
        "/use client <name>\n"
        "/use project <name>\n"
        "/use channel <name>\n"
        "/run <run_id>\n"
        "Save working context so later commands need less typing.\n\n"
        "/context\n"
        "Show the current saved context.\n\n"
        "/reset\n"
        "/reset client\n"
        "/reset project\n"
        "/reset channel\n"
        "/reset run\n"
        "/reset history\n"
        "Clear saved context.\n\n"
        "/pipeline title | angle | notes\n"
        "Start a new cloud production pipeline and pin its run id.\n\n"
        "/community\n"
        "/creator\n"
        "/writer\n"
        "/edit\n"
        "/renderjob\n"
        "Run that stage against the pinned run.\n\n"
        "/stage community_scan\n"
        "/stage run_id | creator_intel\n"
        "/stage run_id | writer_room\n"
        "/stage run_id | edit_plan\n"
        "/stage run_id | render_job\n"
        "Trigger a stage on an existing run.\n\n"
        "/render title | seconds | channel\n"
        "Queue a cloud render job.\n\n"
        "/uploadlink filename.ext\n"
        "Mint a cloud upload URL for oversized files.\n\n"
        "/bojack help\n"
        "/bojack status\n"
        "/bojack lookup <query>\n"
        "/bojack frames <query> | matches | frames_per_match\n"
        "/bojack match <script block>\n"
        "/bojack clip S04E06 | 5.1 | 8.8 | optional-name.mp4\n"
        "Run exact BoJack episode/timeline/frame retrieval.\n\n"
        "You can chain commands by putting one slash command per line."
    )


def normalize_stage(value: str) -> str:
    stage = (value or "").strip().lower().replace("-", "_")
    aliases = {
        "community": "community_scan",
        "scan": "community_scan",
        "creator": "creator_intel",
        "intel": "creator_intel",
        "writer": "writer_room",
        "write": "writer_room",
        "edit": "edit_plan",
        "plan": "edit_plan",
        "render": "render_job",
    }
    return aliases.get(stage, stage)


def is_known_stage(value: str) -> bool:
    return normalize_stage(value) in {
        "community_scan",
        "creator_intel",
        "writer_room",
        "edit_plan",
        "render_job",
    }


def bojack_status_snapshot() -> dict:
    if not BOJACK_AVAILABLE:
        return {
            "ready": False,
            "reason": f"import_failed: {globals().get('BOJACK_IMPORT_ERROR', 'unknown')}",
            "indexPath": str(BOJACK_INDEX_PATH),
        }
    if not BOJACK_INDEX_PATH.exists():
        return {
            "ready": False,
            "reason": "index_missing",
            "indexPath": str(BOJACK_INDEX_PATH),
        }
    try:
        index = get_bojack_index()
    except Exception as exc:
        return {
            "ready": False,
            "reason": str(exc),
            "indexPath": str(BOJACK_INDEX_PATH),
        }
    return {
        "ready": True,
        "indexPath": str(BOJACK_INDEX_PATH),
        "episodeCount": index.get("episodeCount", 0),
        "episodesWithVideo": index.get("episodesWithVideo", 0),
        "episodesWithGcsUri": index.get("episodesWithGcsUri", 0),
        "generatedAt": index.get("generatedAt"),
        "cacheDir": str(BOJACK_CACHE_DIR),
    }


def get_bojack_index(force_reload: bool = False) -> dict:
    global bojack_index_cache
    if not BOJACK_AVAILABLE:
        raise RuntimeError(f"BoJack tooling is unavailable: {globals().get('BOJACK_IMPORT_ERROR', 'unknown import error')}")
    if not BOJACK_INDEX_PATH.exists():
        raise FileNotFoundError(f"BoJack index not found at {BOJACK_INDEX_PATH}")
    if bojack_index_cache is None or force_reload:
        bojack_index_cache = bojack_load_index(BOJACK_INDEX_PATH)
    return bojack_index_cache


def format_bojack_status_text(snapshot: dict) -> str:
    if not snapshot.get("ready"):
        return (
            "BoJack runtime is not ready.\n"
            f"Reason: {snapshot.get('reason', 'unknown')}\n"
            f"Index: {snapshot.get('indexPath', 'missing')}"
        )
    return (
        "BoJack runtime ready.\n"
        f"Index: {snapshot['indexPath']}\n"
        f"Episodes: {snapshot.get('episodeCount', 0)}\n"
        f"Local video: {snapshot.get('episodesWithVideo', 0)}\n"
        f"GCS video: {snapshot.get('episodesWithGcsUri', 0)}\n"
        f"Generated: {snapshot.get('generatedAt', 'unknown')}"
    )


def format_bojack_lookup_text(payload: dict, *, max_matches: int = 5) -> str:
    matches = payload.get("matches", [])[:max_matches]
    if not matches:
        return f"No BoJack matches found for: {payload.get('query', '')}"
    lines = [f"BoJack lookup: {payload.get('query', '')}"]
    for match in matches:
        source = "source ok" if match.get("sourceAvailable") else "placeholder only"
        lines.append(
            f"- {match.get('episodeId')} {match.get('startSec'):.3f}s-{match.get('endSec'):.3f}s | {source} | score {match.get('score')}"
        )
        lines.append(f"  {clamp_text(match.get('text', ''), limit=220)}")
    return "\n".join(lines)


def format_bojack_match_text(payload: dict, *, max_blocks: int = 4) -> str:
    results = payload.get("results", [])[:max_blocks]
    if not results:
        return "No BoJack script blocks produced usable matches."
    lines = [
        f"BoJack script match complete.",
        f"Blocks matched: {payload.get('matchedBlocks', 0)} / {payload.get('blockCount', 0)}",
    ]
    for block in results:
        lines.append("")
        lines.append(f"Block {block.get('blockIndex')}: {clamp_text(block.get('query', ''), limit=180)}")
        best = (block.get("matches") or [])[:2]
        if not best:
            lines.append("No strong match.")
            continue
        for match in best:
            lines.append(
                f"- {match.get('episodeId')} {match.get('startSec'):.3f}s-{match.get('endSec'):.3f}s | score {match.get('score')}"
            )
    return "\n".join(lines)


def format_bojack_frames_text(payload: dict) -> str:
    results = payload.get("results", [])
    if not results:
        return f"No BoJack frame pulls found for: {payload.get('query', '')}"
    lines = [f"BoJack frame pull: {payload.get('query', '')}"]
    for result in results:
        if result.get("placeholderRequired"):
            lines.append(
                f"- {result.get('episodeId')} placeholder {result.get('startSec'):.3f}s-{result.get('endSec'):.3f}s | {result.get('placeholderReason')}"
            )
            continue
        frame_paths = result.get("frames", [])
        lines.append(
            f"- {result.get('episodeId')} {result.get('extractionStartSec'):.3f}s-{result.get('extractionEndSec'):.3f}s | {len(frame_paths)} frames"
        )
        if frame_paths:
            lines.append(f"  First frame: {frame_paths[0]}")
    return "\n".join(lines)


async def run_bojack_lookup(query: str, *, top_k: int = 6, episode_limit: int = 5) -> dict:
    return await asyncio.to_thread(
        bojack_lookup_query,
        get_bojack_index(),
        query,
        top_k=max(top_k, 1),
        episode_limit=max(episode_limit, 1),
    )


async def run_bojack_match(script_text: str, *, top_k_per_block: int = 4, episode_limit: int = 5, max_blocks: int = 10) -> dict:
    return await asyncio.to_thread(
        bojack_match_script,
        get_bojack_index(),
        script_text,
        top_k_per_block=max(top_k_per_block, 1),
        episode_limit=max(episode_limit, 1),
        max_blocks=max(max_blocks, 1),
    )


async def run_bojack_frames(
    query: str,
    *,
    matches: int = 3,
    frames_per_match: int = 4,
    output_dir: Path | None = None,
) -> dict:
    target_dir = output_dir or (BOJACK_FRAME_OUTPUT_DIR / safe_slug(query, default="query"))
    return await asyncio.to_thread(
        bojack_retrieve_frames,
        get_bojack_index(),
        query=query,
        output_dir=target_dir,
        cache_dir=BOJACK_CACHE_DIR,
        matches=max(matches, 1),
        frames_per_match=max(frames_per_match, 1),
        clip_padding_sec=0.8,
    )


async def run_bojack_clip(
    *,
    episode_id: str,
    start_sec: float,
    end_sec: float,
    output_path: Path | None = None,
) -> dict:
    index = get_bojack_index()
    episode_key = (episode_id or "").strip().upper()
    episode = next(
        (item for item in index.get("episodes", []) if item.get("episodeId") == episode_key),
        None,
    )
    if not episode:
        raise FileNotFoundError(f"Could not find episode {episode_key}")
    local_video = await asyncio.to_thread(
        bojack_ensure_local_video,
        video_path=episode.get("videoPath"),
        gcs_uri=episode.get("gcsUri"),
        cache_dir=BOJACK_CACHE_DIR,
    )
    clip_name = output_path or (BOJACK_CLIP_OUTPUT_DIR / f"{episode_key}_{int(start_sec * 1000):08d}_{int(end_sec * 1000):08d}.mp4")
    clip_path = await asyncio.to_thread(
        bojack_extract_clip,
        video_path=local_video,
        start_sec=start_sec,
        end_sec=end_sec,
        output_path=clip_name,
    )
    return {
        "episodeId": episode_key,
        "startSec": round(start_sec, 3),
        "endSec": round(end_sec, 3),
        "localVideoPath": str(local_video),
        "clipPath": clip_path,
    }


async def command_bojack(arg_text: str) -> str:
    raw = (arg_text or "").strip()
    if not raw:
        return (
            "BoJack commands:\n"
            "/bojack status\n"
            "/bojack lookup <query>\n"
            "/bojack frames <query> | matches | frames_per_match\n"
            "/bojack match <script block>\n"
            "/bojack clip S04E06 | 5.1 | 8.8 | optional-name.mp4"
        )

    parts = raw.split(maxsplit=1)
    subcommand = parts[0].strip().lower()
    payload = parts[1].strip() if len(parts) > 1 else ""

    if subcommand in {"help", "status", "health"}:
        return format_bojack_status_text(bojack_status_snapshot())
    if subcommand in {"lookup", "find", "query"}:
        query = payload.strip()
        if not query:
            return "Usage: /bojack lookup <query>"
        return format_bojack_lookup_text(await run_bojack_lookup(query))
    if subcommand in {"frames", "frame"}:
        fields = split_command_fields(payload)
        if not fields:
            return "Usage: /bojack frames <query> | matches | frames_per_match"
        query = fields[0]
        matches = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 3
        frames_per_match = int(fields[2]) if len(fields) > 2 and fields[2].isdigit() else 4
        return format_bojack_frames_text(
            await run_bojack_frames(
                query,
                matches=matches,
                frames_per_match=frames_per_match,
            )
        )
    if subcommand in {"match", "script"}:
        if not payload:
            return "Usage: /bojack match <script block>"
        return format_bojack_match_text(await run_bojack_match(payload))
    if subcommand == "clip":
        fields = split_command_fields(payload)
        if len(fields) < 3:
            return "Usage: /bojack clip S04E06 | 5.1 | 8.8 | optional-name.mp4"
        episode_id = fields[0]
        start_sec = float(fields[1])
        end_sec = float(fields[2])
        output_path = None
        if len(fields) > 3:
            output_path = BOJACK_CLIP_OUTPUT_DIR / safe_slug(fields[3], default=f"{episode_id.lower()}.mp4")
        result = await run_bojack_clip(
            episode_id=episode_id,
            start_sec=start_sec,
            end_sec=end_sec,
            output_path=output_path,
        )
        return (
            "BoJack clip extracted.\n"
            f"Episode: {result['episodeId']}\n"
            f"Window: {result['startSec']:.3f}s-{result['endSec']:.3f}s\n"
            f"Clip: {result['clipPath']}"
        )

    if raw.lower().startswith("s") and "e" in raw.lower():
        return format_bojack_lookup_text(await run_bojack_lookup(raw))
    return "Unknown /bojack subcommand. Use /bojack help."


async def maybe_handle_bojack_text(text: str) -> str | None:
    stripped = (text or "").strip()
    lower = stripped.lower()
    if not lower.startswith("bojack "):
        return None
    return await command_bojack(stripped.split(maxsplit=1)[1] if " " in stripped else "")


def format_upload_target_message(target: dict) -> str:
    return (
        "Direct cloud upload ready.\n"
        f"PUT URL: {target['upload_url']}\n\n"
        f"Target: {target['gs_url']}\n"
        "Use this for files too large for normal Telegram bot download."
    )


async def set_telegram_commands() -> None:
    try:
        result = await tg_api("setMyCommands", {"commands": TELEGRAM_COMMANDS}, timeout=20)
        if not result.get("ok"):
            log.warning("setMyCommands failed: %s", result)
    except Exception as exc:
        log.warning("Could not register Telegram commands: %s", exc)


async def command_status(chat_id: int, context: dict) -> str:
    payload = await dashboard_request("GET", "/api/factory/state")
    cloud = payload.get("cloud", {})
    services = cloud.get("services", [])
    jobs = cloud.get("jobs", [])
    runs = payload.get("runs", [])[:3]
    lines = ["Cloud status"]
    if context:
        lines.extend(["", format_context(context)])
    if services:
        lines.append("")
        lines.append("Services:")
        for service in services[:4]:
            lines.append(f"- {service.get('name', 'service')}: {service.get('status', 'unknown')}")
    if jobs:
        lines.append("")
        lines.append("Jobs:")
        for job in jobs[:6]:
            lines.append(f"- {job.get('name', 'job')}: {job.get('status', 'unknown')}")
    render_job = cloud.get("render_job", {})
    if render_job:
        lines.append("")
        lines.append(f"Render job: {render_job.get('name', 'unknown')} ({render_job.get('status', 'unknown')})")
    if runs:
        lines.append("")
        lines.append("Latest runs:")
        for run in runs:
            lines.append(f"- {run.get('id', 'run')}: {run.get('status', 'unknown')} ({run.get('stage_count', 0)} stages)")
    return "\n".join(lines)


async def command_runs() -> str:
    payload = await dashboard_request("GET", "/api/factory/state")
    runs = payload.get("runs", [])[:8]
    if not runs:
        return "No cloud runs yet."
    lines = ["Recent runs:"]
    for run in runs:
        lines.append(
            f"- {run.get('id', 'run')}: {run.get('status', 'unknown')} | "
            f"{run.get('title') or run.get('topic') or 'Untitled'}"
        )
    return "\n".join(lines)


async def command_use(chat_id: int, context: dict, arg_text: str) -> str:
    parts = arg_text.strip().split(maxsplit=1)
    if len(parts) < 2:
        return "Usage: /use client <name> | /use project <name> | /use channel <name> | /use run <id>"
    key = parts[0].strip().lower()
    aliases = {"run": "run_id", "run_id": "run_id"}
    key = aliases.get(key, key)
    if key not in {"client", "project", "channel", "run_id"}:
        return "Use one of: client, project, channel, or run."
    context[key] = parts[1].strip()
    await save_chat_context(chat_id, context)
    label = "run" if key == "run_id" else key
    return f"Saved {label}: {context[key]}\n\n{format_context(context)}"


async def command_reset(chat_id: int, context: dict, arg_text: str) -> str:
    target = (arg_text or "").strip().lower()
    if not target or target == "all":
        await clear_chat_context(chat_id)
        return "Cleared all saved context."
    if target == "history":
        context.pop("chat_history", None)
        await save_chat_context(chat_id, context)
        return f"Cleared conversation memory.\n\n{format_context(context)}"
    aliases = {"run": "run_id", "run_id": "run_id"}
    target = aliases.get(target, target)
    if target not in {"client", "project", "channel", "run_id"}:
        return "Usage: /reset, /reset client, /reset project, /reset channel, /reset run, or /reset history"
    context.pop(target, None)
    await save_chat_context(chat_id, context)
    label = "run" if target == "run_id" else target
    return f"Cleared {label}.\n\n{format_context(context)}"


async def command_pipeline(chat_id: int, context: dict, arg_text: str) -> str:
    fields = split_command_fields(arg_text)
    title = fields[0] if fields else (context.get("project") or "Untitled Factory Run")
    angle = fields[1] if len(fields) > 1 else ""
    notes = apply_context_to_notes(fields[2] if len(fields) > 2 else "", context)
    payload = {
        "title": title,
        "angle": angle,
        "notes": notes,
        "channel_name": context.get("channel", "Main YouTube") or "Main YouTube",
    }
    response = await dashboard_request("POST", "/api/factory/pipeline", payload)
    run_id = response.get("run_id", "").strip()
    if title and not (context.get("project") or "").strip():
        context["project"] = title
    if run_id:
        context["run_id"] = run_id
    await save_chat_context(chat_id, context)
    return (
        f"Pipeline started.\n"
        f"Run ID: {run_id or 'unknown'}\n"
        f"Title: {title}\n"
        f"Channel: {payload['channel_name']}\n\n"
        f"{format_context(context)}"
    )


async def command_stage(chat_id: int, context: dict, arg_text: str) -> str:
    fields = split_command_fields(arg_text)
    if not fields:
        return "Usage: /stage community_scan or /stage run_id | community_scan"
    if is_known_stage(fields[0]):
        run_id = (context.get("run_id") or "").strip()
        stage = normalize_stage(fields[0])
        if not run_id:
            return "No run is pinned yet. Use /run <run_id> or /pipeline first."
    elif len(fields) >= 2:
        run_id = fields[0]
        stage = normalize_stage(fields[1])
    else:
        return "Usage: /stage community_scan or /stage run_id | community_scan"
    payload = {
        "run_id": run_id,
        "stage": stage,
        "topic": context.get("project", ""),
        "notes": apply_context_to_notes("", context),
        "channel_name": context.get("channel", "Main YouTube") or "Main YouTube",
    }
    response = await dashboard_request("POST", "/api/factory/stage", payload)
    if run_id and (context.get("run_id") or "").strip() != run_id:
        context["run_id"] = run_id
        await save_chat_context(chat_id, context)
    return (
        f"Stage launched.\n"
        f"Run ID: {run_id}\n"
        f"Stage: {stage}\n"
        f"Job: {response.get('job', 'cloud job')}"
    )


async def command_render(context: dict, arg_text: str) -> str:
    fields = split_command_fields(arg_text)
    title = fields[0] if fields else (context.get("project") or "ClawBot Render")
    duration = 60
    if len(fields) > 1:
        try:
            duration = max(5, min(int(fields[1]), 3600))
        except ValueError:
            duration = 60
    channel = fields[2] if len(fields) > 2 else (context.get("channel") or "internal")
    payload = {
        "title": title,
        "duration": duration,
        "channel": channel,
        "mode": "cloud",
    }
    response = await dashboard_request("POST", "/api/video/render", payload)
    render = response.get("render", {})
    return (
        f"Cloud render queued.\n"
        f"Title: {render.get('title', title)}\n"
        f"Duration: {render.get('duration', duration)}s\n"
        f"Output: {render.get('output_file', 'pending')}\n"
        f"Operation: {response.get('operation', 'pending')}"
    )


async def execute_slash_command(chat_id: int, line: str, context: dict) -> str:
    stripped = line.strip()
    if not stripped.startswith("/"):
        return ""
    body = stripped[1:]
    command, _, arg_text = body.partition(" ")
    command = command.lower().strip()
    arg_text = arg_text.strip()

    if command in {"help", "commands", "menu", "start"}:
        return command_help_text()
    if command == "status":
        return await command_status(chat_id, context)
    if command == "runs":
        return await command_runs()
    if command == "use":
        return await command_use(chat_id, context, arg_text)
    if command == "run":
        return await command_use(chat_id, context, f"run {arg_text}")
    if command == "context":
        return format_context(context)
    if command == "reset":
        return await command_reset(chat_id, context, arg_text)
    if command == "pipeline":
        return await command_pipeline(chat_id, context, arg_text)
    if command == "community":
        return await command_stage(chat_id, context, "community_scan")
    if command == "creator":
        return await command_stage(chat_id, context, "creator_intel")
    if command == "writer":
        return await command_stage(chat_id, context, "writer_room")
    if command == "edit":
        return await command_stage(chat_id, context, "edit_plan")
    if command == "renderjob":
        return await command_stage(chat_id, context, "render_job")
    if command == "stage":
        return await command_stage(chat_id, context, arg_text)
    if command == "render":
        return await command_render(context, arg_text)
    if command == "uploadlink":
        return "__UPLOADLINK__ " + arg_text
    if command == "bojack":
        return await command_bojack(arg_text)
    if command == "lexicon":
        return await command_lexicon(chat_id, arg_text)
    return f"Unknown command: /{command}\n\nUse /help to see the available commands."


async def command_lexicon(chat_id: int, arg_text: str) -> str:
    """Handle /lexicon status | crawl <industry> | read <target>"""
    parts = arg_text.strip().split(maxsplit=1)
    subcommand = parts[0].lower() if parts else "status"
    payload = parts[1] if len(parts) > 1 else ""

    try:
        from factory.gcp_runtime import GCPFactoryRuntime
        runtime = GCPFactoryRuntime()
    except Exception as e:
        return f"Lexicon Runtime Error: Could not load GCP factory tools. ({e})"

    if subcommand == "status":
        jobs = ["lexicon-crawler", "lexicon-culture", "lexicon-deep-reader"]
        statuses = []
        for jname in jobs:
            try:
                j = runtime.get_job(jname)
                execs = runtime.list_job_executions(jname, limit=1)
                last_status = execs[0]["status"] if execs else "never run"
                statuses.append(f"● {jname}: {j['status']} | Last: {last_status}")
            except:
                statuses.append(f"○ {jname}: Not found or error")
        return "Living Lexicon Cloud Jobs:\n" + "\n".join(statuses)

    if subcommand == "crawl":
        industry = payload or "modern aesthetics"
        try:
            runtime.execute_job("lexicon-crawler", args=["scripts/crawler.js", industry])
            return f"🚀 Targeted crawl launched for industry: {industry}\nCheckpointing neural pathways in cloud..."
        except Exception as e:
            return f"Failed to launch crawler: {e}"

    if subcommand == "read":
        target = payload or "https://www.gutenberg.org/cache/epub/132/pg132.txt"
        try:
            runtime.execute_job("lexicon-culture", args=["scripts/culture_ingester.js", target])
            return f"📚 Cultural ingestion job triggered for: {target}\nSynthesizing abstract logic..."
        except Exception as e:
            return f"Failed to launch reader: {e}"

    return "Lexicon Usage:\n/lexicon status\n/lexicon crawl <industry>\n/lexicon read <url_or_topic>"


def infer_media_spec(message: dict) -> dict | None:
    caption = (message.get("caption") or "").strip()
    if message.get("photo"):
        photo = sorted(
            message["photo"],
            key=lambda item: (item.get("file_size", 0), item.get("width", 0) * item.get("height", 0)),
        )[-1]
        return {
            "kind": "photo",
            "file_id": photo.get("file_id", ""),
            "file_size": photo.get("file_size", 0),
            "file_name": f"photo_{photo.get('file_unique_id', 'image')}.jpg",
            "mime_type": "image/jpeg",
            "caption": caption,
        }

    if message.get("document"):
        document = message["document"]
        return {
            "kind": "document",
            "file_id": document.get("file_id", ""),
            "file_size": document.get("file_size", 0),
            "file_name": document.get("file_name") or f"document_{document.get('file_unique_id', 'file')}",
            "mime_type": document.get("mime_type", "application/octet-stream"),
            "caption": caption,
        }

    if message.get("video"):
        video = message["video"]
        return {
            "kind": "video",
            "file_id": video.get("file_id", ""),
            "file_size": video.get("file_size", 0),
            "file_name": video.get("file_name") or f"video_{video.get('file_unique_id', 'clip')}.mp4",
            "mime_type": video.get("mime_type", "video/mp4"),
            "caption": caption,
        }

    if message.get("audio"):
        audio = message["audio"]
        return {
            "kind": "audio",
            "file_id": audio.get("file_id", ""),
            "file_size": audio.get("file_size", 0),
            "file_name": audio.get("file_name") or f"audio_{audio.get('file_unique_id', 'track')}.mp3",
            "mime_type": audio.get("mime_type", "audio/mpeg"),
            "caption": caption,
        }

    if message.get("voice"):
        voice = message["voice"]
        return {
            "kind": "voice",
            "file_id": voice.get("file_id", ""),
            "file_size": voice.get("file_size", 0),
            "file_name": f"voice_{voice.get('file_unique_id', 'note')}.ogg",
            "mime_type": voice.get("mime_type", "audio/ogg"),
            "caption": caption,
        }

    return None


async def tg_send(chat_id: int, text: str) -> None:
    """Send a message back to Telegram."""
    if not TG_BOT_TOKEN:
        log.warning("TG_BOT_TOKEN not set — cannot send message")
        return
    # Telegram limit is 4096 chars per message
    chunks = [text[i : i + 4000] for i in range(0, len(text), 4000)]
    async with httpx.AsyncClient(timeout=30) as client:
        for chunk in chunks:
            await client.post(
                f"{TG_API}/sendMessage",
                json={"chat_id": chat_id, "text": chunk},
            )


async def tg_api(method: str, payload: dict | None = None, *, timeout: float = 30) -> dict:
    if not TG_BOT_TOKEN:
        return {"ok": False, "description": "TELEGRAM_BOT_TOKEN not configured"}
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(f"{TG_API}/{method}", json=payload or {})
        response.raise_for_status()
        return response.json()


async def tg_get_file(file_id: str) -> dict:
    result = await tg_api("getFile", {"file_id": file_id}, timeout=30)
    if not result.get("ok"):
        raise RuntimeError(result.get("description", "Telegram getFile failed"))
    return result.get("result", {})


async def tg_download_file(file_path: str) -> bytes:
    if not file_path:
        raise RuntimeError("Missing Telegram file path")
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.get(f"{TG_FILE_API}/{file_path}")
        response.raise_for_status()
        return response.content


def build_signed_upload_target(filename_hint: str = "upload.bin") -> dict:
    client = get_storage_client()
    if client is None:
        raise RuntimeError("google-cloud-storage is not installed in the brain runtime")

    safe_name = safe_slug(filename_hint, default="upload.bin")
    stamp = datetime.now(timezone.utc)
    blob_path = (
        f"{TELEGRAM_MEDIA_PREFIX}/manual_uploads/"
        f"{stamp:%Y/%m/%d/%H%M%S}_{safe_name}"
    )
    blob = client.bucket(TELEGRAM_MEDIA_BUCKET).blob(blob_path)
    upload_url = blob.generate_signed_url(
        version="v4",
        expiration=timedelta(minutes=max(15, TELEGRAM_SIGNED_URL_TTL_MIN)),
        method="PUT",
        content_type="application/octet-stream",
        **get_signing_kwargs(),
    )
    return {
        "bucket": TELEGRAM_MEDIA_BUCKET,
        "blob_path": blob_path,
        "gs_url": f"gs://{TELEGRAM_MEDIA_BUCKET}/{blob_path}",
        "upload_url": upload_url,
    }


async def upload_media_to_gcs(media: dict, content: bytes, *, chat_id: int, from_user: str) -> dict:
    client = get_storage_client()
    if client is None:
        raise RuntimeError("google-cloud-storage is not installed in the brain runtime")

    stamp = datetime.now(timezone.utc)
    original_name = media.get("file_name") or f"{media.get('kind', 'asset')}.bin"
    safe_name = safe_slug(original_name, default=f"{media.get('kind', 'asset')}.bin")
    digest = hashlib.sha256(content).hexdigest()
    blob_path = (
        f"{TELEGRAM_MEDIA_PREFIX}/{stamp:%Y/%m/%d}/"
        f"chat_{chat_id}/{stamp:%H%M%S}_{safe_name}"
    )
    bucket = client.bucket(TELEGRAM_MEDIA_BUCKET)
    blob = bucket.blob(blob_path)
    blob.metadata = {
        "telegram_kind": media.get("kind", "asset"),
        "telegram_file_id": media.get("file_id", ""),
        "telegram_chat_id": str(chat_id),
        "from_user": from_user,
    }
    blob.upload_from_string(content, content_type=media.get("mime_type", "application/octet-stream"))

    signed_url = ""
    try:
        signed_url = blob.generate_signed_url(
            version="v4",
            expiration=timedelta(minutes=max(15, TELEGRAM_SIGNED_URL_TTL_MIN)),
            method="GET",
            **get_signing_kwargs(),
        )
    except Exception as exc:
        log.warning("Could not generate signed URL for %s: %s", blob_path, exc)

    sidecar = {
        "uploaded_at": stamp.isoformat(),
        "bucket": TELEGRAM_MEDIA_BUCKET,
        "blob_path": blob_path,
        "gs_url": f"gs://{TELEGRAM_MEDIA_BUCKET}/{blob_path}",
        "kind": media.get("kind", "asset"),
        "file_name": original_name,
        "mime_type": media.get("mime_type", "application/octet-stream"),
        "file_size": len(content),
        "sha256": digest,
        "caption": media.get("caption", ""),
        "from_user": from_user,
        "chat_id": chat_id,
        "signed_url": signed_url,
    }
    bucket.blob(f"{blob_path}.json").upload_from_string(
        json.dumps(sidecar, indent=2) + "\n",
        content_type="application/json",
    )
    return sidecar


async def vision_analyze_image(content: bytes, mime_type: str, prompt: str) -> str:
    if not OPENAI_AVAILABLE or not NVIDIA_API_KEY:
        return ""

    media_type = mime_type or "image/jpeg"
    encoded = base64.b64encode(content).decode("ascii")
    data_url = f"data:{media_type};base64,{encoded}"
    client = OpenAI(base_url=NVIDIA_NIM_BASE_URL, api_key=NVIDIA_API_KEY)
    messages = [
        {
            "role": "system",
            "content": (
                "You are ClawBot's visual intake agent. "
                "Summarize what is in the image, why it may matter editorially, "
                "and answer the user's caption/question if they provided one. "
                "Keep the response concise and useful."
            ),
        },
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        },
    ]
    try:
        response = await asyncio.to_thread(
            lambda: client.chat.completions.create(
                model=NIM_VISION_MODEL,
                messages=messages,
                temperature=0.2,
                max_tokens=500,
            )
        )
        return (response.choices[0].message.content or "").strip()
    except Exception as exc:
        log.warning("Vision analysis failed: %s", exc)
        return ""


async def tg_send_typing(chat_id: int) -> None:
    """Show typing indicator."""
    if not TG_BOT_TOKEN:
        return
    async with httpx.AsyncClient(timeout=10) as client:
        await client.post(
            f"{TG_API}/sendChatAction",
            json={"chat_id": chat_id, "action": "typing"},
        )


async def poll_telegram_forever() -> None:
    if not TG_BOT_TOKEN:
        log.warning("Telegram polling skipped: TELEGRAM_BOT_TOKEN not configured")
        return

    backoff = 1.0
    offset: int | None = None
    try:
        delete_result = await tg_api(
            "deleteWebhook",
            {"drop_pending_updates": False},
            timeout=20,
        )
        log.info("Telegram polling mode enabled; deleteWebhook ok=%s", delete_result.get("ok"))
    except Exception as exc:
        log.warning("Failed to delete webhook before polling: %s", exc)

    while True:
        try:
            payload: dict[str, int] = {"timeout": 50, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            result = await tg_api("getUpdates", payload, timeout=65)
            if not result.get("ok"):
                raise RuntimeError(result.get("description", "Telegram getUpdates failed"))

            for update in result.get("result", []):
                update_id = int(update.get("update_id", 0))
                offset = update_id + 1
                message = update.get("message") or {}
                chat_id = message.get("chat", {}).get("id")
                if not chat_id:
                    continue
                asyncio.create_task(handle_message(int(chat_id), message))

            backoff = 1.0
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Telegram polling error: %s", exc)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 1.8, 30.0)


# ---------------------------------------------------------------------------
# NIM LLM call with automatic fallback
# ---------------------------------------------------------------------------
async def call_nim(
    prompt: str,
    model: str | None = None,
    system: str | None = None,
    history: list[dict] | None = None,
) -> str:
    """Call NVIDIA NIM with automatic fallback to NIM_FALLBACK_MODEL."""
    if not OPENAI_AVAILABLE:
        return "[Error: openai package not installed in container]"
    if not NVIDIA_API_KEY:
        return "[Error: NVIDIA_API_KEY not set]"

    chosen_model = model or NIM_CHAT_MODEL
    client = OpenAI(base_url=NVIDIA_NIM_BASE_URL, api_key=NVIDIA_API_KEY)
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    for item in history or []:
        role = (item.get("role") or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue
        content = clamp_text(item.get("content") or "", limit=TELEGRAM_HISTORY_CHARS)
        if not content:
            continue
        messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": prompt})

    for attempt_model in [chosen_model, NIM_FALLBACK_MODEL]:
        try:
            resp = await asyncio.to_thread(
                lambda m=attempt_model: client.chat.completions.create(
                    model=m,
                    messages=messages,
                    temperature=0.5,
                    max_tokens=2048,
                )
            )
            return resp.choices[0].message.content
        except Exception as e:
            log.warning("NIM model %s failed: %s", attempt_model, e)
            if attempt_model == NIM_FALLBACK_MODEL:
                return f"[All NIM models failed. Last error: {e}]"
    return "[Unexpected NIM error]"


# ---------------------------------------------------------------------------
# Message handler
# ---------------------------------------------------------------------------
async def handle_media_message(chat_id: int, media: dict, from_user: str) -> None:
    file_size = int(media.get("file_size") or 0)
    if file_size and file_size > TELEGRAM_DOWNLOAD_LIMIT_BYTES:
        upload_target = None
        try:
            upload_target = build_signed_upload_target(media.get("file_name") or "upload.bin")
        except Exception as exc:
            log.warning("Could not create upload target: %s", exc)
        message = (
            f"I can see the {media.get('kind', 'file')}, but it is {sizeof_fmt(file_size)} and the "
            f"current Telegram Bot API download lane tops out around {TELEGRAM_DOWNLOAD_LIMIT_MB} MB.\n\n"
        )
        if upload_target:
            message += (
                "Use this direct cloud upload URL for the big file and I will ingest it from GCS:\n"
                f"{upload_target['upload_url']}\n\n"
                f"Target: {upload_target['gs_url']}"
            )
        else:
            message += "Use the dashboard or a direct GCS upload for larger files."
        await tg_send(chat_id, message)
        return

    file_meta = await tg_get_file(media["file_id"])
    file_path = file_meta.get("file_path", "")
    if not file_path:
        await tg_send(chat_id, "I could not resolve that Telegram file into a downloadable asset.")
        return

    content = await tg_download_file(file_path)
    sidecar = await upload_media_to_gcs(media, content, chat_id=chat_id, from_user=from_user)

    note_lines = [
        f"Stored {media.get('kind', 'asset')} in cloud.",
        f"Size: {sizeof_fmt(len(content))}",
        f"GCS: {sidecar['gs_url']}",
    ]
    if sidecar.get("signed_url"):
        note_lines.append(f"Open: {sidecar['signed_url']}")

    mime_type = media.get("mime_type", "")
    is_image = media.get("kind") == "photo" or mime_type.startswith("image/")
    prompt = media.get("caption") or "Describe this image briefly for editorial and research use."
    if is_image:
        analysis = await vision_analyze_image(content, mime_type, prompt)
        if analysis:
            note_lines.extend(["", "Vision:", clamp_text(analysis, limit=1500)])

    await tg_send(chat_id, "\n".join(note_lines))


async def handle_text_message(chat_id: int, text: str) -> None:
    stripped = (text or "").strip()
    if not stripped:
        return

    context = await load_chat_context(chat_id)
    lines = [line.strip() for line in stripped.splitlines() if line.strip()]
    if lines and all(line.startswith("/") for line in lines):
        outputs: list[str] = []
        for line in lines:
            try:
                result = await execute_slash_command(chat_id, line, context)
                if result.startswith("__UPLOADLINK__"):
                    filename_hint = result.replace("__UPLOADLINK__", "", 1).strip() or "upload.bin"
                    target = build_signed_upload_target(filename_hint)
                    outputs.append(format_upload_target_message(target))
                elif result:
                    outputs.append(result)
            except Exception as exc:
                log.warning("Slash command failed for %s: %s", line, exc)
                outputs.append(f"{line}\nFailed: {exc}")
        if outputs:
            await tg_send(chat_id, "\n\n---\n\n".join(outputs))
        return

    lower = stripped.lower()
    if lower.startswith("upload link"):
        filename_hint = stripped.split(maxsplit=2)[2] if len(stripped.split(maxsplit=2)) > 2 else "upload.bin"
        try:
            target = build_signed_upload_target(filename_hint)
            await tg_send(chat_id, format_upload_target_message(target))
        except Exception as exc:
            log.warning("Could not generate upload link: %s", exc)
            await tg_send(
                chat_id,
                (
                    "I could not mint a signed upload URL from this runtime yet. "
                    "The media bridge is still active for normal Telegram images/files, "
                    "but the oversized direct-upload lane still needs signing access."
                ),
            )
        return

    bojack_direct = await maybe_handle_bojack_text(stripped)
    if bojack_direct is not None:
        await tg_send(chat_id, bojack_direct)
        return

    model = NIM_CHAT_MODEL
    if any(kw in lower for kw in ["plan", "structure", "think through", "analyze", "why"]):
        model = NIM_REASONING_MODEL
    elif any(kw in lower for kw in ["write", "script", "creative", "draft", "hook"]):
        model = NIM_CREATIVE_MODEL

    prompt = stripped
    if context:
        prompt = (
            f"Current operator context:\n{format_context(context)}\n\n"
            f"Operator message:\n{stripped}"
        )
    history = normalize_chat_history(context)
    reply = await call_nim(prompt, model=model, system=SYSTEM_PROMPT, history=history)
    append_chat_history(context, "user", stripped)
    append_chat_history(context, "assistant", reply)
    await save_chat_context(chat_id, context)
    await tg_send(chat_id, reply)


async def handle_message(chat_id: int, message: dict) -> None:
    """Process an incoming Telegram message payload."""
    from_user = message.get("from", {}).get("first_name", "Unknown")
    text = (message.get("text") or "").strip()
    caption = (message.get("caption") or "").strip()
    preview = text or caption or "[media]"
    log.info("Message from %s (chat %d): %s", from_user, chat_id, preview[:120])

    if ALLOWED_CHAT_IDS and chat_id not in ALLOWED_CHAT_IDS:
        await tg_send(chat_id, "🔒 Unauthorized. This bot is private.")
        return

    await tg_send_typing(chat_id)

    media = infer_media_spec(message)
    if media:
        await handle_media_message(chat_id, media, from_user)
        return

    await handle_text_message(chat_id, text or caption)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    bojack_status = bojack_status_snapshot()
    return {
        "status": "ok",
        "bot_token_set": bool(TG_BOT_TOKEN),
        "nvidia_key_set": bool(NVIDIA_API_KEY),
        "chat_model": NIM_CHAT_MODEL,
        "telegram_mode": TELEGRAM_MODE,
        "media_bucket": TELEGRAM_MEDIA_BUCKET,
        "storage_ready": STORAGE_AVAILABLE,
        "bojack_ready": bojack_status.get("ready", False),
        "bojack_index_path": bojack_status.get("indexPath"),
    }


@app.get("/")
async def root():
    return {"service": "clawbot-brain", "status": "running"}


@app.get("/api/bojack/health")
async def bojack_health():
    return bojack_status_snapshot()


@app.post("/api/bojack/lookup")
async def bojack_lookup_api(request: Request):
    body = await request.json()
    query = str(body.get("query", "")).strip()
    return await run_bojack_lookup(
        query,
        top_k=int(body.get("top_k", 6)),
        episode_limit=int(body.get("episode_limit", 5)),
    )


@app.post("/api/bojack/match-script")
async def bojack_match_api(request: Request):
    body = await request.json()
    script_text = str(body.get("script_text", "")).strip()
    if not script_text and body.get("script_path"):
        script_text = Path(str(body["script_path"])).expanduser().read_text(encoding="utf-8")
    return await run_bojack_match(
        script_text,
        top_k_per_block=int(body.get("top_k_per_block", 4)),
        episode_limit=int(body.get("episode_limit", 5)),
        max_blocks=int(body.get("max_blocks", 10)),
    )


@app.post("/api/bojack/retrieve-frames")
async def bojack_frames_api(request: Request):
    body = await request.json()
    query = str(body.get("query", "")).strip()
    output_dir = None
    if body.get("output_dir"):
        output_dir = Path(str(body["output_dir"])).expanduser()
    return await run_bojack_frames(
        query,
        matches=int(body.get("matches", 3)),
        frames_per_match=int(body.get("frames_per_match", 4)),
        output_dir=output_dir,
    )


@app.post("/api/bojack/extract-clip")
async def bojack_clip_api(request: Request):
    body = await request.json()
    output_path = None
    if body.get("output_path"):
        output_path = Path(str(body["output_path"])).expanduser()
    return await run_bojack_clip(
        episode_id=str(body.get("episode_id", "")).strip(),
        start_sec=float(body.get("start_sec", 0)),
        end_sec=float(body.get("end_sec", 0)),
        output_path=output_path,
    )


@app.post("/api/lexicon/notify")
async def lexicon_notify_api(request: Request):
    """Internal API for lexicon ingesters to notify the operator."""
    body = await request.json()
    message = str(body.get("message", "No message content")).strip()
    sender = str(body.get("sender", "Lexicon Ingester")).strip()
    
    formatted_msg = f"🏛️ [{sender}]\n{message}"
    
    # Broadcast to all allowed chat IDs
    if not ALLOWED_CHAT_IDS:
        log.warning("No ALLOWED_CHAT_IDS configured. Status message dropped: %s", formatted_msg)
        return {"ok": False, "error": "no allowed chat ids"}

    async with httpx.AsyncClient(timeout=10) as client:
        for chat_id in ALLOWED_CHAT_IDS:
            await client.post(
                f"{TG_API}/sendMessage",
                json={"chat_id": chat_id, "text": formatted_msg}
            )
    
    return {"ok": True}


@app.post("/webhook")
async def telegram_webhook(request: Request):
    """Receive Telegram webhook updates."""
    try:
        body = await request.json()
    except Exception:
        return {"ok": False, "error": "invalid json"}

    message = body.get("message")
    if not message:
        # Could be an edited_message, callback_query, etc. — ignore for now.
        return {"ok": True}

    chat_id = message.get("chat", {}).get("id")
    if not chat_id:
        return {"ok": True}

    # Handle asynchronously so we return 200 quickly to Telegram
    asyncio.create_task(handle_message(int(chat_id), message))
    return {"ok": True}


@app.post("/set-webhook")
async def set_webhook(request: Request):
    """Helper endpoint to register the Telegram webhook with this service's URL."""
    body = await request.json()
    url = body.get("url", "")
    if not url:
        return {"error": "Provide 'url' in request body"}
    if not TG_BOT_TOKEN:
        return {"error": "TELEGRAM_BOT_TOKEN not configured"}

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{TG_API}/setWebhook",
            json={"url": f"{url}/webhook", "allowed_updates": ["message"]},
        )
        return resp.json()


# ---------------------------------------------------------------------------
# Startup — log config (never log secrets)
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def startup():
    log.info("ClawBot Brain starting on port %d", PORT)
    log.info("  TG token set: %s", bool(TG_BOT_TOKEN))
    log.info("  NVIDIA key set: %s", bool(NVIDIA_API_KEY))
    log.info("  Chat model: %s", NIM_CHAT_MODEL)
    log.info("  Reasoning model: %s", NIM_REASONING_MODEL)
    log.info("  Creative model: %s", NIM_CREATIVE_MODEL)
    log.info("  Vision model: %s", NIM_VISION_MODEL)
    log.info("  Fallback model: %s", NIM_FALLBACK_MODEL)
    log.info("  Telegram mode: %s", TELEGRAM_MODE)
    log.info("  Media bucket: %s", TELEGRAM_MEDIA_BUCKET)
    log.info("  Telegram bot download limit: %s MB", TELEGRAM_DOWNLOAD_LIMIT_MB)
    log.info("  BoJack tool import: %s", BOJACK_AVAILABLE)
    log.info("  BoJack index path: %s", BOJACK_INDEX_PATH)
    if ALLOWED_CHAT_IDS:
        log.info("  Allowed chat IDs: %s", ALLOWED_CHAT_IDS)
    else:
        log.info("  Allowed chat IDs: ALL (no restriction)")
    await set_telegram_commands()
    global telegram_poller_task
    if TELEGRAM_MODE == "polling":
        telegram_poller_task = asyncio.create_task(poll_telegram_forever())


@app.on_event("shutdown")
async def shutdown() -> None:
    global telegram_poller_task
    if telegram_poller_task:
        telegram_poller_task.cancel()
        try:
            await telegram_poller_task
        except asyncio.CancelledError:
            pass
        telegram_poller_task = None


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
