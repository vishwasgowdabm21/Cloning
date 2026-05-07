#!/usr/bin/env python3
"""
piccolo.assemble_epstein — Full Epstein Video Pipeline

Reads EVERYTHING that already exists:
  - edit_map.json         (113 hand-curated cue points with exact timestamps)
  - timestamps.json       (2211 word-level timestamps, 938 seconds)
  - 216 research images   (Epstein Deep Scrape)
  - 10 generated images   (AI-generated scene art)
  - image_catalog.json    (NVIDIA Vision annotations, if available)
  - audio                 (938s voiceover)

Builds a ScrapbookDocuEssay manifest and copies everything to Remotion public/.

Run this script directly to assemble the Epstein video:
  .venv/bin/python3 piccolo/assemble_epstein.py
"""

from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

# ─── paths ────────────────────────────────────────────────────────────────────

ROOT            = Path(__file__).parent.parent
EPSTEIN_SRC     = ROOT / "epstein-video" / "src" / "assets"
RESEARCH_OUT    = ROOT / "research-agents" / "output"
REMOTION_DIR    = ROOT / "mobster-video"
REMOTION_PUBLIC = REMOTION_DIR / "public"
CATALOG_PATH    = ROOT / "piccolo-projects" / "epstein" / "image_catalog.json"
QUALITY_PATH    = ROOT / "piccolo-projects" / "epstein" / "quality.json"

# Input files
EDIT_MAP        = EPSTEIN_SRC / "audio" / "edit_map.json"
TIMESTAMPS      = EPSTEIN_SRC / "audio" / "timestamps.json"
AUDIO_SRC       = EPSTEIN_SRC / "audio" / "voiceover.mp3"
RESEARCH_IMAGES = RESEARCH_OUT / "Epstein Deep Scrape" / "images"
GEN_IMAGES      = RESEARCH_OUT / "production" / "assets" / "generated"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


# ─── helpers ─────────────────────────────────────────────────────────────────

def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:40]


def _copy_to_public(src: Path, sub: str) -> str:
    """Copy src into REMOTION_PUBLIC/sub/filename, return relative path."""
    dest_dir = REMOTION_PUBLIC / sub
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if not dest.exists():
        shutil.copy2(src, dest)
    return f"{sub}/{src.name}"


def _load_quality() -> set[str]:
    """Return set of filenames that FAIL quality check — will be excluded from pool."""
    if not QUALITY_PATH.exists():
        return set()
    try:
        data = json.loads(QUALITY_PATH.read_text())
        return {name for name, v in data.items() if v.get("quality") == "fail"}
    except Exception:
        return set()


def _get_caption(ts_data: dict, start_sec: float, end_sec: float, max_chars: int = 110) -> tuple[str, list[dict]]:
    """
    Pull voiceover words spoken during [start_sec, end_sec].
    Returns (full_text, word_list) where word_list = [{w, s, e}, ...].
    """
    word_entries: list[dict] = []
    for seg in ts_data.get("segments", []):
        for w in seg.get("words", []):
            ws = w.get("start", 0)
            we = w.get("end", ws + 0.3)
            if start_sec <= ws < end_sec:
                txt = w.get("text", "").strip()
                if txt:
                    word_entries.append({"w": txt, "s": round(ws, 3), "e": round(we, 3)})
    text = " ".join(e["w"] for e in word_entries).strip()
    text = re.sub(r"\s+([,\.!?])", r"\1", text)
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0].rstrip(",.") + "…"
    return text, word_entries


def _load_catalog() -> dict[str, dict]:
    """Load image_catalog.json keyed by filename stem."""
    if not CATALOG_PATH.exists():
        return {}
    try:
        entries = json.loads(CATALOG_PATH.read_text())
        return {Path(e["path"]).name: e for e in entries if e.get("usable", True)}
    except Exception:
        return {}


def _score_image(entry: dict, keywords: list[str]) -> float:
    """Score a catalog entry against scene keywords."""
    score = 0.0
    text = " ".join([
        entry.get("description", ""),
        " ".join(entry.get("tags", [])),
        " ".join(entry.get("entities", [])),
        entry.get("mood", ""),
    ]).lower()
    for kw in keywords:
        if kw.lower() in text:
            score += 1.5
    if entry.get("visual_quality") == "high":
        score += 0.5
    if entry.get("best_use") == "background":
        score += 0.3
    return score


# ─── main assembly ────────────────────────────────────────────────────────────

