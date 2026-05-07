#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Optional

import requests
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2 import id_token

ROOT_DIR = Path(__file__).resolve().parents[1]
RESEARCH_DIR = ROOT_DIR / "research-agents"
SAMPLE_ASSET_DIR = ROOT_DIR / "iran-video" / "preview_frames"
SAMPLE_AUDIO_PATH = ROOT_DIR / "test_voice.mp3"
SAMPLE_SCRIPT_PATH = ROOT_DIR / "factory" / "sample_assets" / "smoke_script.md"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(RESEARCH_DIR) not in sys.path:
    sys.path.insert(0, str(RESEARCH_DIR))

load_dotenv(RESEARCH_DIR / ".env")

from factory.artifact_store import FactoryArtifactStore
from factory.community_signal import scan_community_signal


def now_iso() -> str:
    return __import__("time").strftime("%Y-%m-%dT%H:%M:%S")


def stage_slug(command: str) -> str:
    return command.replace("-", "_")


def run_prefix(run_id: str) -> str:
    return f"factory_runs/{run_id}"


def stage_prefix(run_id: str, stage: str) -> str:
    return f"{run_prefix(run_id)}/stages/{stage}"


def run_manifest_path(run_id: str) -> str:
    return f"{run_prefix(run_id)}/run.json"


def stage_report_path(run_id: str, stage: str) -> str:
    return f"{stage_prefix(run_id, stage)}/report.json"


