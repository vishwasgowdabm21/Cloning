import os
import subprocess
import sys
import time
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
STATIC_DIR = os.path.join(BASE_DIR, "static")
RESEARCH_DIR = os.path.join(ROOT_DIR, "research-agents")

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from claw_memory import MemoryStore
from factory import FactoryArtifactStore, GCPFactoryRuntime, scan_community_signal


app = FastAPI(title="Claw Bot Second Brain API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

memory = MemoryStore()
runtime = GCPFactoryRuntime()
artifacts = FactoryArtifactStore(project_id=runtime.project_id, bucket_name=runtime.render_bucket)

FACTORY_STAGE_JOB_MAP = {
    "community_scan": "factory-community-job",
    "creator_intel": "factory-creator-intel-job",
    "writer_room": "factory-writer-job",
    "edit_plan": "factory-edit-job",
    "render_job": runtime.render_job,
}


class LogEntry(BaseModel):
    timestamp: str
    agent: str
    message: str


class TaskUpdate(BaseModel):
    id: str
    title: str
    progress: int
    status: str


class SceneUpdate(BaseModel):
    title: str
    timestamp: str
    preview_url: Optional[str] = None


class BriefSubmission(BaseModel):
    title: str
    angle: str
    audience: str = "YouTube"
    goal: str = "Develop a publishable idea into a multi-agent production run."
    notes: str = ""
    priority: str = "high"
    target_creators: list[str] = Field(default_factory=list)
    trend_window: str = "7d"
    constraints: list[str] = Field(default_factory=list)


class BoardCard(BaseModel):
    id: str
    title: str
    stage: str
    priority: str = "medium"
    owner: str = "Lead Orchestrator"
    status: str = "Queued"
    progress: int = 0
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    checklist: list[dict[str, Any]] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)


class CardMove(BaseModel):
    card_id: str
    to_lane_id: str


class FeedbackEvent(BaseModel):
    change: str
    lesson: str = ""
    channels: list[str] = Field(default_factory=list)
    systems: list[str] = Field(default_factory=list)


class ChannelBibleSubmission(BaseModel):
    id: Optional[str] = None
    name: str
    thesis: str = ""
    voice: str = ""
    status: str = "active"
    current_experiment: str = ""
    guardrails: list[str] = Field(default_factory=list)


class CreatorProfileSubmission(BaseModel):
    id: Optional[str] = None
    creator: str
    videos_analyzed: int = 0
    transcript_count: int = 0
    avg_title_length: float = 0
    question_title_ratio: float = 0
    top_title_phrases: list[Any] = Field(default_factory=list)
    top_title_words: list[Any] = Field(default_factory=list)
    top_description_tokens: list[Any] = Field(default_factory=list)
    sample_hooks: list[str] = Field(default_factory=list)


class ChannelBibleGenerateRequest(BaseModel):
    creator: str = ""
    channel_name: str = ""


class CreatorIntelIngestRequest(BaseModel):
    creator_url: str = ""
    video_url: str = ""
    max_videos: int = 12
    keywords: list[str] = Field(default_factory=list)
    label: str = "Creator Intel Intake"


class FactoryScanRequest(BaseModel):
    subreddits: list[str] = Field(default_factory=list)
    repos: list[str] = Field(default_factory=list)
    per_subreddit: int = 4


class FactoryPipelineRequest(BaseModel):
    run_id: str = ""
    title: str
    angle: str = ""
    goal: str = ""
    notes: str = ""
    creator_url: str = ""
    video_url: str = ""
    channel_name: str = "Main YouTube"
    target_creators: list[str] = Field(default_factory=list)
    max_videos: int = 10