def assemble() -> Path:
    """Build the full manifest and copy all assets to Remotion. Returns manifest path."""

    print("[assemble] Loading source data...")

    # Load edit map (113 cue points)
    edit_map: list[dict] = json.loads(EDIT_MAP.read_text())
    print(f"  edit_map: {len(edit_map)} cues")

    # Load word timestamps
    ts_data = json.loads(TIMESTAMPS.read_text())
    total_duration = ts_data["segments"][-1]["end"]  # 938s
    print(f"  audio: {total_duration:.1f}s, {sum(len(s['words']) for s in ts_data['segments'])} words")

    # Load quality filter — exclude blurry/tiny images
    fail_names = _load_quality()
    print(f"  quality filter: {len(fail_names)} images excluded")

    # Collect all research images (skip failures)
    research_imgs = sorted(
        p for p in RESEARCH_IMAGES.rglob("*")
        if p.suffix.lower() in IMAGE_EXTS and p.name not in fail_names
    )
    gen_imgs = sorted(p for p in GEN_IMAGES.glob("*") if p.suffix.lower() in IMAGE_EXTS)
    all_imgs = research_imgs + gen_imgs
    print(f"  images: {len(research_imgs)} research + {len(gen_imgs)} generated = {len(all_imgs)} usable")

    # Load vision catalog (if analyzed already)
    catalog = _load_catalog()
    print(f"  catalog: {len(catalog)} annotated images")

    # Copy audio to Remotion public
    audio_rel = _copy_to_public(AUDIO_SRC, "assets/audio")
    print(f"  audio → {audio_rel}")

    # Copy all images to Remotion public and build a pool
    print("\n[assemble] Copying assets to Remotion public...")
    img_pool: list[dict] = []  # [{rel_path, entry}]
    for p in all_imgs:
        sub = "assets/research" if p.parent == RESEARCH_IMAGES else "assets/generated"
        rel = _copy_to_public(p, sub)
        entry = catalog.get(p.name, {})
        img_pool.append({"rel": rel, "name": p.name, "entry": entry})

    print(f"  {len(img_pool)} images ready in Remotion public")

    # Build keyword index for fast matching
    # Map: tag → list of image pool indices
    tag_index: dict[str, list[int]] = {}
    for i, item in enumerate(img_pool):
        tags = item["entry"].get("tags", [])
        for tag in tags:
            tag_index.setdefault(tag.lower(), []).append(i)

    # Named images for specific generated assets
    NAMED = {
        "cocktail_party_crowd.png":  ["crowd", "party", "gathering", "elites"],
        "milgram_experiment.png":    ["experiment", "authority", "obedience", "psychology"],
        "stat_25_people.png":        ["25", "people", "group"],
        "stat_65_percent.png":       ["65%", "percent", "statistic"],
        "stat_65_to_10.png":         ["10%", "dissent", "resistance"],
        "manhattan_townhouse.png":   ["mansion", "townhouse", "manhattan", "wealth"],
        "empty_dinner_chair.png":    ["dinner", "absence", "victim", "empty"],
        "hannah_arendt_portrait.png": ["arendt", "philosopher", "thinker", "portrait"],
        "banality_of_evil.png":      ["evil", "banality", "ordinary"],
        "thumbnail_200_knew.png":    ["200", "knew", "complicity"],
    }
    named_idx: dict[str, int] = {}
    for i, item in enumerate(img_pool):
        if item["name"] in NAMED:
            named_idx[item["name"]] = i

    # Convert edit_map cues → ScrapbookDocuEssay scenes
    print("\n[assemble] Building scenes from edit_map...")

    scenes: list[dict] = []
    used_imgs: set[int] = set()
    img_cursor = 0  # round-robin cursor for unmatched b-roll

    for idx, cue in enumerate(edit_map):
        start_sec = cue["timestamp_sec"]
        # Duration = distance to next cue (or end of audio)
        next_start = edit_map[idx + 1]["timestamp_sec"] if idx + 1 < len(edit_map) else total_duration
        duration_sec = max(4.0, next_start - start_sec)

        scene_id = f"s{idx+1:03d}-{_slug(str(start_sec))}"
        cue_type = cue.get("type", "Image")
        props = cue.get("props", {})

        # ── TEXT CARD ──────────────────────────────────────────────────────────
        if cue_type == "TextCard":
            text = props.get("text", "")
            subtext = props.get("subtext", "")
            color = props.get("color", "white")
            style = "stat" if any(c.isdigit() for c in text) or "%" in text else "cinematic"
            scenes.append({
                "id": scene_id,
                "startSec": start_sec,
                "durationSec": duration_sec,
                "headline": text,
                "intent": subtext or text,
                "voiceover": "",
                "keywords": [],
                "layers": [],
                "textCard": {
                    "text": text,
                    "subtext": subtext,
                    "style": style,
                    "color": color,
                },
                "caption": {"headline": "", "body": ""},
            })
            continue

        # ── IMAGE / REDDITDOCUMENT / PARALLAX ─────────────────────────────────
        # Figure out which image to use
        chosen_bg_idx: int | None = None
        chosen_fg_idx: int | None = None

        if cue_type == "Image" and "src" in props:
            src_name = props["src"]
            # Handle renamed generated assets
            ALIASES = {
                "manhattan_townhouse_night.png": "manhattan_townhouse.png",
                "hannah_arendt_vintage.png":     "hannah_arendt_portrait.png",
            }
            src_name = ALIASES.get(src_name, src_name)
            # Check named index first, then full pool scan
            if src_name in named_idx:
                chosen_bg_idx = named_idx[src_name]
            else:
                for i, item in enumerate(img_pool):
                    if item["name"] == src_name:
                        chosen_bg_idx = i
                        break

        elif cue_type == "RedditDocument" and "src" in props:
            src_name = props["src"]
            if src_name not in fail_names:
                for i, item in enumerate(img_pool):
                    if item["name"] == src_name:
                        chosen_bg_idx = i
                        break

        elif cue_type == "Parallax" and "bg" in props:
            bg_name = props.get("bg", "")
            fg_name = props.get("fg", props.get("fg1", ""))
            for i, item in enumerate(img_pool):
                if item["name"] == bg_name:
                    chosen_bg_idx = i
                if item["name"] == fg_name:
                    chosen_fg_idx = i

        # Fallback: pick next unused image from pool (round-robin)
        if chosen_bg_idx is None:
            # Try to pick an un-recently-used image
            for _ in range(len(img_pool)):
                img_cursor = (img_cursor + 1) % len(img_pool)
                if img_cursor not in used_imgs or len(used_imgs) > len(img_pool) * 0.8:
                    chosen_bg_idx = img_cursor
                    break
            if chosen_bg_idx is None:
                chosen_bg_idx = img_cursor % len(img_pool)

        used_imgs.add(chosen_bg_idx)

        bg_rel = img_pool[chosen_bg_idx]["rel"]

        # Build motion for background — subtle Ken Burns, no zoom-in start
        bg_layer = {
            "src": bg_rel,
            "kind": "background",
            "z": 0,
            "blendMode": "normal",
            "x": [0, random.randint(-10, 10)],
            "y": [0, random.randint(-6, 6)],
            "scale": [1.0, round(1.0 * random.uniform(1.02, 1.05), 3)],
            "rotation": [0, round(random.uniform(-0.3, 0.3), 2)],
            "opacity": [1, 1],
        }

        layers = [bg_layer]

        # Foreground cutout (parallax)
        if chosen_fg_idx is not None:
            fg_rel = img_pool[chosen_fg_idx]["rel"]
            layers.append({
                "src": fg_rel,
                "kind": "cutout",
                "z": 1,
                "blendMode": "normal",
                "x": [random.randint(-80, 80), random.randint(-50, 50)],
                "y": [random.randint(-40, 60), random.randint(-30, 40)],
                "scale": [0.82, round(0.82 * random.uniform(1.04, 1.12), 3)],
                "rotation": [round(random.uniform(-3, 3), 2), round(random.uniform(-1.5, 1.5), 2)],
                "opacity": [0.95, 1],
            })

        # Caption: pull voiceover words + timing for animated word-by-word display
        caption_text, caption_words = _get_caption(ts_data, start_sec, start_sec + duration_sec)
        entry = img_pool[chosen_bg_idx]["entry"]

        scenes.append({
            "id": scene_id,
            "startSec": start_sec,
            "durationSec": duration_sec,
            "headline": "",
            "intent": "",
            "voiceover": caption_text,
            "keywords": entry.get("tags", []),
            "layers": layers,
            "caption": {
                "headline": "",
                "body": caption_text,
                "words": caption_words,
            },
        })

    print(f"  {len(scenes)} scenes built")
    print(f"  {sum(1 for s in scenes if s.get('textCard'))} text cards")
    print(f"  {sum(1 for s in scenes if not s.get('textCard'))} image scenes")

    # Build manifest
    manifest = {
        "meta": {
            "title": "200 People — The Psychology of Looking Away",
            "fps": 30,
            "width": 1920,
            "height": 1080,
            "theme": "piccolo-scrapbook",
            "totalSec": total_duration,
        },
        "audio": {"src": audio_rel},
        "globalStyle": {
            "background": "#060606",
            "paperOverlay": True,
            "filmGrain": True,
            "vignette": True,
        },
        "scenes": scenes,
    }

    # Write manifest to Remotion
    manifest_dir = REMOTION_PUBLIC / "manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = manifest_dir / "epstein_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))

    # Also write to piccolo-projects for record keeping
    proj_dir = ROOT / "piccolo-projects" / "epstein"
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))

    print(f"\n[assemble] Manifest written → {manifest_path}")
    print(f"  Scenes:  {len(scenes)}")
    print(f"  Duration: {total_duration:.0f}s ({total_duration/60:.1f} min)")

    return manifest_path


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    manifest_path = assemble()
    print(f"\nOpen Remotion Studio and select ScrapbookDocuEssay")
    print(f"Then set manifestPath = 'manifests/epstein_manifest.json'")
    print(f"\nOr render with:")
    print(f"  cd mobster-video && npx remotion render src/index.ts ScrapbookDocuEssay out/epstein.mp4 --props='{{\"manifestPath\":\"manifests/epstein_manifest.json\"}}'")