def parse_json_from_text(text: str) -> Any:
    raw = text.strip()
    if not raw:
        raise ValueError("No JSON payload in command output")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    for line in reversed(raw.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError("Unable to parse JSON from command output")


def load_run_manifest(artifacts: FactoryArtifactStore, run_id: str) -> dict[str, Any]:
    path = run_manifest_path(run_id)
    if not artifacts.exists(path):
        return {}
    payload = artifacts.read_json(path)
    return payload if isinstance(payload, dict) else {}


def upsert_run_manifest(
    artifacts: FactoryArtifactStore,
    run_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    current = load_run_manifest(artifacts, run_id)
    merged = {**current, **{k: v for k, v in updates.items() if v not in (None, "", [], {})}}
    merged["run_id"] = run_id
    merged["updated_at"] = now_iso()
    if "created_at" not in merged:
        merged["created_at"] = now_iso()
    artifacts.write_json(run_manifest_path(run_id), merged)
    return merged


def fetch_dashboard_writer_context(dashboard_url: str) -> str:
    base = dashboard_url.rstrip("/")
    token = id_token.fetch_id_token(Request(), base)
    response = requests.get(
        f"{base}/api/writer-context",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    return str(payload.get("context", "")).strip()


def download_prefix(
    artifacts: FactoryArtifactStore,
    prefix: str,
    target_dir: Path,
    *,
    include_suffixes: Optional[set[str]] = None,
) -> list[Path]:
    written: list[Path] = []
    for blob_path in artifacts.list_paths(prefix):
        suffix = Path(blob_path).suffix.lower()
        if include_suffixes and suffix not in include_suffixes:
            continue
        relative = blob_path[len(prefix.rstrip("/") + "/") :]
        target = target_dir / relative
        written.append(artifacts.download_file(blob_path, target))
    return written


def load_stage_report(artifacts: FactoryArtifactStore, run_id: str, stage: str) -> dict[str, Any]:
    path = stage_report_path(run_id, stage)
    if not artifacts.exists(path):
        return {}
    payload = artifacts.read_json(path)
    return payload if isinstance(payload, dict) else {}


def summarize_creator_profiles(output_dir: Path) -> list[dict[str, Any]]:
    index_path = output_dir / "youtube" / "creator_intel" / "index.json"
    if not index_path.exists():
        return []
    index = json.loads(index_path.read_text(encoding="utf-8"))
    profiles: list[dict[str, Any]] = []
    for item in index:
        json_path = item.get("json", "")
        if not json_path:
            continue
        profile_path = Path(json_path)
        if not profile_path.exists():
            continue
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        profiles.append(
            {
                "creator": profile.get("creator"),
                "videos_analyzed": profile.get("videos_analyzed", 0),
                "transcript_count": profile.get("transcript_count", 0),
                "avg_title_length": profile.get("avg_title_length", 0),
                "question_title_ratio": profile.get("question_title_ratio", 0),
                "top_title_phrases": profile.get("top_title_phrases", [])[:6],
                "sample_hooks": profile.get("sample_hooks", [])[:3],
            }
        )
    return profiles


def run_community_scan(args: argparse.Namespace, artifacts: FactoryArtifactStore, manifest: dict[str, Any]) -> dict[str, Any]:
    payload = scan_community_signal(
        subreddits=args.subreddit or None,
        repos=args.repo or None,
        per_subreddit=max(1, min(8, args.per_subreddit)),
    )
    prefix = stage_prefix(args.run_id, "community_scan")
    signals_gs = artifacts.write_json(f"{prefix}/signals.json", payload["signals"])
    repos_gs = artifacts.write_json(f"{prefix}/repos.json", payload["repos"])
    recs_gs = artifacts.write_json(f"{prefix}/recommendations.json", payload["recommendations"])
    return {
        "run_id": args.run_id,
        "stage": "community_scan",
        "status": "success",
        "topic": manifest.get("topic") or args.topic,
        "summary": payload["summary"],
        "signals_gs_path": signals_gs,
        "repos_gs_path": repos_gs,
        "recommendations_gs_path": recs_gs,
        "top_signal_titles": [item.get("title", "") for item in payload["signals"][:6]],
        "top_repo_names": [item.get("name", "") for item in payload["repos"][:6]],
    }


def run_creator_intel(args: argparse.Namespace, artifacts: FactoryArtifactStore, manifest: dict[str, Any]) -> dict[str, Any]:
    creator_url = args.creator_url or manifest.get("creator_url", "")
    video_url = args.video_url or manifest.get("video_url", "")
    if not creator_url and not video_url:
        raise ValueError("Creator Intel stage needs --creator-url or --video-url")

    label = args.label or manifest.get("topic") or creator_url or video_url or args.run_id
    cmd = [
        sys.executable,
        str(RESEARCH_DIR / "ingest_creator_intel.py"),
        "--label",
        label,
        "--max-videos",
        str(max(1, min(40, args.max_videos))),
    ]
    if creator_url:
        cmd.extend(["--creator-url", creator_url])
    if video_url:
        cmd.extend(["--video-url", video_url])
    for keyword in args.keyword:
        if keyword:
            cmd.extend(["--keyword", keyword])

    result = subprocess.run(
        cmd,
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        timeout=3600,
    )

    prefix = stage_prefix(args.run_id, "creator_intel")
    artifacts.write_text(f"{prefix}/stdout.txt", result.stdout or "")
    artifacts.write_text(f"{prefix}/stderr.txt", result.stderr or "")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Creator Intel job failed")

    payload = parse_json_from_text(result.stdout)
    output_dir = Path(payload["output_dir"])
    uploaded = artifacts.upload_tree(
        output_dir,
        f"{prefix}/workspace",
        include_suffixes={".json", ".md", ".txt"},
    )
    creator_profiles = summarize_creator_profiles(output_dir)
    return {
        "run_id": args.run_id,
        "stage": "creator_intel",
        "status": "success",
        "topic": manifest.get("topic") or args.topic,
        "creator_url": creator_url,
        "video_url": video_url,
        "items_collected": payload.get("items_collected", 0),
        "workspace_root": artifacts.gs_url(f"{prefix}/workspace"),
        "uploaded_files": len(uploaded),
        "creator_profiles": creator_profiles,
    }


async def run_writer_room(args: argparse.Namespace, artifacts: FactoryArtifactStore, manifest: dict[str, Any]) -> dict[str, Any]:
    from agents.script_writer_agent import ScriptWriterAgent
    from utils.storage import ResultStore

    topic = manifest.get("topic") or args.topic or args.run_id
    community = load_stage_report(artifacts, args.run_id, "community_scan")
    creator = load_stage_report(artifacts, args.run_id, "creator_intel")
    dashboard_url = args.dashboard_url or os.getenv("FACTORY_DASHBOARD_URL", "")
    writer_context = ""
    if dashboard_url:
        try:
            writer_context = fetch_dashboard_writer_context(dashboard_url)
        except Exception:
            writer_context = ""

    temp_root = Path(tempfile.mkdtemp(prefix="factory_writer_"))
    store = ResultStore(str(temp_root), topic)
    store.add(
        "factory_brief",
        {
            "type": "brief",
            "title": topic,
            "angle": manifest.get("angle", args.angle),
            "goal": manifest.get("goal", args.goal),
            "notes": manifest.get("notes", args.notes),
            "target_creators": manifest.get("target_creators", args.target_creator),
        },
    )
    if community:
        for title in community.get("top_signal_titles", []):
            store.add("community_signal", {"type": "signal", "title": title})
        for repo in community.get("top_repo_names", []):
            store.add("community_repo", {"type": "repo", "name": repo})
        if community.get("summary"):
            store.add("community_summary", community["summary"])
    if creator:
        for profile in creator.get("creator_profiles", []):
            store.add("creator_intel", profile)
    if args.research_note:
        store.add("operator_note", {"type": "note", "content": args.research_note})

    config = {
        "topic": topic,
        "script_word_count": max(800, args.word_count),
        "script_style": args.style,
        "script_tone": args.tone,
        "script_brief": manifest.get("angle") or args.angle or "",
        "script_channel": manifest.get("channel_name") or args.channel_name,
        "script_memory_context_override": writer_context,
        "script_research_model": os.getenv("NIM_RESEARCH_MODEL", os.getenv("NVIDIA_NIM_MODEL", "meta/llama-3.3-70b-instruct")),
        "script_reasoning_model": os.getenv("NIM_REASONING_MODEL", os.getenv("NVIDIA_NIM_MODEL", "deepseek-ai/deepseek-r1")),
        "script_creative_model": os.getenv("NIM_CREATIVE_MODEL", os.getenv("NVIDIA_NIM_MODEL", "writer/palmyra-creative-122b")),
    }
    agent = ScriptWriterAgent(config, store)
    await agent.start()
    store.save_to_disk()

    base_dir = Path(store.base_dir)
    script_path = base_dir / "script.md"
    if not script_path.exists():
        raise RuntimeError("Writer room did not produce script.md")

    prefix = stage_prefix(args.run_id, "writer_room")
    artifacts.upload_tree(base_dir, prefix, include_suffixes={".json", ".md"})
    script_gs = artifacts.gs_url(f"{prefix}/script.md")
    script_text = script_path.read_text(encoding="utf-8")
    return {
        "run_id": args.run_id,
        "stage": "writer_room",
        "status": "success",
        "topic": topic,
        "script_gs_path": script_gs,
        "word_count": len(script_text.split()),
        "used_dashboard_memory": bool(writer_context),
        "source_counts": {
            "community_signals": len(community.get("top_signal_titles", [])),
            "creator_profiles": len(creator.get("creator_profiles", [])),
        },
    }


def resolve_script_source(args: argparse.Namespace, artifacts: FactoryArtifactStore, temp_root: Path) -> Path:
    if args.script_gs_path:
        return artifacts.download_file(args.script_gs_path, temp_root / "inputs" / "script.md")
    writer_report = load_stage_report(artifacts, args.run_id, "writer_room")
    if writer_report.get("script_gs_path"):
        return artifacts.download_file(writer_report["script_gs_path"], temp_root / "inputs" / "script.md")
    if SAMPLE_SCRIPT_PATH.exists():
        return SAMPLE_SCRIPT_PATH
    raise FileNotFoundError("No script artifact found for edit plan stage")


def resolve_audio_source(args: argparse.Namespace, artifacts: FactoryArtifactStore, temp_root: Path) -> Path:
    if args.audio_gs_path:
        return artifacts.download_file(args.audio_gs_path, temp_root / "inputs" / "audio" / Path(args.audio_gs_path).name)
    if SAMPLE_AUDIO_PATH.exists():
        return SAMPLE_AUDIO_PATH
    raise FileNotFoundError("No bundled audio sample available")


def resolve_asset_dirs(args: argparse.Namespace, artifacts: FactoryArtifactStore, temp_root: Path) -> list[Path]:
    if args.assets_gs_prefix:
        target_dir = temp_root / "inputs" / "assets"
        target_dir.mkdir(parents=True, exist_ok=True)
        paths = download_prefix(
            artifacts,
            args.assets_gs_prefix,
            target_dir,
            include_suffixes={".png", ".jpg", ".jpeg", ".webp"},
        )
        if paths:
            return [target_dir]
    if SAMPLE_ASSET_DIR.exists():
        return [SAMPLE_ASSET_DIR]
    raise FileNotFoundError("No asset directory available for edit plan stage")


def run_edit_plan(args: argparse.Namespace, artifacts: FactoryArtifactStore, manifest: dict[str, Any]) -> dict[str, Any]:
    from video_studio.nim_editing_brain import NimEditingBrain

    api_key = os.getenv("NVIDIA_API_KEY", "")
    if not api_key:
        raise ValueError("NVIDIA_API_KEY is required for edit-plan stage")

    temp_root = Path(tempfile.mkdtemp(prefix="factory_edit_"))
    public_dir = temp_root / "public"
    output_manifest = temp_root / "edit_manifest.json"
    output_report = temp_root / "edit_report.json"

    script_path = resolve_script_source(args, artifacts, temp_root)
    audio_path = resolve_audio_source(args, artifacts, temp_root)
    asset_dirs = resolve_asset_dirs(args, artifacts, temp_root)

    brain = NimEditingBrain(
        api_key=api_key,
        base_url=os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
        llm_model=os.getenv("NVIDIA_NIM_MODEL", "meta/llama-3.3-70b-instruct"),
        vision_model=os.getenv("NVIDIA_NIM_VISION_MODEL", "meta/llama-3.2-90b-vision-instruct"),
    )
    report = brain.plan(
        title=manifest.get("topic") or args.topic or args.run_id,
        script_path=script_path,
        public_dir=public_dir,
        asset_dirs=asset_dirs,
        audio_path=audio_path,
        output_manifest=output_manifest,
        output_report=output_report,
        target_seconds=max(args.target_seconds, 0),
        max_scenes=max(4, args.max_scenes),
        annotate_with_vision=not args.no_vision_asset_annotate,
        annotate_limit=max(args.vision_annotate_limit, 0),
        enabled_style_packs=args.enabled_style_pack or None,
        default_show_style=args.default_show_style,
        caption_strategy=args.caption_strategy,
        asset_diversity_threshold=max(args.asset_diversity_threshold, 0.0),
    )

    prefix = stage_prefix(args.run_id, "edit_plan")
    manifest_gs = artifacts.upload_file(output_manifest, f"{prefix}/edit_manifest.json")
    report_gs = artifacts.upload_file(output_report, f"{prefix}/edit_report.json")
    if public_dir.exists():
        artifacts.upload_tree(public_dir, f"{prefix}/public")

    return {
        "run_id": args.run_id,
        "stage": "edit_plan",
        "status": "success",
        "topic": manifest.get("topic") or args.topic,
        "script_source": script_path.name,
        "asset_source": [str(path) for path in asset_dirs],
        "manifest_gs_path": manifest_gs,
        "detail_report_gs_path": report_gs,
        "scene_count": report.get("scene_count", 0),
        "asset_count": report.get("asset_count", 0),
        "target_seconds": report.get("target_seconds", 0),
        "selected_style_packs": sorted(report.get("style_pack_counts", {}).keys()),
        "style_pack_counts": report.get("style_pack_counts", {}),
        "asset_score_summaries": report.get("asset_score_summaries", []),
        "render_baseline": report.get("render_pipeline", []),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run factory stages inside Cloud Run Jobs")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--topic", default="")
    parser.add_argument("--project-id", default=os.getenv("FACTORY_GCP_PROJECT", os.getenv("GOOGLE_CLOUD_PROJECT", "cogent-genre-488914-u2")))
    parser.add_argument("--bucket", default=os.getenv("FACTORY_ARTIFACT_BUCKET", os.getenv("FACTORY_RENDER_BUCKET", "cogent-genre-488914-u2-renders")))
    parser.add_argument("--dashboard-url", default=os.getenv("FACTORY_DASHBOARD_URL", ""))
    parser.add_argument("--angle", default="")
    parser.add_argument("--goal", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument("--channel-name", default="Main YouTube")
    parser.add_argument("--target-creator", action="append", default=[])

    sub = parser.add_subparsers(dest="command", required=True)

    community = sub.add_parser("community-scan", help="Scan Reddit and GitHub for workflow signals")
    community.add_argument("--subreddit", action="append", default=[])
    community.add_argument("--repo", action="append", default=[])
    community.add_argument("--per-subreddit", type=int, default=4)

    creator = sub.add_parser("creator-intel", help="Expand a creator or video link into creator intelligence")
    creator.add_argument("--creator-url", default="")
    creator.add_argument("--video-url", default="")
    creator.add_argument("--label", default="")
    creator.add_argument("--max-videos", type=int, default=10)
    creator.add_argument("--keyword", action="append", default=[])

    writer = sub.add_parser("writer-room", help="Generate a script from staged research and operator doctrine")
    writer.add_argument("--word-count", type=int, default=2200)
    writer.add_argument("--style", default="video_essay")
    writer.add_argument("--tone", default="investigative, cinematic, sharp")
    writer.add_argument("--research-note", default="")

    edit = sub.add_parser("edit-plan", help="Generate an edit manifest from the script stage")
    edit.add_argument("--script-gs-path", default="")
    edit.add_argument("--assets-gs-prefix", default="")
    edit.add_argument("--audio-gs-path", default="")
    edit.add_argument("--target-seconds", type=int, default=0)
    edit.add_argument("--max-scenes", type=int, default=14)
    edit.add_argument("--no-vision-asset-annotate", action="store_true")
    edit.add_argument("--vision-annotate-limit", type=int, default=12)
    edit.add_argument("--enabled-style-pack", action="append", default=[])
    edit.add_argument("--default-show-style", default="editorial-documentary")
    edit.add_argument("--caption-strategy", default="editorial-word-by-word")
    edit.add_argument("--asset-diversity-threshold", type=float, default=0.35)
    return parser


async def dispatch(args: argparse.Namespace, artifacts: FactoryArtifactStore, manifest: dict[str, Any]) -> dict[str, Any]:
    if args.command == "community-scan":
        return run_community_scan(args, artifacts, manifest)
    if args.command == "creator-intel":
        return run_creator_intel(args, artifacts, manifest)
    if args.command == "writer-room":
        return await run_writer_room(args, artifacts, manifest)
    if args.command == "edit-plan":
        return run_edit_plan(args, artifacts, manifest)
    raise ValueError(f"Unsupported stage command: {args.command}")


def main() -> int:
    args = build_parser().parse_args()
    artifacts = FactoryArtifactStore(project_id=args.project_id, bucket_name=args.bucket)
    manifest = upsert_run_manifest(
        artifacts,
        args.run_id,
        {
            "topic": args.topic,
            "angle": args.angle,
            "goal": args.goal,
            "notes": args.notes,
            "channel_name": args.channel_name,
            "target_creators": args.target_creator,
        },
    )
    stage = stage_slug(args.command)
    started_at = now_iso()
    try:
        report = asyncio.run(dispatch(args, artifacts, manifest))
        report["started_at"] = started_at
        report["completed_at"] = now_iso()
        artifacts.write_json(stage_report_path(args.run_id, stage), report)
        print(json.dumps(report, indent=2))
        return 0
    except Exception as exc:
        failure = {
            "run_id": args.run_id,
            "stage": stage,
            "status": "failed",
            "error": str(exc),
            "started_at": started_at,
            "completed_at": now_iso(),
            "traceback": traceback.format_exc(limit=20),
        }
        artifacts.write_json(stage_report_path(args.run_id, stage), failure)
        print(json.dumps(failure, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