class FactoryStageLaunchRequest(BaseModel):
    run_id: str
    topic: str = ""
    angle: str = ""
    goal: str = ""
    notes: str = ""
    stage: str
    creator_url: str = ""
    video_url: str = ""
    channel_name: str = "Main YouTube"
    target_creators: list[str] = Field(default_factory=list)
    max_videos: int = 10
    keyword: list[str] = Field(default_factory=list)
    word_count: int = 2200
    style: str = "video_essay"
    tone: str = "investigative, cinematic, sharp"
    research_note: str = ""
    script_gs_path: str = ""
    assets_gs_prefix: str = ""
    audio_gs_path: str = ""
    target_seconds: int = 0
    max_scenes: int = 14
    no_vision_asset_annotate: bool = False
    vision_annotate_limit: int = 12


def build_factory_graph(base_state: dict[str, Any], cloud_state: dict[str, Any]) -> dict[str, Any]:
    jobs = {job.get("name"): job for job in cloud_state.get("jobs", [])}
    runs = cloud_state.get("factory_runs", [])
    outputs = cloud_state.get("outputs", [])
    recent_executions = cloud_state.get("recent_executions", [])
    latest_render = next((item for item in recent_executions if item.get("job_name") == runtime.render_job), {})

    def stage_count(stage_name: str) -> int:
        return sum(1 for run in runs for stage in run.get("stages", []) if stage.get("stage") == stage_name)

    nodes = [
        {
            "id": "community_scan",
            "title": "Community Scout",
            "column": 0,
            "status": jobs.get("factory-community-job", {}).get("status", "idle"),
            "meta": f"{stage_count('community_scan')} cloud runs",
        },
        {
            "id": "creator_intel",
            "title": "Creator Intel",
            "column": 1,
            "status": jobs.get("factory-creator-intel-job", {}).get("status", "idle"),
            "meta": f"{stage_count('creator_intel')} creator pulls",
        },
        {
            "id": "writer_room",
            "title": "Writer Room",
            "column": 2,
            "status": jobs.get("factory-writer-job", {}).get("status", "idle"),
            "meta": f"{stage_count('writer_room')} script passes",
        },
        {
            "id": "edit_plan",
            "title": "Edit Plan",
            "column": 3,
            "status": jobs.get("factory-edit-job", {}).get("status", "idle"),
            "meta": f"{stage_count('edit_plan')} manifests",
        },
        {
            "id": "cloud_render",
            "title": "Cloud Render Job",
            "column": 4,
            "status": latest_render.get("status", cloud_state.get("render_job", {}).get("status", "idle")),
            "meta": latest_render.get("title") or cloud_state.get("render_job", {}).get("name", "No execution yet"),
        },
        {
            "id": "artifact_vault",
            "title": "Artifact Vault",
            "column": 5,
            "status": "active" if outputs else "idle",
            "meta": f"{len(outputs)} render outputs",
        },
    ]
    return {
        "nodes": nodes,
        "edges": [
            {"from": "community_scan", "to": "creator_intel"},
            {"from": "creator_intel", "to": "writer_room"},
            {"from": "writer_room", "to": "edit_plan"},
            {"from": "edit_plan", "to": "cloud_render"},
            {"from": "cloud_render", "to": "artifact_vault"},
        ],
    }


def ensure_community_cache() -> dict[str, Any]:
    signals = memory.list_collection("community_signals", limit=18)
    repos = memory.list_collection("community_repos", limit=12)
    recommendations = memory.list_collection("community_recommendations", limit=8)
    summary = memory.get_singleton("community_summary")
    if signals and repos and recommendations and summary:
        return {
            "signals": signals,
            "repos": repos,
            "recommendations": recommendations,
            "summary": summary,
        }

    payload = scan_community_signal()
    for index, signal in enumerate(payload["signals"]):
        memory.upsert_item("community_signals", signal["id"], signal, sort_order=time.time() - index)
    for index, repo in enumerate(payload["repos"]):
        memory.upsert_item("community_repos", repo["id"], repo, sort_order=time.time() - index)
    for index, rec in enumerate(payload["recommendations"]):
        memory.upsert_item("community_recommendations", rec["id"], rec, sort_order=time.time() - index)
    memory.set_singleton("community_summary", payload["summary"])
    return payload


