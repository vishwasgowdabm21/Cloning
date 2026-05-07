#!/usr/bin/env python3
"""
piccolo.ai — Intelligent Video Editing Brain
============================================

  python piccolo.py new      <project> --script <path> --audio <path>
  python piccolo.py build    <project> [--duration 120] [--max-scenes 20] [--style "noir documentary"]
  python piccolo.py generate <project> [--skip-existing]
  python piccolo.py render   <project> [--watch-qa] [--vertical]
  python piccolo.py qa       <project>
  python piccolo.py studio                    # open Remotion Studio
  python piccolo.py doctor                    # check all dependencies
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

# ─── project layout ───────────────────────────────────────────────────────────

ROOT         = Path(__file__).parent
PROJECTS_DIR = ROOT / "piccolo-projects"
REMOTION_DIR = ROOT / "mobster-video"
ENV_FILE     = ROOT / "research-agents" / ".env"


def _load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    for k, v in env.items():
        os.environ.setdefault(k, v)
    return env


def _api_key(env: dict) -> str:
    key = os.environ.get("NVIDIA_API_KEY") or env.get("NVIDIA_API_KEY", "")
    if not key:
        sys.exit("[piccolo] NVIDIA_API_KEY not set. Add to research-agents/.env")
    return key


def _proj(name: str) -> Path:
    return PROJECTS_DIR / name


def _meta(name: str) -> dict:
    p = _proj(name) / "piccolo.json"
    if not p.exists():
        sys.exit(f"[piccolo] Project '{name}' not found. Run: piccolo new {name}")
    return json.loads(p.read_text())


def _legacy_manifest(name: str) -> Path | None:
    p = _proj(name) / "manifest.json"
    return p if p.exists() else None


def _resolve_render_manifest(name: str) -> tuple[Path, Path | None]:
    proj = _proj(name)
    generated = proj / "public" / "manifests" / "generated_manifest.json"
    if generated.exists():
        return generated, proj / "public"

    legacy = _legacy_manifest(name)
    if legacy:
        return legacy, (proj / "public") if (proj / "public").exists() else None

    sys.exit("[piccolo] No manifest. Run: piccolo build + generate first.")


# ─── commands ─────────────────────────────────────────────────────────────────

def cmd_new(args, env):
    name = args.project
    proj = _proj(name)
    if proj.exists():
        sys.exit(f"[piccolo] Project '{name}' already exists.")

    script_src = Path(args.script)
    audio_src  = Path(args.audio)
    if not script_src.exists():
        sys.exit(f"[piccolo] Script not found: {script_src}")
    if not audio_src.exists():
        sys.exit(f"[piccolo] Audio not found: {audio_src}")

    public = proj / "public"
    for d in ["assets/images", "assets/generated", "assets/cutouts",
              "assets/audio", "manifests"]:
        (public / d).mkdir(parents=True)
    (proj / "reports").mkdir(parents=True)

    shutil.copy2(script_src, proj / "script.txt")
    audio_dest = public / "assets" / "audio" / audio_src.name
    shutil.copy2(audio_src, audio_dest)

    meta = {
        "name": name,
        "title": args.title or name.replace("-", " ").title(),
        "script": "script.txt",
        "audio": f"assets/audio/{audio_src.name}",
        "style": args.style or "cinematic documentary",
    }
    (proj / "piccolo.json").write_text(json.dumps(meta, indent=2))

    print(f"\n[piccolo] Created '{name}'")
    print(f"  Script:  {proj / 'script.txt'}")
    print(f"  Audio:   {audio_dest}")
    print(f"\n  Next: python piccolo.py build {name}")


def cmd_build(args, env):
    """Pass 1 (plan) + Pass 2 (enrich): script → enriched scene plan → manifest."""
    from piccolo.brain import Brain
    from piccolo.renderer import ManifestBuilder

    name = args.project
    meta = _meta(name)
    proj = _proj(name)
    public = proj / "public"

    script_text = (proj / meta["script"]).read_text()
    audio_path  = public / meta["audio"]
    style       = args.style or meta.get("style", "documentary")
    duration    = args.duration or _estimate_duration(script_text)
    max_scenes  = args.max_scenes

    print(f"\n[piccolo/brain] Planning '{meta['title']}' ({duration}s, {max_scenes} scenes max)...")
    brain = Brain(api_key=_api_key(env))

    scenes = brain.plan(meta["title"], script_text, duration, max_scenes)
    print(f"  → {len(scenes)} scenes planned")

    print("\n[piccolo/brain] Enriching with visual prompts...")
    scenes = brain.enrich(scenes, style=style)

    # Save enriched plan for inspection
    plan_path = proj / "scene_plan.json"
    plan_path.write_text(json.dumps(scenes, indent=2))
    print(f"  → Scene plan saved: {plan_path}")

    # Build the manifest (no assets yet — just text card scenes + placeholders)
    print("\n[piccolo/renderer] Building manifest...")
    builder = ManifestBuilder(public_dir=public)
    # Pass empty asset_map — image scenes will have empty layers until generate runs
    manifest = builder.build(
        title=meta["title"],
        scenes=scenes,
        asset_map={},
        audio_path=audio_path,
    )

    manifest_path = public / "manifests" / "generated_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"  → Manifest: {manifest_path}")
    print(f"\n  Next: python piccolo.py generate {name}")


def cmd_generate(args, env):
    """Generate all visual assets: Flux images + rembg cutouts."""
    from piccolo.assets import AssetFactory
    from piccolo.renderer import ManifestBuilder

    name = args.project
    meta = _meta(name)
    proj = _proj(name)
    public = proj / "public"

    plan_path = proj / "scene_plan.json"
    if not plan_path.exists():
        sys.exit(f"[piccolo] No scene plan. Run: python piccolo.py build {name}")
    scenes = json.loads(plan_path.read_text())

    existing_dirs = [
        public / "assets" / "images",
        ROOT / "research-agents" / "output",
    ]

    factory = AssetFactory(
        api_key=_api_key(env),
        output_dir=public / "assets" / "generated",
        existing_dirs=existing_dirs,
    )

    print(f"\n[piccolo/assets] Generating assets for {len(scenes)} scenes...")
    asset_map = factory.build(scenes, skip_existing=not getattr(args, "force", False))

    # Now rebuild manifest with real assets
    from piccolo.brain import Brain
    audio_path = public / meta["audio"]
    builder = ManifestBuilder(public_dir=public)
    manifest = builder.build(
        title=meta["title"],
        scenes=scenes,
        asset_map={
            sid: {k: str(v) if v else None for k, v in amap.items()}
            for sid, amap in asset_map.items()
        },
        audio_path=audio_path,
    )

    manifest_path = public / "manifests" / "generated_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"\n[piccolo] Manifest updated with real assets: {manifest_path}")
    print(f"\n  Next: python piccolo.py render {name}")


def cmd_render(args, env):
    """Sync assets to Remotion and render."""
    from piccolo.renderer import Renderer, REMOTION_DIR

    name = args.project
    proj = _proj(name)
    manifest_src, public = _resolve_render_manifest(name)

    # Sync public/ into Remotion public/
    remotion_public = REMOTION_DIR / "public"
    if public and public.exists():
        _merge(public, remotion_public)

    # Also copy the manifest into Remotion src/manifests/ for Studio access
    remotion_manifests = REMOTION_DIR / "src" / "manifests"
    remotion_public_manifests = remotion_public / "manifests"
    remotion_manifests.mkdir(exist_ok=True)
    remotion_public_manifests.mkdir(parents=True, exist_ok=True)
    remotion_manifest = remotion_manifests / f"{name}_manifest.json"
    shutil.copy2(manifest_src, remotion_manifest)
    shutil.copy2(manifest_src, remotion_public_manifests / f"{name}_manifest.json")

    out_video = proj / f"{name}.mp4"
    manifest_rel = f"manifests/{name}_manifest.json"
    duration_frames = None

    if args.clip:
        duration_frames = int(args.clip * 30)
        print(f"[piccolo] Rendering {args.clip}s clip ({duration_frames} frames)...")

    renderer = Renderer()
    renderer.render(
        manifest_rel=manifest_rel,
        output_path=out_video,
        duration_frames=duration_frames,
    )
    print(f"\n[piccolo] Video → {out_video}")

    if getattr(args, "watch_qa", False):
        _run_qa(name, out_video, env, watch=True)


def cmd_qa(args, env):
    name = args.project
    proj = _proj(name)
    video_path = proj / f"{name}.mp4"
    if not video_path.exists():
        sys.exit(f"[piccolo] No rendered video. Run: piccolo render {name}")
    _run_qa(name, video_path, env)


def _run_qa(name, video_path, env, watch=False):
    from piccolo.brain import Brain

    print(f"\n[piccolo/eye] Reviewing {video_path.name} with NVIDIA Vision...")
    brain = Brain(api_key=_api_key(env))
    result = brain.review_render(video_path, sample_every=8, max_frames=16)

    proj = _proj(name)
    (proj / "reports").mkdir(parents=True, exist_ok=True)
    report_path = proj / "reports" / "qa_report.json"
    report_path.write_text(json.dumps(result, indent=2))

    summary = result.get("summary", {})
    if not isinstance(summary, dict):
        summary = {}
    score = summary.get("overall_score", "?")
    issues = summary.get("major_issues", [])
    fixes = summary.get("quick_fixes", [])

    print(f"\n  Score: {score}/100")
    for i in issues:
        print(f"  issue: {i}")
    for f in fixes:
        print(f"  fix:   {f}")
    print(f"\n  Full report: {report_path}")


def cmd_studio(args, env):
    from piccolo.renderer import Renderer
    Renderer().studio()


def cmd_doctor(args, env):
    print("\n[piccolo] Checking dependencies...\n")
    checks = [
        ("Python ≥3.9",    lambda: sys.version_info >= (3, 9)),
        ("openai",         lambda: __import__("openai")),
        ("requests",       lambda: __import__("requests")),
        ("Pillow",         lambda: __import__("PIL")),
        ("rembg",          lambda: __import__("rembg")),
        ("ffmpeg (cli)",   lambda: __import__("subprocess").run(
                                ["ffmpeg", "-version"], capture_output=True).returncode == 0),
        ("node/npx",       lambda: __import__("subprocess").run(
                                ["npx", "--version"], capture_output=True).returncode == 0),
        ("NVIDIA_API_KEY", lambda: bool(_api_key(env))),
        ("remotion deps",  lambda: (REMOTION_DIR / "node_modules").exists()),
        ("scene plan model", lambda: (ROOT / "piccolo" / "brain.py").exists()),
    ]
    ok = True
    for label, fn in checks:
        try:
            fn()
            print(f"  [✓] {label}")
        except Exception as exc:
            print(f"  [✗] {label}  ({exc})")
            ok = False
    if ok:
        print("\n  All clear. piccolo is ready.\n")
    else:
        print("\n  Fix the above before running a build.\n")


# ─── helpers ──────────────────────────────────────────────────────────────────

def _estimate_duration(script: str) -> int:
    words = len(script.split())
    return max(60, int((words / 145) * 60))


def _merge(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.rglob("*"):
        if item.is_file():
            rel = item.relative_to(src)
            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or item.stat().st_mtime > target.stat().st_mtime:
                shutil.copy2(item, target)


# ─── CLI ──────────────────────────────────────────────────────────────────────

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="piccolo", description="piccolo.ai — video editing brain")
    sub = p.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new", help="Create a project from script + audio")
    n.add_argument("project")
    n.add_argument("--script", required=True)
    n.add_argument("--audio", required=True)
    n.add_argument("--title", default=None)
    n.add_argument("--style", default=None)

    b = sub.add_parser("build", help="Plan + enrich scenes (NIM LLM)")
    b.add_argument("project")
    b.add_argument("--duration", type=int, default=0, help="Target seconds (0=auto)")
    b.add_argument("--max-scenes", type=int, default=22)
    b.add_argument("--style", default=None)

    g = sub.add_parser("generate", help="Generate images + cutouts (Flux + rembg)")
    g.add_argument("project")
    g.add_argument("--force", action="store_true", help="Regenerate existing assets")

    r = sub.add_parser("render", help="Render via Remotion")
    r.add_argument("project")
    r.add_argument("--clip", type=float, default=0, metavar="SEC",
                   help="Render only first N seconds (for QA)")
    r.add_argument("--watch-qa", action="store_true")

    q = sub.add_parser("qa", help="Vision QA on rendered video")
    q.add_argument("project")

    sub.add_parser("studio", help="Open Remotion Studio")
    sub.add_parser("doctor", help="Check all dependencies")

    return p


COMMANDS = {
    "new": cmd_new,
    "build": cmd_build,
    "generate": cmd_generate,
    "render": cmd_render,
    "qa": cmd_qa,
    "studio": cmd_studio,
    "doctor": cmd_doctor,
}


def main():
    env = _load_env()
    parser = _parser()
    args = parser.parse_args()

    print(f"\n  piccolo.ai  ·  {args.cmd}")
    print("  " + "─" * 38)

    COMMANDS[args.cmd](args, env)


if __name__ == "__main__":
    main()
