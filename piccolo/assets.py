#!/usr/bin/env python3
"""
piccolo.assets — The Factory Floor

Turns scene plans into physical files:
  NVIDIA Flux  → images (background plates, atmosphere)
  rembg        → transparent cutouts (subjects that float in parallax)
  FFmpeg       → frame extraction for QA

The factory works scene-by-scene, producing an asset_map:
  {scene_id: {"bg": Path, "fg": Path|None, "overlay": Path|None}}

This is the physical world that Brain designed on paper.
"""

from __future__ import annotations

import json
import random
import shutil
import time
from pathlib import Path
from typing import Any

import requests


FLUX_ENDPOINT = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell"
IMAGE_EXTS    = {".jpg", ".jpeg", ".png", ".webp"}


# ─── image generation ─────────────────────────────────────────────────────────

def generate_image(
    api_key: str,
    prompt: str,
    output_path: Path,
    width: int = 1920,
    height: int = 1080,
    steps: int = 28,
    seed: int | None = None,
    endpoint: str = FLUX_ENDPOINT,
    retries: int = 3,
) -> Path:
    """Generate one image from a Flux prompt and save it."""
    payload: dict[str, Any] = {
        "prompt": prompt,
        "width": width,
        "height": height,
        "steps": steps,
        "guidance_scale": 4.0,
        "seed": seed if seed is not None else random.randint(0, 9999999),
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)

    for attempt in range(retries):
        try:
            r = requests.post(endpoint, headers=headers, json=payload, timeout=180)
            r.raise_for_status()
        except Exception as exc:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)
            continue

        content_type = r.headers.get("Content-Type", "")
        if content_type.startswith("image/"):
            output_path.write_bytes(r.content)
        else:
            body = r.json()
            image_bytes = _decode_image_body(body)
            output_path.write_bytes(image_bytes)

        return output_path

    raise RuntimeError("generate_image: exhausted retries")


def _decode_image_body(body: Any) -> bytes:
    import base64
    if isinstance(body, str):
        return base64.b64decode(body)
    if isinstance(body, dict):
        for key in ("image", "image_base64", "b64_json", "artifacts"):
            val = body.get(key)
            if isinstance(val, str):
                return base64.b64decode(val)
            if isinstance(val, list) and val:
                first = val[0]
                if isinstance(first, str):
                    return base64.b64decode(first)
                if isinstance(first, dict):
                    for nk in ("base64", "b64_json", "image"):
                        if isinstance(first.get(nk), str):
                            return base64.b64decode(first[nk])
        if isinstance(body.get("data"), list) and body["data"]:
            first = body["data"][0]
            if isinstance(first, dict):
                for nk in ("b64_json", "image_base64"):
                    if isinstance(first.get(nk), str):
                        return base64.b64decode(first[nk])
    raise ValueError("Cannot decode image from API response")


# ─── background removal ───────────────────────────────────────────────────────

def remove_background(input_path: Path, output_path: Path) -> Path:
    """Strip background from one image using rembg. Returns path to PNG cutout."""
    try:
        from rembg import remove  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "rembg is required. Install: pip install \"rembg[cpu]\""
        ) from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = input_path.read_bytes()
    out = remove(data)
    output_path.write_bytes(out)
    return output_path


# ─── asset map builder ────────────────────────────────────────────────────────

class AssetFactory:
    """
    Produces an asset_map from an enriched scene plan.

    For each scene:
      - "image"     → generate 1 image → use as background
      - "parallax"  → generate bg image + fg image → remove fg background
      - "text_card" → no generation needed (renders from text)
      - "stat"      → no generation needed (renders from text)

    Existing assets in `existing_dirs` are pooled for overlay layers.
    """

    def __init__(
        self,
        api_key: str,
        output_dir: Path,
        existing_dirs: list[Path] | None = None,
        endpoint: str = FLUX_ENDPOINT,
        img_width: int = 1920,
        img_height: int = 1080,
        steps: int = 28,
    ):
        self.api_key      = api_key
        self.output_dir   = output_dir
        self.endpoint     = endpoint
        self.w            = img_width
        self.h            = img_height
        self.steps        = steps
        self.existing_dirs = existing_dirs or []
        output_dir.mkdir(parents=True, exist_ok=True)

    def _pool(self) -> list[Path]:
        """Collect all existing images for use as overlays / fallbacks."""
        found: list[Path] = []
        for d in self.existing_dirs:
            if d.exists():
                found.extend(p for p in d.rglob("*") if p.suffix.lower() in IMAGE_EXTS)
        return found

    def build(self, scenes: list[dict], skip_existing: bool = True) -> dict[str, dict]:
        """
        Generate all assets for a scene plan.
        Returns asset_map: {scene_id: {bg, fg, overlay, kind}}
        """
        pool = self._pool()
        asset_map: dict[str, dict] = {}

        for scene in scenes:
            sid = scene["id"]
            vtype = scene.get("visual_type", "image")

            if vtype in ("text_card", "stat"):
                # Text-only scenes — no image generation
                asset_map[sid] = {"kind": vtype}
                continue

            bg_path = self.output_dir / f"{sid}_bg.png"
            fg_path = self.output_dir / f"{sid}_fg.png"
            cut_path = self.output_dir / f"{sid}_cutout.png"

            # ── background ──
            if not (skip_existing and bg_path.exists()):
                bg_prompt = scene.get("bg_prompt") or scene.get("flux_prompt", "")
                if not bg_prompt:
                    bg_prompt = (
                        f"Cinematic wide shot: {scene['headline']}. "
                        f"Documentary style, dramatic lighting, 4K."
                    )
                print(f"  [gen] {sid} bg: {bg_prompt[:80]}...")
                try:
                    generate_image(
                        self.api_key, bg_prompt, bg_path,
                        self.w, self.h, self.steps, endpoint=self.endpoint,
                    )
                except Exception as exc:
                    print(f"  [gen] WARN: {sid} bg failed ({exc}). Using pool fallback.")
                    if pool:
                        shutil.copy2(random.choice(pool), bg_path)

            # ── foreground cutout (parallax only) ──
            fg_out = None
            if vtype == "parallax":
                fg_prompt = scene.get("fg_prompt", "")
                if fg_prompt and not (skip_existing and fg_path.exists()):
                    print(f"  [gen] {sid} fg: {fg_prompt[:80]}...")
                    try:
                        generate_image(
                            self.api_key, fg_prompt, fg_path,
                            min(self.w, 1024), min(self.h, 1024),
                            self.steps, endpoint=self.endpoint,
                        )
                    except Exception as exc:
                        print(f"  [gen] WARN: {sid} fg failed ({exc}).")
                        fg_path = None

                if fg_path and fg_path.exists() and not (skip_existing and cut_path.exists()):
                    print(f"  [cut] {sid}: removing background...")
                    try:
                        remove_background(fg_path, cut_path)
                        fg_out = cut_path
                    except Exception as exc:
                        print(f"  [cut] WARN: rembg failed ({exc}). Using raw fg.")
                        fg_out = fg_path if fg_path.exists() else None
                elif cut_path.exists():
                    fg_out = cut_path

            # ── overlay (random from pool) ──
            overlay_out = random.choice(pool) if pool else None

            asset_map[sid] = {
                "kind": vtype,
                "bg": bg_path if bg_path.exists() else None,
                "fg": fg_out,
                "overlay": overlay_out,
            }

        return asset_map