def build_factory_state() -> dict[str, Any]:
    base_state = memory.snapshot()
    cloud_state = runtime.snapshot()
    community = ensure_community_cache()
    graph = build_factory_graph(base_state, cloud_state)
    return {
        "graph": graph,
        "cloud": cloud_state,
        "signals": community["signals"][:18],
        "repos": community["repos"][:12],
        "recommendations": community["recommendations"][:8],
        "summary": community["summary"],
        "runs": cloud_state.get("factory_runs", []),
    }


def factory_run_manifest_path(run_id: str) -> str:
    return f"factory_runs/{run_id}/run.json"


def upsert_factory_run_manifest(run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    path = factory_run_manifest_path(run_id)
    current = artifacts.read_json(path) if artifacts.exists(path) else {}
    merged = {**current, **{k: v for k, v in payload.items() if v not in (None, "", [], {})}}
    merged["run_id"] = run_id
    merged["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    if "created_at" not in merged:
        merged["created_at"] = merged["updated_at"]
    artifacts.write_json(path, merged)
    return merged


def build_factory_base_args(
    *,
    run_id: str,
    topic: str,
    angle: str = "",
    goal: str = "",
    notes: str = "",
    channel_name: str = "",
    target_creators: Optional[list[str]] = None,
) -> list[str]:
    args = [f"--run-id={run_id}"]
    if topic:
        args.append(f"--topic={topic}")
    if angle:
        args.append(f"--angle={angle}")
    if goal:
        args.append(f"--goal={goal}")
    if notes:
        args.append(f"--notes={notes}")
    if channel_name:
        args.append(f"--channel-name={channel_name}")
    for creator in target_creators or []:
        if creator:
            args.append(f"--target-creator={creator}")
    return args


def launch_factory_stage(request: FactoryStageLaunchRequest) -> dict[str, Any]:
    stage_key = request.stage.strip().lower()
    if stage_key not in FACTORY_STAGE_JOB_MAP:
        raise HTTPException(status_code=400, detail=f"Unsupported stage: {request.stage}")

    active_brief = memory.get_singleton("active_brief") or {}
    topic = request.topic.strip() or active_brief.get("title", "Factory Run")
    manifest = upsert_factory_run_manifest(
        request.run_id,
        {
            "topic": topic,
            "angle": request.angle,
            "goal": request.goal,
            "notes": request.notes,
            "creator_url": request.creator_url,
            "video_url": request.video_url,
            "channel_name": request.channel_name,
            "target_creators": request.target_creators,
            "max_videos": request.max_videos,
        },
    )

    args = build_factory_base_args(
        run_id=request.run_id,
        topic=manifest.get("topic", topic),
        angle=manifest.get("angle", request.angle),
        goal=manifest.get("goal", request.goal),
        notes=manifest.get("notes", request.notes),
        channel_name=manifest.get("channel_name", request.channel_name),
        target_creators=manifest.get("target_creators", request.target_creators),
    )

    if stage_key == "community_scan":
        args.extend(["community-scan"])
    elif stage_key == "creator_intel":
        args.extend(["creator-intel"])
        if request.creator_url or manifest.get("creator_url"):
            args.append(f"--creator-url={request.creator_url or manifest.get('creator_url')}")
        if request.video_url or manifest.get("video_url"):
            args.append(f"--video-url={request.video_url or manifest.get('video_url')}")
        args.append(f"--max-videos={max(1, min(40, request.max_videos))}")
        for keyword in request.keyword:
            if keyword:
                args.append(f"--keyword={keyword}")
    elif stage_key == "writer_room":
        args.extend(
            [
                "writer-room",
                f"--word-count={max(800, request.word_count)}",
                f"--style={request.style}",
                f"--tone={request.tone}",
            ]
        )
        if request.research_note:
            args.append(f"--research-note={request.research_note}")
    elif stage_key == "edit_plan":
        args.extend(
            [
                "edit-plan",
                f"--target-seconds={max(0, request.target_seconds)}",
                f"--max-scenes={max(4, request.max_scenes)}",
                f"--vision-annotate-limit={max(0, request.vision_annotate_limit)}",
            ]
        )
        if request.script_gs_path:
            args.append(f"--script-gs-path={request.script_gs_path}")
        if request.assets_gs_prefix:
            args.append(f"--assets-gs-prefix={request.assets_gs_prefix}")
        if request.audio_gs_path:
            args.append(f"--audio-gs-path={request.audio_gs_path}")
        if request.no_vision_asset_annotate:
            args.append("--no-vision-asset-annotate")
    elif stage_key == "render_job":
        return runtime.execute_job(runtime.render_job)

    payload = runtime.execute_job(FACTORY_STAGE_JOB_MAP[stage_key], args=args)
    memory.add_log("FACTORY", f"Launched {stage_key} for {manifest.get('topic', request.run_id)}")
    return payload


@app.get("/api/state")
async def get_state():
    return memory.snapshot()


@app.get("/api/factory/state")
async def get_factory_state():
    return build_factory_state()


@app.get("/api/board")
async def get_board():
    return memory.snapshot()["board"]


@app.get("/api/channel-bibles")
async def get_channel_bibles():
    return memory.snapshot()["channel_bibles"]


@app.get("/api/creator-profiles")
async def get_creator_profiles():
    return memory.snapshot()["creator_profiles"]


@app.get("/api/runs")
async def get_recent_runs():
    return memory.snapshot()["recent_runs"]


@app.get("/api/writer-context")
async def get_writer_context(channel: Optional[str] = None):
    return {"context": memory.build_writer_context(target_channel=channel)}


@app.post("/api/log")
async def add_log(log: LogEntry):
    memory.add_log(log.agent, log.message, timestamp=log.timestamp)
    return {"status": "ok"}


@app.post("/api/task")
async def update_task(task_update: TaskUpdate):
    memory.update_task(task_update.dict())
    return {"status": "ok"}


@app.post("/api/scene")
async def update_scene(scene: SceneUpdate):
    memory.update_scene(scene.dict(exclude_none=True))
    return {"status": "ok"}


@app.post("/api/brief")
async def submit_brief(brief: BriefSubmission):
    payload = memory.submit_brief(brief.dict())
    return {"status": "queued", "id": payload["id"]}


@app.post("/api/feedback")
async def capture_feedback(feedback: FeedbackEvent):
    event = memory.add_feedback(feedback.dict())
    return {"status": "learned", "id": event["id"]}


@app.post("/api/channel-bible")
async def upsert_channel_bible(bible: ChannelBibleSubmission):
    payload = memory.upsert_channel_bible(bible.dict(exclude_none=True))
    return {"status": "ok", "id": payload["id"]}


@app.post("/api/channel-bible/generate")
async def generate_channel_bible(request: ChannelBibleGenerateRequest):
    python_bin = os.path.join(ROOT_DIR, ".venv", "bin", "python")
    if not os.path.exists(python_bin):
        raise HTTPException(status_code=500, detail="Missing .venv Python for channel bible generation")

    cmd = [python_bin, os.path.join(ROOT_DIR, "research-agents", "build_channel_bible.py")]
    if request.creator:
        cmd.extend(["--creator", request.creator])
    if request.channel_name:
        cmd.extend(["--channel-name", request.channel_name])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=ROOT_DIR)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=result.stderr.strip() or result.stdout.strip() or "Generation failed")

    return {"status": "ok", "payload": result.stdout.strip()}


