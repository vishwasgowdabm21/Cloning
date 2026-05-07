#!/usr/bin/env python3
"""
piccolo.analyze — Image Intelligence

Runs every image in a folder through NVIDIA Vision and builds an annotated catalog.
The catalog is a JSON file: [{path, description, entities, mood, tags, relevance}]

Designed for speed: concurrent calls, skip already-analyzed, graceful fallback.
"""

from __future__ import annotations

import base64
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from openai import OpenAI

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_LOCK = threading.Lock()


def _b64(path: Path) -> tuple[str, str]:
    """Return (base64_data, mime_type)."""
    ext = path.suffix.lower()
    mime = "png" if ext == ".png" else "jpeg"
    return base64.b64encode(path.read_bytes()).decode(), mime


def analyze_one(
    client: OpenAI,
    image_path: Path,
    vision_model: str,
    context: str = "",
) -> dict[str, Any]:
    """
    Send one image to the NVIDIA Vision model.
    Returns a dict with: description, entities, mood, tags, usable (bool).
    """
    try:
        b64, mime = _b64(image_path)
    except Exception as exc:
        return {"path": str(image_path), "error": str(exc), "usable": False}

    system = (
        "You are an image analyst for a documentary about Jeffrey Epstein and "
        "the psychology of complicity. Analyze images for editorial use in a "
        "serious video essay. Be precise. Respond ONLY with valid JSON."
    )

    question = f"""Analyze this image for documentary use.

Context: {context or 'Jeffrey Epstein documentary — wealth, power, network, victims, justice, complicity'}

Return JSON with these exact keys:
{{
  "description": "1-2 sentences: what is literally shown",
  "entities": ["names of people, places, or institutions visible or implied"],
  "mood": "one word: dark|ominous|clinical|shocking|sad|powerful|eerie|institutional",
  "tags": ["5-8 keywords for scene matching, e.g. 'crowd', 'courtroom', 'wealth', 'isolation'"],
  "usable": true,
  "visual_quality": "high|medium|low",
  "best_use": "background|cutout|overlay|text_supplement"
}}

If the image is a meme, low-resolution screenshot, or otherwise unusable for a serious documentary, set usable=false.
No markdown. JSON only."""

    try:
        r = client.chat.completions.create(
            model=vision_model,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": question},
                    {"type": "image_url",
                     "image_url": {"url": f"data:image/{mime};base64,{b64}"}},
                ],
            }],
            temperature=0.1,
            max_tokens=400,
        )
        raw = r.choices[0].message.content or ""

        # Strip markdown fences if present
        import re
        fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
        text = fence.group(1) if fence else raw.strip()
        # Find first JSON object
        for match in sorted(re.findall(r"\{[\s\S]*?\}", text), key=len, reverse=True):
            try:
                result = json.loads(match)
                result["path"] = str(image_path)
                result.setdefault("usable", True)
                return result
            except json.JSONDecodeError:
                continue

        return {
            "path": str(image_path),
            "description": raw[:200],
            "entities": [],
            "mood": "unknown",
            "tags": [],
            "usable": True,
            "visual_quality": "medium",
            "best_use": "background",
        }

    except Exception as exc:
        return {
            "path": str(image_path),
            "error": str(exc),
            "usable": False,
            "description": "",
            "entities": [],
            "mood": "unknown",
            "tags": [],
        }


def build_catalog(
    image_dirs: list[Path],
    catalog_path: Path,
    api_key: str,
    vision_model: str = "meta/llama-3.2-90b-vision-instruct",
    base_url: str = "https://integrate.api.nvidia.com/v1",
    context: str = "",
    max_workers: int = 6,
    skip_existing: bool = True,
    limit: int = 0,
) -> list[dict]:
    """
    Analyze all images in image_dirs, write catalog_path, return entries.
    Resumes from existing catalog if skip_existing=True.
    """
    client = OpenAI(base_url=base_url, api_key=api_key)

    # Load existing catalog
    existing: dict[str, dict] = {}
    if catalog_path.exists() and skip_existing:
        try:
            for entry in json.loads(catalog_path.read_text()):
                existing[entry["path"]] = entry
        except Exception:
            pass

    # Collect candidates
    candidates: list[Path] = []
    for d in image_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() in IMAGE_EXTS and p.is_file():
                candidates.append(p)

    if limit > 0:
        candidates = candidates[:limit]

    to_analyze = [p for p in candidates if str(p) not in existing]
    print(f"[analyze] {len(candidates)} total images, "
          f"{len(existing)} already cataloged, "
          f"{len(to_analyze)} to analyze now")

    catalog: list[dict] = list(existing.values())
    done = 0

    def _task(p: Path) -> dict:
        result = analyze_one(client, p, vision_model, context)
        return result

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_task, p): p for p in to_analyze}
        for fut in as_completed(futures):
            result = fut.result()
            with _LOCK:
                catalog.append(result)
                done += 1
                status = "ok" if result.get("usable") else "skip"
                print(f"  [{done}/{len(to_analyze)}] {status}: "
                      f"{Path(result['path']).name[:30]} "
                      f"— {result.get('description', '')[:60]}")

                # Save incrementally every 10 images
                if done % 10 == 0:
                    catalog_path.write_text(json.dumps(catalog, indent=2))

    catalog_path.write_text(json.dumps(catalog, indent=2))
    usable = sum(1 for e in catalog if e.get("usable", True))
    print(f"\n[analyze] Done. {usable} usable / {len(catalog)} total → {catalog_path}")
    return catalog
