"""
Project Manager — Per-Job Isolation + State Persistence
Every video job gets its own /projects/{slug}/ folder.
The dashboard reads from here. Nothing overwrites anything.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = ROOT_DIR / "projects"
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)


STAGES = [
    "created",
    "researching",
    "scripting",
    "asset_search",
    "vision_qa",
    "audio_gen",
    "frame_splice",
    "rendering",
    "complete",
    "error",
]


@dataclass
class ProjectState:
    slug: str
    title: str
    topic: str
    status: str = "created"
    stage: str = "created"
    stage_progress: float = 0.0
    error: Optional[str] = None

    # Paths (relative to project dir)
    script_path: Optional[str] = None
    audio_path: Optional[str] = None
    output_path: Optional[str] = None
    thumbnail_path: Optional[str] = None

    # Metadata
    duration_sec: int = 60
    platform: str = "youtube"
    style_pack: str = "editorial-documentary"
    show_source: Optional[str] = None  # e.g. "bojack" if using frame splicer

    # Metrics
    assets_found: int = 0
    assets_approved: int = 0
    frames_extracted: int = 0
    render_duration_sec: Optional[float] = None

    # Timestamps
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: Optional[str] = None


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9 ]", "", text.lower().strip())
    slug = re.sub(r"\s+", "_", slug)[:50]
    # Add short hash to avoid collisions
    h = hashlib.md5(text.encode()).hexdigest()[:6]
    return f"{slug}_{h}"


class Project:
    def __init__(self, slug: str):
        self.slug = slug
        self.dir = PROJECTS_DIR / slug
        self.state_path = self.dir / "state.json"
        self._state: Optional[ProjectState] = None

    @property
    def state(self) -> ProjectState:
        if self._state is None:
            self._state = self._load()
        return self._state

    def _load(self) -> ProjectState:
        if self.state_path.exists():
            with open(self.state_path) as f:
                data = json.load(f)
            return ProjectState(**data)
        raise FileNotFoundError(f"Project not found: {self.slug}")

    def save(self):
        self.state.updated_at = datetime.utcnow().isoformat()
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.state_path, "w") as f:
            json.dump(asdict(self.state), f, indent=2)

    def advance_stage(self, stage: str, progress: float = 0.0):
        self.state.stage = stage
        self.state.stage_progress = progress
        self.state.status = "running" if stage not in ("complete", "error") else stage
        self.save()

    def complete(self, output_path: Optional[str] = None):
        self.state.stage = "complete"
        self.state.status = "complete"
        self.state.stage_progress = 100.0
        self.state.completed_at = datetime.utcnow().isoformat()
        if output_path:
            self.state.output_path = output_path
        self.save()

    def fail(self, error: str):
        self.state.stage = "error"
        self.state.status = "error"
        self.state.error = error
        self.save()

    # Convenience path getters — creates dirs on demand
    def frames_dir(self) -> Path:
        p = self.dir / "frames"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def audio_dir(self) -> Path:
        p = self.dir / "audio"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def assets_dir(self) -> Path:
        p = self.dir / "assets"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def output_dir(self) -> Path:
        p = self.dir / "output"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def script_file(self) -> Path:
        return self.dir / "script.txt"

    def assets_manifest(self) -> Path:
        # AssetSelector saves here; run_video.py reads from here
        return self.assets_dir() / "assets_manifest.json"

    def frames_manifest(self) -> Path:
        return self.dir / "frames_manifest.json"

    def write_script(self, text: str):
        self.script_file().write_text(text, encoding="utf-8")
        self.state.script_path = "script.txt"
        self.save()

    def write_assets_manifest(self, assets: list[dict]):
        # Save in AssetSelector-compatible format so trigger_remotion_render can read it
        data = {"assets": assets, "total": len(assets)}
        with open(self.assets_manifest(), "w") as f:
            json.dump(data, f, indent=2)
        approved = sum(1 for a in assets if a.get("approved") is not False)
        self.state.assets_found = len(assets)
        self.state.assets_approved = approved
        self.save()


# --- Factory functions ---

def create_project(topic: str, **kwargs) -> Project:
    """Create a new project for a topic."""
    slug = _slugify(topic)
    proj = Project(slug)
    proj.dir.mkdir(parents=True, exist_ok=True)
    proj._state = ProjectState(
        slug=slug,
        title=kwargs.get("title", topic[:80]),
        topic=topic,
        duration_sec=kwargs.get("duration_sec", 60),
        platform=kwargs.get("platform", "youtube"),
        style_pack=kwargs.get("style_pack", "editorial-documentary"),
        show_source=kwargs.get("show_source"),
    )
    proj.save()
    print(f"[ProjectManager] Created project: {slug}")
    return proj


def get_project(slug: str) -> Project:
    """Load an existing project by slug."""
    return Project(slug)


def list_projects(status: Optional[str] = None) -> list[ProjectState]:
    """List all projects, optionally filtered by status."""
    projects = []
    for state_file in sorted(PROJECTS_DIR.glob("*/state.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with open(state_file) as f:
                data = json.load(f)
            state = ProjectState(**data)
            if status is None or state.status == status:
                projects.append(state)
        except Exception:
            pass
    return projects


def print_projects():
    projects = list_projects()
    if not projects:
        print("[ProjectManager] No projects yet.")
        return
    print(f"\n{'SLUG':<35} {'TOPIC':<35} {'STATUS':<12} {'STAGE':<15}")
    print("-" * 100)
    for p in projects:
        icon = {"complete": "✅", "running": "🔄", "error": "❌", "created": "📝"}.get(p.status, "❓")
        print(f"{icon} {p.slug:<33} {p.topic[:33]:<35} {p.status:<12} {p.stage}")


if __name__ == "__main__":
    print_projects()