@app.post("/api/creator-profile")
async def upsert_creator_profile(profile: CreatorProfileSubmission):
    payload = memory.upsert_creator_profile(profile.dict(exclude_none=True))
    return {"status": "ok", "id": payload["id"]}


@app.post("/api/creator-intel/ingest")
async def ingest_creator_intel(request: CreatorIntelIngestRequest):
    creator_url = request.creator_url.strip()
    video_url = request.video_url.strip()
    if not creator_url and not video_url:
        raise HTTPException(status_code=400, detail="Provide a creator URL or a video URL")

    python_bin = os.path.join(ROOT_DIR, ".venv", "bin", "python")
    if not os.path.exists(python_bin):
        raise HTTPException(status_code=500, detail="Missing .venv Python for creator ingestion")

    cmd = [python_bin, os.path.join(RESEARCH_DIR, "ingest_creator_intel.py"), "--label", request.label.strip() or creator_url or video_url]
    if creator_url:
        cmd.extend(["--creator-url", creator_url])
    if video_url:
        cmd.extend(["--video-url", video_url])
    cmd.extend(["--max-videos", str(max(1, min(40, int(request.max_videos or 12))))])
    for keyword in request.keywords:
        if keyword:
            cmd.extend(["--keyword", keyword])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=ROOT_DIR)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=result.stderr.strip() or result.stdout.strip() or "Creator ingestion failed")

    memory.add_log("CREATOR INTEL", f"Ingested creator intelligence for {creator_url or video_url}")
    return {"status": "ok", "payload": result.stdout.strip()}


