#!/usr/bin/env python3
"""
piccolo.renderer — The Edit Suite

Takes a scene plan + asset map → builds a Remotion manifest → fires the render.

The manifest is the language piccolo speaks to Remotion.
Every creative decision made by Brain and materialized by AssetFactory
is encoded here as a list of scenes with animated layers.

Motion language:
  background: slow drift (Ken Burns) — the world breathing
  cutout:     slightly faster + subtle rotation — the subject alive
  overlay:    near-static, multiply blend — texture/mood layer
"""

from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


REMOTION_DIR = Path(__file__).parent.parent / "mobster-video"


# ─── motion helpers ───────────────────────────────────────────────────────────

def _drift(scale_start: float = 1.0, max_pan: int = 24,
           direction: str = "random") -> dict:
    """A slow, purposeful camera drift for still images."""
    dirs = {
        "left":   (0, -max_pan),
        "right":  (0, max_pan),
        "up":     (-max_pan // 2, 0),
        "down":   (max_pan // 2, 0),
        "zoom":   (0, 0),
        "random": (random.randint(-max_pan, max_pan), random.randint(-max_pan // 2, max_pan // 2)),
    }
    dx, dy = dirs.get(direction, dirs["random"])
    return {
        "x": [0, dx],
        "y": [0, dy],
        "scale": [scale_start, round(scale_start * random.uniform(1.04, 1.10), 3)],
        "rotation": [0, round(random.uniform(-0.6, 0.6), 2)],
        "opacity": [1, 1],
    }


def _float(scale: float = 0.88) -> dict:
    """A floating, breathing motion for foreground cutouts."""
    return {
        "x": [random.randint(-80, 80), random.randint(-60, 60)],
        "y": [random.randint(-30, 60), random.randint(-20, 40)],
        "scale": [scale, round(scale * random.uniform(1.04, 1.12), 3)],
        "rotation": [round(random.uniform(-4, 4), 2), round(random.uniform(-2, 2), 2)],
        "opacity": [0.97, 1],
    }


def _overlay_motion() -> dict:
    return {"x": [0, 0], "y": [0, 0], "scale": [1, 1],
            "rotation": [0, 0], "opacity": [0.16, 0.16]}


# ─── manifest builder ─────────────────────────────────────────────────────────

class ManifestBuilder:
    """Assembles the Remotion manifest from Brain's plan + Factory's assets."""

    def __init__(self, public_dir: Path, fps: int = 30,
                 width: int = 1920, height: int = 1080):
        self.public_dir = public_dir.resolve()
        self.fps = fps
        self.width = width
        self.height = height

    def _rel(self, path: Path) -> str:
        """Get path relative to public_dir for Remotion staticFile()."""
        path = path.resolve()
        try:
            return path.relative_to(self.public_dir).as_posix()
        except ValueError:
            # Copy to public/imported/ if not already inside public_dir
            dest = self.public_dir / "imported" / path.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copy2(path, dest)
            return dest.relative_to(self.public_dir).as_posix()

    def _image_scene(self, scene: dict, assets: dict) -> dict:
        """Build a standard image scene with bg + optional fg + overlay."""
        layers: list[dict] = []

        bg = assets.get("bg")
        if bg and Path(bg).exists():
            layers.append({
                "src": self._rel(Path(bg)),
                "kind": "background",
                "z": 0,
                "blendMode": "normal",
                **_drift(scale_start=1.05),
            })

        fg = assets.get("fg")
        if fg and Path(fg).exists():
            layers.append({
                "src": self._rel(Path(fg)),
                "kind": "cutout",
                "z": 1,
                "blendMode": "normal",
                **_float(),
            })

        overlay = assets.get("overlay")
        if overlay and Path(overlay).exists():
            layers.append({
                "src": self._rel(Path(overlay)),
                "kind": "overlay",
                "z": 2,
                "blendMode": "multiply",
                **_overlay_motion(),
            })

        return {
            "id": scene["id"],
            "startSec": scene["startSec"],
            "durationSec": scene["durationSec"],
            "headline": scene.get("headline", ""),
            "intent": scene.get("intent", ""),
            "voiceover": scene.get("voiceover", ""),
            "keywords": scene.get("keywords", []),
            "layers": layers,
            "caption": {
                "headline": scene.get("headline", ""),
                "body": scene.get("intent", ""),
            },
        }

    def _text_scene(self, scene: dict) -> dict:
        """A pure text card — no image layers. Remotion renders from text props."""
        return {
            "id": scene["id"],
            "startSec": scene["startSec"],
            "durationSec": scene["durationSec"],
            "headline": scene.get("headline", ""),
            "intent": scene.get("intent", ""),
            "voiceover": scene.get("voiceover", ""),
            "keywords": scene.get("keywords", []),
            "layers": [],
            "textCard": {
                "text": scene.get("headline", ""),
                "style": "cinematic",      # maps to CinematicTextCard in Remotion
            },
            "caption": {"headline": "", "body": ""},
        }

    def _stat_scene(self, scene: dict) -> dict:
        """A big-number stat card — bold, centered, optionally colored."""
        return {
            "id": scene["id"],
            "startSec": scene["startSec"],
            "durationSec": scene["durationSec"],
            "headline": scene.get("headline", ""),
            "intent": scene.get("intent", ""),
            "voiceover": scene.get("voiceover", ""),
            "keywords": scene.get("keywords", []),
            "layers": [],
            "textCard": {
                "text": scene.get("stat_value") or scene.get("headline", ""),
                "subtext": scene.get("headline", "") if scene.get("stat_value") else "",
                "style": "stat",
                "color": scene.get("stat_color", "white"),
            },
            "caption": {"headline": "", "body": ""},
        }

    def build(
        self,
        title: str,
        scenes: list[dict],
        asset_map: dict[str, dict],
        audio_path: Path,
        global_style: dict | None = None,
    ) -> dict:
        """
        Assemble the full manifest JSON.
        This is what Remotion ScrapbookDocuEssay reads.
        """
        audio_rel = self._rel(audio_path)

        manifest_scenes = []
        for scene in scenes:
            sid = scene["id"]
            vtype = scene.get("visual_type", "image")
            assets = asset_map.get(sid, {})

            if vtype == "text_card":
                ms = self._text_scene(scene)
            elif vtype == "stat":
                ms = self._stat_scene(scene)
            else:
                ms = self._image_scene(scene, assets)

            manifest_scenes.append(ms)

        total_sec = sum(s["durationSec"] for s in scenes)

        return {
            "meta": {
                "title": title,
                "fps": self.fps,
                "width": self.width,
                "height": self.height,
                "theme": "piccolo-scrapbook",
                "totalSec": total_sec,
            },
            "audio": {"src": audio_rel},
            "globalStyle": {
                "background": "#080808",
                "paperOverlay": True,
                "filmGrain": True,
                "vignette": True,
                **(global_style or {}),
            },
            "scenes": manifest_scenes,
        }


# ─── render interface ─────────────────────────────────────────────────────────

class Renderer:
    """Fires the Remotion render and returns the output path."""

    def __init__(self, remotion_dir: Path = REMOTION_DIR):
        self.remotion_dir = remotion_dir

    def render(
        self,
        manifest_rel: str,         # path relative to public/ — e.g. "manifests/my.json"
        output_path: Path,
        duration_frames: int | None = None,
        composition: str = "ScrapbookDocuEssay",
        concurrency: int = 4,
    ) -> Path:
        """Run `remotion render` and stream output."""
        if duration_frames is None:
            manifest_path = self.remotion_dir / "public" / manifest_rel
            if manifest_path.exists():
                try:
                    manifest = json.loads(manifest_path.read_text())
                    total_sec = max(
                        (
                            float(scene.get("startSec", 0)) + float(scene.get("durationSec", 0))
                            for scene in manifest.get("scenes", [])
                        ),
                        default=5.0,
                    )
                    duration_frames = max(int(math.ceil(total_sec * 30)), 150)
                except Exception:
                    duration_frames = None

        props = json.dumps({"manifestPath": manifest_rel})
        cmd = [
            "npx", "remotion", "render",
            "src/index.ts",
            composition,
            str(output_path),
            f"--props={props}",
            f"--concurrency={concurrency}",
        ]
        if duration_frames:
            cmd += ["--frames", f"0-{duration_frames - 1}"]

        print(f"[piccolo/renderer] $ {' '.join(cmd)}")
        result = subprocess.run(cmd, cwd=self.remotion_dir)
        if result.returncode != 0:
            sys.exit(f"[piccolo/renderer] Remotion render failed (exit {result.returncode})")
        return output_path

    def studio(self) -> None:
        """Open Remotion Studio for live preview."""
        subprocess.Popen(
            ["npx", "remotion", "studio"],
            cwd=self.remotion_dir,
        )
        print("[piccolo/renderer] Remotion Studio launching → http://localhost:3000")

    def install_deps(self) -> None:
        """Run npm install in the Remotion project."""
        subprocess.run(["npm", "install"], cwd=self.remotion_dir, check=True)
