#!/usr/bin/env python3
"""
piccolo.quality — Fast image quality analysis using PIL + numpy.

Classifies each image as:
  good       → sharp, sufficient resolution, usable aspect ratio
  borderline → marginal (small, extreme AR, low-ish blur)
  fail       → thumbnail, blurry, or unusable format

No NVIDIA API calls — pure local analysis. Runs on 226 images in ~5s.

Output: piccolo-projects/epstein/quality.json
  {filename: {w, h, mp, blur, ar, quality}}
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image
from scipy.ndimage import convolve

# Laplacian kernel — measures local contrast / sharpness
_LAP = np.array([[0, -1, 0], [-1, 4, -1], [0, -1, 0]], dtype=float)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# Thresholds
MIN_MP       = 0.04    # below this = thumbnail junk
MIN_BLUR     = 60      # below this = genuinely blurry
GOOD_MP      = 0.12    # above this = acceptable size
GOOD_BLUR    = 200     # above this = reasonably sharp
MAX_AR       = 4.5     # extreme banners / strips unusable


def analyze_image(path: Path) -> dict:
    """Return quality metrics for one image."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        img = Image.open(path)
        w, h = img.size

    mp    = w * h / 1_000_000
    ar    = max(w, h) / max(min(w, h), 1)

    # Blur score: Laplacian variance on 256×256 greyscale
    gray  = img.convert("L").resize((256, 256), Image.LANCZOS)
    arr   = np.array(gray, dtype=float)
    lap   = convolve(arr, _LAP)
    blur  = float(lap.var())

    # Classify
    if mp < MIN_MP or blur < MIN_BLUR or ar > MAX_AR:
        quality = "fail"
    elif mp < GOOD_MP or blur < GOOD_BLUR:
        quality = "borderline"
    else:
        quality = "good"

    return {"w": w, "h": h, "mp": round(mp, 4),
            "blur": round(blur, 1), "ar": round(ar, 2),
            "quality": quality}


def build_quality_report(img_dirs: list[Path], output_path: Path) -> dict[str, dict]:
    """
    Analyze all images in img_dirs and save a quality report.
    Generated assets are always marked 'good' — they're hand-crafted.
    Returns the report dict keyed by filename.
    """
    report: dict[str, dict] = {}

    # Load existing to allow incremental updates
    if output_path.exists():
        try:
            report = json.loads(output_path.read_text())
        except Exception:
            report = {}

    all_imgs: list[tuple[Path, bool]] = []
    for d in img_dirs:
        if not d.exists():
            continue
        is_generated = "generated" in str(d)
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() in IMAGE_EXTS:
                all_imgs.append((p, is_generated))

    new = 0
    for p, is_generated in all_imgs:
        if p.name in report:
            continue
        try:
            entry = analyze_image(p)
        except Exception as exc:
            entry = {"w": 0, "h": 0, "mp": 0, "blur": 0, "ar": 0, "quality": "fail",
                     "error": str(exc)}
        # Never fail a hand-crafted generated asset
        if is_generated:
            entry["quality"] = "good"
        report[p.name] = entry
        new += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2))

    counts = {"good": 0, "borderline": 0, "fail": 0}
    for v in report.values():
        counts[v.get("quality", "fail")] += 1

    print(f"[quality] {len(report)} images — "
          f"good={counts['good']}  borderline={counts['borderline']}  fail={counts['fail']}")
    if new:
        print(f"  ({new} newly analyzed)")
    return report


if __name__ == "__main__":
    ROOT = Path(__file__).parent.parent
    DIRS = [
        ROOT / "research-agents" / "output" / "Epstein Deep Scrape" / "images",
        ROOT / "research-agents" / "output" / "production" / "assets" / "generated",
    ]
    OUT = ROOT / "piccolo-projects" / "epstein" / "quality.json"
    report = build_quality_report(DIRS, OUT)
    print(f"\nSaved → {OUT}")
    fail_names = [k for k,v in report.items() if v["quality"] == "fail"]
    print(f"\nFAIL list ({len(fail_names)}):")
    for n in sorted(fail_names):
        v = report[n]
        print(f"  {n:40s} {v['w']}x{v['h']} blur={v['blur']:.0f}")