@app.post("/api/board/card")
async def upsert_board_card(card: BoardCard):
    payload = memory.upsert_board_card(card.dict())
    return {"status": "ok", "id": payload["id"]}


@app.post("/api/board/move")
async def move_board_card(move: CardMove):
    try:
        payload = memory.move_board_card(move.card_id, move.to_lane_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Card not found: {move.card_id}")
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Lane not found: {move.to_lane_id}")
    return {"status": "ok", "id": payload["id"]}


@app.post("/api/factory/start")
async def start_factory(request: dict):
    run_id = (request or {}).get("run_id", "").strip()
    topic = (request or {}).get("topic", "Untitled Run").strip() or "Untitled Run"

    try:
        if run_id:
            payload = memory.move_board_card(run_id, "research_swarm")
        else:
            brief = memory.submit_brief(
                {
                    "title": topic,
                    "angle": request.get("angle", "Launch a multi-agent production run."),
                    "audience": "YouTube",
                    "goal": request.get("goal", "Move from idea intake into active swarm execution."),
                    "notes": request.get("notes", ""),
                    "priority": request.get("priority", "high"),
                    "target_creators": request.get("target_creators", []),
                    "trend_window": request.get("trend_window", "7d"),
                    "constraints": request.get("constraints", []),
                }
            )
            payload = memory.move_board_card(brief["id"], "research_swarm")
        memory.add_log("FACTORY", f"Swarm launched for {payload.get('title', topic)}")
        return {"status": "started", "card": payload}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/factory/pipeline")
async def launch_factory_pipeline(request: FactoryPipelineRequest):
    topic = request.title.strip() or "Untitled Factory Run"
    run_id = request.run_id.strip()

    try:
        if run_id:
            card = memory.move_board_card(run_id, "research_swarm")
        else:
            brief = memory.submit_brief(
                {
                    "title": topic,
                    "angle": request.angle or "Turn the idea into a cloud-first creator production run.",
                    "audience": "YouTube",
                    "goal": request.goal or "Launch creator research and writing from the GCP control plane.",
                    "notes": request.notes,
                    "priority": "high",
                    "target_creators": request.target_creators,
                    "trend_window": "7d",
                    "constraints": [],
                }
            )
            card = memory.move_board_card(brief["id"], "research_swarm")
            run_id = brief["id"]

        manifest = upsert_factory_run_manifest(
            run_id,
            {
                "topic": topic,
                "angle": request.angle,
                "goal": request.goal,
                "notes": request.notes,
                "creator_url": request.creator_url,
                "video_url": request.video_url,
                "channel_name": request.channel_name,
                "target_creators": request.target_creators,
                "max_videos": request.max_videos,
            },
        )
        community_payload = launch_factory_stage(
            FactoryStageLaunchRequest(
                run_id=run_id,
                topic=manifest.get("topic", topic),
                angle=manifest.get("angle", ""),
                goal=manifest.get("goal", ""),
                notes=manifest.get("notes", ""),
                stage="community_scan",
                channel_name=manifest.get("channel_name", request.channel_name),
                target_creators=manifest.get("target_creators", request.target_creators),
            )
        )

        creator_payload = None
        if request.creator_url.strip() or request.video_url.strip():
            creator_payload = launch_factory_stage(
                FactoryStageLaunchRequest(
                    run_id=run_id,
                    topic=manifest.get("topic", topic),
                    angle=manifest.get("angle", ""),
                    goal=manifest.get("goal", ""),
                    notes=manifest.get("notes", ""),
                    stage="creator_intel",
                    creator_url=request.creator_url.strip(),
                    video_url=request.video_url.strip(),
                    channel_name=manifest.get("channel_name", request.channel_name),
                    target_creators=manifest.get("target_creators", request.target_creators),
                    max_videos=request.max_videos,
                )
            )

        return {
            "status": "started",
            "run_id": run_id,
            "card": card,
            "community": community_payload,
            "creator_intel": creator_payload,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/factory/scan")
async def run_factory_scan(request: FactoryScanRequest):
    try:
        payload = scan_community_signal(
            subreddits=request.subreddits or None,
            repos=request.repos or None,
            per_subreddit=max(1, min(8, request.per_subreddit or 4)),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    for index, signal in enumerate(payload["signals"]):
        memory.upsert_item("community_signals", signal["id"], signal, sort_order=time.time() - index)
    for index, repo in enumerate(payload["repos"]):
        memory.upsert_item("community_repos", repo["id"], repo, sort_order=time.time() - index)
    for index, rec in enumerate(payload["recommendations"]):
        memory.upsert_item("community_recommendations", rec["id"], rec, sort_order=time.time() - index)
    memory.set_singleton("community_summary", payload["summary"])
    memory.add_log("COMMUNITY SCOUT", "Refreshed Reddit and GitHub signal map for Remotion/video automation workflows.")
    return {"status": "ok", "summary": payload["summary"]}


@app.post("/api/factory/stage")
async def run_factory_stage(request: FactoryStageLaunchRequest):
    try:
        payload = launch_factory_stage(request)
        return {"status": "started", **payload}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/factory/render-job")
async def run_render_job():
    try:
        payload = runtime.execute_job()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    memory.add_log("CLOUD RENDER", f"Triggered Cloud Run job {payload.get('job')} ({payload.get('operation', 'pending')})")
    return {"status": "started", **payload}

class VideoRenderRequest(BaseModel):
    title: str
    channel: str = "default"
    duration: int = 60
    audio_url: str = ""
    bg_url: str = ""
    fg_url: str = ""
    fps: int = 30
    output_file: str = ""
    mode: str = "cloud"

@app.post("/api/video/render")
async def execute_video_render(req: VideoRenderRequest):
    try:
        if req.mode and req.mode.lower() != "cloud":
            raise HTTPException(status_code=400, detail="Local renders are disabled. Use cloud mode only.")

        payload = runtime.execute_render_job(
            title=req.title,
            channel=req.channel,
            duration=req.duration,
            audio_url=req.audio_url,
            bg_url=req.bg_url,
            fg_url=req.fg_url,
            fps=req.fps,
            output_file=req.output_file,
        )
        memory.add_log("VIDEO ENGINE", f"Queued CLOUD render for: {req.title}")
        return {"status": "queued", "mode": "cloud", **payload}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ─────────────────────────────────────────────────────────────────────────────
# RENDER STUDIO — one-click video production endpoints
# ─────────────────────────────────────────────────────────────────────────────
import asyncio
import hashlib
import json as _json
import tempfile
from fastapi import File, UploadFile
from fastapi.responses import StreamingResponse as _SSE

_GCLOUD_CFG = os.path.join(ROOT_DIR, ".gcloud_config")
_GCP_PROJECT  = "cogent-genre-488914-u2"
_GCP_REGION   = "us-central1"
_RENDER_BUCKET = f"{_GCP_PROJECT}-renders"
_RENDER_JOB    = "clawbot-render-job"

def _genv():
    return {**os.environ, "CLOUDSDK_CONFIG": _GCLOUD_CFG}


class RenderStartRequest(BaseModel):
    topic: str
    audio_gcs_url: str = ""
    duration: int = 60
    fast: bool = False
    image_topic: str = ""
    script_text: str = ""


@app.post("/api/render/upload-audio")
async def upload_render_audio(file: UploadFile = File(...)):
    import re
    suffix = os.path.splitext(file.filename or "audio.mp3")[1] or ".mp3"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    duration = 60
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", tmp_path],
            capture_output=True, text=True
        )
        info = _json.loads(r.stdout)
        duration = int(float(info["format"]["duration"]))
    except Exception:
        pass

    slug = re.sub(r"[^a-z0-9_.-]", "_", (file.filename or "audio").lower())[:60]
    h = hashlib.md5(content).hexdigest()[:6]
    blob = f"audio/{h}_{slug}"
    gcs_url = f"gs://{_RENDER_BUCKET}/{blob}"

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, lambda: subprocess.run(
        ["gcloud", "storage", "cp", tmp_path, gcs_url, "--project", _GCP_PROJECT],
        env=_genv(), capture_output=True
    ))
    os.unlink(tmp_path)
    return {"gcs_url": gcs_url, "filename": file.filename, "duration": duration}


@app.post("/api/render/start")
async def start_render_job(req: RenderStartRequest):
    import re, urllib.parse
    slug = re.sub(r"[^a-z0-9 ]", "", req.topic.lower().strip())
    slug = re.sub(r"\s+", "_", slug)[:40]
    h = hashlib.md5(req.topic.encode()).hexdigest()[:6]
    slug = f"{slug}_{h}"
    output_file = f"{slug}.mp4"

    env_vars = {
        "TOPIC": req.topic,
        "DURATION": str(req.duration),
        "OUTPUT_FILE": output_file,
        "RENDER_BUCKET": _RENDER_BUCKET,
        "FAST": "1" if req.fast else "0",
    }
    if req.audio_gcs_url:
        env_vars["AUDIO_GCS_URL"] = req.audio_gcs_url
    if req.image_topic:
        env_vars["IMAGE_TOPIC"] = req.image_topic
    if req.script_text:
        env_vars["SCRIPT_TEXT"] = urllib.parse.quote_plus(req.script_text)

    env_str = ",".join(f"{k}={v}" for k, v in env_vars.items())
    loop = asyncio.get_event_loop()
    r = await loop.run_in_executor(None, lambda: subprocess.run(
        ["gcloud", "run", "jobs", "execute", _RENDER_JOB,
         "--region", _GCP_REGION, "--project", _GCP_PROJECT,
         "--update-env-vars", env_str,
         "--format", "value(metadata.name)"],
        capture_output=True, text=True, env=_genv()
    ))
    execution = r.stdout.strip()
    if not execution:
        raise HTTPException(status_code=500, detail=r.stderr.strip() or "Job execution failed")
    return {"execution": execution, "output_file": output_file, "slug": slug}


@app.get("/api/render/logs/{execution}")
async def stream_render_logs(execution: str):
    log_filter = (
        f'resource.type="cloud_run_job" '
        f'labels."run.googleapis.com/execution_name"="{execution}"'
    )

    async def _gen():
        seen: set = set()
        genv = _genv()
        loop = asyncio.get_event_loop()
        for _ in range(240):
            try:
                r = await loop.run_in_executor(None, lambda: subprocess.run(
                    ["gcloud", "logging", "read", log_filter,
                     "--freshness", "4h", "--order", "asc", "--limit", "500",
                     "--format", "json", "--project", _GCP_PROJECT],
                    capture_output=True, text=True, env=genv
                ))
                entries = []
                try:
                    entries = _json.loads(r.stdout or "[]")
                except Exception:
                    pass
                for entry in entries:
                    ts = entry.get("timestamp", "")
                    msg = (
                        entry.get("textPayload")
                        or entry.get("jsonPayload", {}).get("message", "")
                        or entry.get("jsonPayload", {}).get("msg", "")
                        or ""
                    ).strip()
                    if not msg:
                        continue
                    key = ts + msg[:50]
                    if key not in seen:
                        seen.add(key)
                        yield f"data: {_json.dumps({'ts': ts, 'msg': msg, 'type': 'log'})}\n\n"

                sr = await loop.run_in_executor(None, lambda: subprocess.run(
                    ["gcloud", "run", "jobs", "executions", "describe", execution,
                     "--region", _GCP_REGION, "--project", _GCP_PROJECT,
                     "--format", "value(status.conditions[0].type,status.conditions[0].status)"],
                    capture_output=True, text=True, env=genv
                ))
                out = sr.stdout.strip().lower()
                if "complete\ttrue" in out or "succeeded" in out:
                    yield f"data: {_json.dumps({'type': 'done', 'msg': '✅ Render complete!'})}\n\n"
                    return
                if "complete\tfalse" in out or "failed" in out:
                    yield f"data: {_json.dumps({'type': 'error', 'msg': '❌ Job failed.'})}\n\n"
                    return
            except Exception as exc:
                yield f"data: {_json.dumps({'type': 'error', 'msg': str(exc)})}\n\n"
            await asyncio.sleep(4)
        yield f"data: {_json.dumps({'type': 'timeout', 'msg': 'Stream closed — job still running in cloud.'})}\n\n"

    return _SSE(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.get("/api/render/history")
async def render_history():
    loop = asyncio.get_event_loop()
    r = await loop.run_in_executor(None, lambda: subprocess.run(
        ["gcloud", "run", "jobs", "executions", "list",
         "--job", _RENDER_JOB, "--region", _GCP_REGION, "--project", _GCP_PROJECT,
         "--limit", "12", "--format", "json"],
        capture_output=True, text=True, env=_genv()
    ))
    execs = []
    try:
        for ex in _json.loads(r.stdout or "[]"):
            name = ex.get("metadata", {}).get("name", "")
            created = ex.get("metadata", {}).get("creationTimestamp", "")
            conds = ex.get("status", {}).get("conditions", [{}])
            ctype = (conds[0].get("type", "") if conds else "").lower()
            cstatus = (conds[0].get("status", "") if conds else "").lower()
            if ctype == "complete" and cstatus == "true":
                status = "done"
            elif ctype == "complete" and cstatus == "false":
                status = "failed"
            else:
                status = "running"
            containers = (ex.get("spec", {}).get("template", {})
                           .get("spec", {}).get("containers", [{}]))
            env_list = containers[0].get("env", []) if containers else []
            topic = next((e.get("value","") for e in env_list if e.get("name") == "TOPIC"), "")
            output_file = next((e.get("value","") for e in env_list if e.get("name") == "OUTPUT_FILE"), "")
            execs.append({
                "name": name,
                "created": created,
                "status": status,
                "topic": topic,
                "output_file": output_file,
                "download_url": f"/api/render/download/{output_file}" if output_file and status == "done" else "",
            })
    except Exception:
        pass
    return {"executions": execs}


@app.get("/api/render/download/{filename:path}")
async def download_render_file(filename: str):
    from google.cloud import storage as _gcs
    client = _gcs.Client()
    bucket = client.bucket(_RENDER_BUCKET)
    blob = bucket.blob(filename)
    if not blob.exists():
        raise HTTPException(status_code=404, detail="File not found in GCS")
    data = blob.download_as_bytes()
    return _SSE(
        iter([data]),
        media_type="video/mp4",
        headers={"Content-Disposition": f'attachment; filename="{os.path.basename(filename)}"'},
    )

app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
