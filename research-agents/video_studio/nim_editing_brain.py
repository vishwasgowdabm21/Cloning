#!/usr/bin/env python3
"""
NVIDIA NIM Editing Brain

Builds documentary/video-essay edit manifests from script + assets,
and reviews rendered video frames with a vision model for fast iteration.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

try:
    from openai import OpenAI
except ImportError as exc:  # pragma: no cover - runtime dependency
    raise SystemExit("openai package is required. Install with: pip install openai") from exc

try:
    from PIL import Image
except ImportError:  # optional
    Image = None


DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_LLM_MODEL = "meta/llama-3.3-70b-instruct"
DEFAULT_VISION_MODEL = "meta/llama-3.2-90b-vision-instruct"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
STYLE_PACK_LIBRARY = {
    "editorial-documentary": {
        "motionPreset": "documentary-push",
        "captionStyle": "editorial-word-by-word",
        "fontPair": "documentary-sans",
        "textureHint": "grain-matte",
        "transitionHint": "soft-fade",
    },
    "hybrid-social-explainer": {
        "motionPreset": "parallax-glide",
        "captionStyle": "chunked-explainer",
        "fontPair": "hybrid-sans",
        "textureHint": "xerox-paper",
        "transitionHint": "match-cut",
    },
    "bold-motion-explainer": {
        "motionPreset": "urgent-cut",
        "captionStyle": "chunked-explainer",
        "fontPair": "social-condensed",
        "textureHint": "film-grain-gold",
        "transitionHint": "hard-cut",
    },
}
STYLE_PACK_ALIASES = {
    "documentary": "editorial-documentary",
    "editorial": "editorial-documentary",
    "social": "hybrid-social-explainer",
    "hybrid": "hybrid-social-explainer",
    "bold": "bold-motion-explainer",
    "explainer": "bold-motion-explainer",
}
DEFAULT_STYLE_PACK = "editorial-documentary"
ALLOWED_NARRATIVE_ROLES = {"hook", "proof", "concept", "escalation", "reflection", "payoff"}
ALLOWED_ENERGY_LEVELS = {"low", "medium", "high"}
ALLOWED_EVIDENCE_MODES = {"atmosphere", "archive", "document", "stats", "character", "quote"}
ALLOWED_CONFIDENCE_LEVELS = {"low", "medium", "high"}
ALLOWED_MOTION_PRESETS = {"documentary-push", "slow-drift", "parallax-glide", "urgent-cut"}
ALLOWED_CAPTION_STYLES = {"editorial-word-by-word", "chunked-explainer", "restrained-lower-third"}
ALLOWED_FONT_PAIRS = {"documentary-sans", "editorial-serif", "hybrid-sans", "social-condensed"}
ALLOWED_TEXTURE_HINTS = {"grain-matte", "museum-paper", "xerox-paper", "film-grain-gold"}
ALLOWED_TRANSITION_HINTS = {"soft-fade", "match-cut", "hard-cut", "glide"}


@dataclass
class AssetItem:
    source_path: Path
    rel_public_path: str
    width: int | None = None
    height: int | None = None
    caption: str = ""
    mood: str = ""
    tags: list[str] | None = None
    best_use: str = "background"
    text_density: str = "low"
    clutter: str = "low"
    human_presence: str = "unknown"
    documentary_score: int = 60
    evidence_value: str = "low"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _estimate_duration_sec(script_text: str, wpm: int = 145) -> int:
    words = len(script_text.split())
    if words == 0:
        return 60
    minutes = max(words / max(wpm, 80), 0.3)
    return int(round(minutes * 60))


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    # Strip markdown code fences if present.
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)

    # Try direct parse first.
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # Fallback: attempt to find largest JSON object in text.
    candidates = re.findall(r"\{[\s\S]*\}", text)
    for candidate in sorted(candidates, key=len, reverse=True):
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue

    raise ValueError("Model did not return valid JSON object.")


def _slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return s[:64] or "scene"


def _clean_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]{4,}", text.lower())


def _normalize_choice(value: Any, allowed: set[str], fallback: str) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return fallback
    raw = STYLE_PACK_ALIASES.get(raw, raw)
    return raw if raw in allowed else fallback


def _safe_int(value: Any, fallback: int) -> int:
    try:
        return int(value)
    except Exception:
        return fallback


def _trim_list(values: Any, limit: int = 10) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    for value in values[:limit]:
        text = str(value).strip()
        if text:
            cleaned.append(text)
    return cleaned


class NimEditingBrain:
    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        llm_model: str = DEFAULT_LLM_MODEL,
        vision_model: str = DEFAULT_VISION_MODEL,
        request_timeout_sec: int = 90,
    ) -> None:
        if not api_key:
            raise ValueError("NVIDIA_API_KEY is required")
        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self.llm_model = llm_model
        self.vision_model = vision_model
        self.request_timeout_sec = request_timeout_sec

    def _chat(self, prompt: str, system: str | None = None, max_tokens: int = 3000) -> str:
        msgs: list[dict[str, Any]] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": prompt})
        response = self.client.chat.completions.create(
            model=self.llm_model,
            messages=msgs,
            temperature=0.4,
            max_tokens=max_tokens,
            timeout=self.request_timeout_sec,
        )
        return response.choices[0].message.content or ""

    def _vision(self, image_path: Path, prompt: str) -> str:
        ext = image_path.suffix.lower()
        mime = "png" if ext == ".png" else "jpeg"
        with image_path.open("rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")

        response = self.client.chat.completions.create(
            model=self.vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/{mime};base64,{b64}"},
                        },
                    ],
                }
            ],
            temperature=0.2,
            max_tokens=800,
            timeout=self.request_timeout_sec,
        )
        return response.choices[0].message.content or ""

    def _asset_vision_metadata(self, image_path: Path) -> dict[str, Any]:
        raw = self._vision(
            image_path,
            "Analyze this image for documentary editing. Return JSON only with keys: "
            "caption, mood, tags, best_use, text_density, clutter, human_presence, documentary_score, evidence_value. "
            "Use short values. best_use must be one of background, cutout, overlay, text_supplement. "
            "evidence_value must be low, medium, or high.",
        )
        try:
            return _extract_json_object(raw)
        except Exception:
            parts = raw.split("|")
            return {
                "caption": parts[0].strip()[:220],
                "mood": parts[1].strip()[:80] if len(parts) > 1 else "",
                "tags": [],
                "best_use": "background",
                "text_density": "low",
                "clutter": "low",
                "human_presence": "unknown",
                "documentary_score": 60,
                "evidence_value": "low",
            }

    def _fallback_scene_plan(
        self,
        script_text: str,
        max_scenes: int,
        target_seconds: int,
    ) -> list[dict[str, Any]]:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", script_text) if b.strip()]
        if not blocks:
            blocks = [script_text[:1200] or "Opening montage"]

        blocks = blocks[:max_scenes]
        per_scene = max(4, int(target_seconds / max(len(blocks), 1)))
        scenes: list[dict[str, Any]] = []
        cursor = 0
        for i, block in enumerate(blocks, start=1):
            line = block.splitlines()[0][:120]
            scenes.append(
                {
                    "id": f"scene-{i:02d}-{_slug(line)}",
                    "startSec": cursor,
                    "durationSec": per_scene,
                    "headline": line,
                    "intent": "progress narrative",
                    "voiceover": block[:600],
                    "keywords": re.findall(r"[A-Za-z]{5,}", block.lower())[:8],
                    "recommendedLayerKinds": ["background", "cutout", "overlay"],
                    "narrativeRole": (
                        "hook"
                        if i == 1
                        else "payoff"
                        if i == len(blocks)
                        else "reflection"
                        if i >= max(len(blocks) - 1, 1)
                        else "proof"
                    ),
                    "energyLevel": "medium",
                    "evidenceMode": "atmosphere",
                    "styleConfidence": "medium",
                    "stylePack": DEFAULT_STYLE_PACK,
                }
            )
            cursor += per_scene
        return scenes

    def _build_scene_plan(
        self,
        title: str,
        script_text: str,
        target_seconds: int,
        max_scenes: int,
    ) -> list[dict[str, Any]]:
        system = (
            "You are a senior documentary editor. Produce pacing-conscious scene plans "
            "for fast-cut but coherent visual storytelling in the style of premium video essays."
        )
        prompt = f"""
Create an edit plan as strict JSON only.

Title: {title}
Target duration seconds: {target_seconds}
Maximum scenes: {max_scenes}

SCRIPT:
{script_text[:22000]}

Return exactly:
{{
  "scenes": [
    {{
      "id": "scene-01",
      "startSec": 0,
      "durationSec": 8,
      "headline": "...",
      "intent": "...",
      "voiceover": "short excerpt from script for this scene",
      "keywords": ["...", "..."],
      "recommendedLayerKinds": ["background", "cutout", "overlay"],
      "narrativeRole": "hook|proof|concept|escalation|reflection|payoff",
      "energyLevel": "low|medium|high",
      "evidenceMode": "atmosphere|archive|document|stats|character|quote",
      "styleConfidence": "low|medium|high",
      "stylePack": "editorial-documentary|hybrid-social-explainer|bold-motion-explainer"
    }}
  ]
}}

Rules:
- startSec must be ascending and contiguous.
- durationSec between 4 and 14.
- Cover the full narrative arc (hook -> development -> climax -> payoff).
- Keep voiceover excerpts concise and readable.
- Choose style packs only from the allowed set.
- Use `editorial-documentary` unless the scene strongly benefits from a more kinetic explainer treatment.
- No markdown. JSON only.
""".strip()

        try:
            raw = self._chat(prompt=prompt, system=system, max_tokens=3500)
            parsed = _extract_json_object(raw)
            scenes = parsed.get("scenes", [])
        except Exception:
            return self._fallback_scene_plan(script_text, max_scenes, target_seconds)

        if not isinstance(scenes, list) or not scenes:
            return self._fallback_scene_plan(script_text, max_scenes, target_seconds)

        normalized: list[dict[str, Any]] = []
        cursor = 0
        for i, scene in enumerate(scenes[:max_scenes], start=1):
            if not isinstance(scene, dict):
                continue
            duration = int(scene.get("durationSec", 7))
            duration = min(max(duration, 4), 14)
            headline = str(scene.get("headline", f"Scene {i}"))[:140]
            voiceover = str(scene.get("voiceover", "")).strip()[:900]
            keywords = scene.get("keywords")
            if not isinstance(keywords, list):
                keywords = []
            keywords = [str(k).lower()[:40] for k in keywords[:10]]
            layer_kinds = scene.get("recommendedLayerKinds")
            if not isinstance(layer_kinds, list) or not layer_kinds:
                layer_kinds = ["background", "cutout", "overlay"]

            normalized.append(
                {
                    "id": str(scene.get("id") or f"scene-{i:02d}-{_slug(headline)}"),
                    "startSec": cursor,
                    "durationSec": duration,
                    "headline": headline,
                    "intent": str(scene.get("intent", "progress narrative"))[:180],
                    "voiceover": voiceover,
                    "keywords": keywords,
                    "recommendedLayerKinds": [str(x) for x in layer_kinds[:4]],
                    "narrativeRole": _normalize_choice(
                        scene.get("narrativeRole"),
                        ALLOWED_NARRATIVE_ROLES,
                        "proof",
                    ),
                    "energyLevel": _normalize_choice(
                        scene.get("energyLevel"),
                        ALLOWED_ENERGY_LEVELS,
                        "medium",
                    ),
                    "evidenceMode": _normalize_choice(
                        scene.get("evidenceMode"),
                        ALLOWED_EVIDENCE_MODES,
                        "atmosphere",
                    ),
                    "styleConfidence": _normalize_choice(
                        scene.get("styleConfidence"),
                        ALLOWED_CONFIDENCE_LEVELS,
                        "medium",
                    ),
                    "stylePack": _normalize_choice(
                        scene.get("stylePack"),
                        set(STYLE_PACK_LIBRARY.keys()),
                        DEFAULT_STYLE_PACK,
                    ),
                }
            )
            cursor += duration

        if not normalized:
            return self._fallback_scene_plan(script_text, max_scenes, target_seconds)
        return normalized

    def _publicize_asset(self, asset_path: Path, public_dir: Path) -> tuple[Path, str]:
        public_dir = public_dir.resolve()
        asset_path = asset_path.resolve()
        if str(asset_path).startswith(str(public_dir)):
            rel = asset_path.relative_to(public_dir).as_posix()
            return asset_path, rel

        imported_dir = public_dir / "imported"
        imported_dir.mkdir(parents=True, exist_ok=True)
        target = imported_dir / asset_path.name
        if not target.exists():
            shutil.copy2(asset_path, target)
        return target, target.relative_to(public_dir).as_posix()

    def _gather_assets(
        self,
        asset_dirs: list[Path],
        public_dir: Path,
        annotate_with_vision: bool,
        annotate_limit: int,
    ) -> list[AssetItem]:
        seen: set[str] = set()
        assets: list[AssetItem] = []

        candidates: list[Path] = []
        for directory in asset_dirs:
            if not directory.exists():
                continue
            for p in directory.rglob("*"):
                if p.suffix.lower() in IMAGE_EXTS and p.is_file():
                    candidates.append(p)

        random.shuffle(candidates)
        candidates = candidates[:250]

        for idx, source in enumerate(candidates):
            resolved, rel_public = self._publicize_asset(source, public_dir)
            key = rel_public.lower()
            if key in seen:
                continue
            seen.add(key)

            width = None
            height = None
            if Image is not None:
                try:
                    with Image.open(resolved) as img:
                        width, height = img.size
                except Exception:
                    width = None
                    height = None

            caption = ""
            mood = ""
            tags: list[str] = []
            best_use = "background"
            text_density = "low"
            clutter = "low"
            human_presence = "unknown"
            documentary_score = 60
            evidence_value = "low"
            if annotate_with_vision and idx < annotate_limit:
                try:
                    meta = self._asset_vision_metadata(resolved)
                    caption = str(meta.get("caption", "")).strip()[:220]
                    mood = str(meta.get("mood", "")).strip()[:80]
                    raw_tags = meta.get("tags", [])
                    if isinstance(raw_tags, list):
                        tags = [str(tag).lower()[:32] for tag in raw_tags[:10]]
                    best_use = str(meta.get("best_use", "background")).strip() or "background"
                    text_density = str(meta.get("text_density", "low")).strip() or "low"
                    clutter = str(meta.get("clutter", "low")).strip() or "low"
                    human_presence = str(meta.get("human_presence", "unknown")).strip() or "unknown"
                    documentary_score = _safe_int(meta.get("documentary_score", 60), 60)
                    evidence_value = _normalize_choice(
                        meta.get("evidence_value"),
                        {"low", "medium", "high"},
                        "low",
                    )
                except Exception:
                    caption = ""
                    mood = ""
                    tags = []
                    best_use = "background"
                    text_density = "low"
                    clutter = "low"
                    human_presence = "unknown"
                    documentary_score = 60
                    evidence_value = "low"

            assets.append(
                AssetItem(
                    source_path=resolved,
                    rel_public_path=rel_public,
                    width=width,
                    height=height,
                    caption=caption,
                    mood=mood,
                    tags=tags,
                    best_use=best_use,
                    text_density=text_density,
                    clutter=clutter,
                    human_presence=human_presence,
                    documentary_score=documentary_score,
                    evidence_value=evidence_value,
                )
            )

        return assets

    def _asset_category(self, asset: AssetItem) -> str:
        text = f"{asset.rel_public_path} {' '.join(asset.tags or [])} {asset.caption}".lower()
        if asset.evidence_value == "high" or any(token in text for token in ("document", "record", "file", "log", "email", "court")):
            return "document"
        if asset.human_presence == "group" or any(token in text for token in ("crowd", "party", "group", "guests")):
            return "crowd"
        if asset.human_presence == "single" or any(token in text for token in ("portrait", "face", "person")):
            return "portrait"
        if any(token in text for token in ("building", "house", "townhouse", "room", "island", "interior")):
            return "location"
        return asset.best_use or "general"

    def _infer_scene_design(
        self,
        scene: dict[str, Any],
        *,
        enabled_style_packs: list[str],
        default_show_style: str,
        caption_strategy: str,
    ) -> dict[str, str]:
        enabled = [pack for pack in enabled_style_packs if pack in STYLE_PACK_LIBRARY]
        if not enabled:
            enabled = list(STYLE_PACK_LIBRARY.keys())

        default_style = _normalize_choice(default_show_style, set(STYLE_PACK_LIBRARY.keys()), DEFAULT_STYLE_PACK)
        scene_text = (
            f"{scene.get('headline', '')} {scene.get('intent', '')} {scene.get('voiceover', '')} "
            f"{' '.join(scene.get('keywords', []))}"
        ).lower()
        narrative_role = _normalize_choice(scene.get("narrativeRole"), ALLOWED_NARRATIVE_ROLES, "proof")
        energy_level = _normalize_choice(scene.get("energyLevel"), ALLOWED_ENERGY_LEVELS, "medium")
        evidence_mode = _normalize_choice(scene.get("evidenceMode"), ALLOWED_EVIDENCE_MODES, "atmosphere")
        style_confidence = _normalize_choice(scene.get("styleConfidence"), ALLOWED_CONFIDENCE_LEVELS, "medium")
        preferred_style = _normalize_choice(
            scene.get("stylePack"),
            set(STYLE_PACK_LIBRARY.keys()),
            default_style,
        )

        if preferred_style not in enabled or style_confidence == "low":
            if evidence_mode in {"archive", "document", "quote"} or narrative_role in {"reflection", "payoff"}:
                preferred_style = "editorial-documentary"
            elif energy_level == "high" and evidence_mode in {"stats", "concept"}:
                preferred_style = "bold-motion-explainer"
            elif energy_level == "high" or any(token in scene_text for token in ("why", "how", "explain", "system", "mechanism")):
                preferred_style = "hybrid-social-explainer"
            else:
                preferred_style = default_style
            if preferred_style not in enabled:
                preferred_style = enabled[0]

        design = dict(STYLE_PACK_LIBRARY[preferred_style])

        if caption_strategy and caption_strategy != "auto":
            design["captionStyle"] = _normalize_choice(
                caption_strategy,
                ALLOWED_CAPTION_STYLES,
                design["captionStyle"],
            )
        elif evidence_mode in {"archive", "quote"}:
            design["captionStyle"] = "restrained-lower-third"
        elif preferred_style != "editorial-documentary" and energy_level == "high":
            design["captionStyle"] = "chunked-explainer"
        else:
            design["captionStyle"] = "editorial-word-by-word"

        if evidence_mode in {"quote", "reflection"}:
            design["fontPair"] = "editorial-serif"
        elif preferred_style == "bold-motion-explainer":
            design["fontPair"] = "social-condensed"
        elif preferred_style == "hybrid-social-explainer":
            design["fontPair"] = "hybrid-sans"

        if evidence_mode in {"document", "archive"}:
            design["textureHint"] = "xerox-paper"
        elif evidence_mode == "quote":
            design["textureHint"] = "museum-paper"

        if energy_level == "high":
            design["transitionHint"] = "hard-cut" if preferred_style == "bold-motion-explainer" else "match-cut"
        elif narrative_role in {"reflection", "payoff"}:
            design["transitionHint"] = "soft-fade"

        design["stylePack"] = preferred_style
        return design

    def _score_asset_for_scene(
        self,
        scene: dict[str, Any],
        asset: AssetItem,
        design: dict[str, str],
        *,
        recent_sources: list[str],
        recent_categories: list[str],
        asset_diversity_threshold: float,
    ) -> float:
        score = 0.0
        name = asset.rel_public_path.lower()
        caption = asset.caption.lower()
        tags = " ".join(asset.tags or [])
        scene_text = (
            f"{scene.get('headline', '')} {scene.get('intent', '')} {scene.get('voiceover', '')} "
            f"{' '.join(scene.get('keywords', []))}"
        ).lower()
        recommended = [str(kind).lower() for kind in scene.get("recommendedLayerKinds", [])]
        scene_tokens = _clean_tokens(scene_text)
        category = self._asset_category(asset)

        for token in scene_tokens:
            if token in name:
                score += 1.3
            if token in caption:
                score += 1.0
            if token in tags:
                score += 1.4

        if asset.mood and asset.mood.lower() in scene_text:
            score += 0.7

        if asset.best_use in recommended:
            score += 1.6
        elif asset.best_use == "text_supplement" and any(token in scene_text for token in ("document", "file", "email", "evidence", "record")):
            score += 1.2

        if design.get("stylePack") == "editorial-documentary" and asset.evidence_value in {"medium", "high"}:
            score += 0.8
        if design.get("stylePack") == "bold-motion-explainer" and asset.human_presence in {"single", "group"}:
            score += 0.5

        score += min(max(asset.documentary_score, 0), 100) / 50.0
        if asset.evidence_value == "high":
            score += 0.9
        elif asset.evidence_value == "medium":
            score += 0.4

        # Prefer high-resolution plates for backgrounds.
        if asset.width and asset.height:
            mp = (asset.width * asset.height) / 1_000_000
            score += min(mp * 0.2, 1.0)

        # Small nudge for cutout-like files.
        if "cutout" in name or "transparent" in name or name.endswith(".png"):
            score += 0.4

        if asset.text_density == "high" and "background" in recommended:
            score -= 0.8
        if asset.clutter == "high":
            score -= 0.6
        if asset.human_presence in {"single", "group"} and any(token in scene_text for token in ("people", "party", "crowd", "guest", "victim", "network")):
            score += 0.7
        if any(token in name or token in caption for token in ("meme", "thumbnail", "watermark", "screenshot", "tweet")):
            score -= 2.0
        if asset.rel_public_path in recent_sources:
            score -= 1.5 + asset_diversity_threshold
        score -= recent_categories.count(category) * asset_diversity_threshold

        return score

    def _layer_for_asset(self, asset: AssetItem, kind: str, z: int, style: dict[str, str]) -> dict[str, Any]:
        motion = style.get("motionPreset", "documentary-push")
        if kind == "background":
            if motion == "urgent-cut":
                x = [0, random.randint(-40, 40)]
                y = [0, random.randint(-28, 28)]
                scale = [1.0, round(random.uniform(1.08, 1.18), 3)]
                rotation = [0, round(random.uniform(-1.8, 1.8), 3)]
            elif motion == "slow-drift":
                x = [0, random.randint(-12, 12)]
                y = [0, random.randint(-10, 10)]
                scale = [1.02, round(random.uniform(1.04, 1.08), 3)]
                rotation = [0, round(random.uniform(-0.6, 0.6), 3)]
            else:
                x = [0, random.randint(-20, 20)]
                y = [0, random.randint(-16, 16)]
                scale = [1.0, round(random.uniform(1.05, 1.12), 3)]
                rotation = [0, round(random.uniform(-1.2, 1.2), 3)]
            return {
                "src": asset.rel_public_path,
                "kind": "background",
                "z": z,
                "blendMode": "normal",
                "x": x,
                "y": y,
                "scale": scale,
                "rotation": rotation,
                "opacity": [1, 1],
            }

        if kind == "cutout":
            if motion == "slow-drift":
                x = [random.randint(-60, 60), random.randint(-40, 40)]
                y = [random.randint(-30, 30), random.randint(-20, 20)]
                scale = [round(random.uniform(0.86, 0.98), 3), round(random.uniform(0.9, 1.02), 3)]
                rotation = [round(random.uniform(-1.5, 1.5), 3), round(random.uniform(-1.0, 1.0), 3)]
            else:
                x = [random.randint(-140, 120), random.randint(-90, 90)]
                y = [random.randint(-60, 90), random.randint(-50, 70)]
                scale = [round(random.uniform(0.78, 0.96), 3), round(random.uniform(0.84, 1.04), 3)]
                rotation = [round(random.uniform(-3.5, 3.5), 3), round(random.uniform(-2, 2), 3)]
            return {
                "src": asset.rel_public_path,
                "kind": "cutout",
                "z": z,
                "blendMode": "normal",
                "x": x,
                "y": y,
                "scale": scale,
                "rotation": rotation,
                "opacity": [0.95, 1],
            }

        return {
            "src": asset.rel_public_path,
            "kind": "overlay",
            "z": z,
            "blendMode": "screen" if motion == "urgent-cut" else "multiply",
            "x": [0, 0],
            "y": [0, 0],
            "scale": [1, 1],
            "rotation": [0, 0],
            "opacity": [0.24, 0.24] if motion == "urgent-cut" else [0.18, 0.18],
        }

    def _pick_layer_asset(
        self,
        ranked: list[tuple[AssetItem, float]],
        used_sources: set[str],
        preferred_kinds: tuple[str, ...],
        *,
        avoid_categories: set[str] | None = None,
    ) -> tuple[AssetItem, float]:
        blocked_categories = avoid_categories or set()
        for asset, score in ranked:
            if asset.rel_public_path in used_sources:
                continue
            if self._asset_category(asset) in blocked_categories:
                continue
            if asset.best_use in preferred_kinds:
                used_sources.add(asset.rel_public_path)
                return asset, score
        for asset, score in ranked:
            if asset.rel_public_path in used_sources:
                continue
            if self._asset_category(asset) in blocked_categories:
                continue
            used_sources.add(asset.rel_public_path)
            return asset, score
        asset, score = ranked[0]
        return asset, score

    def _maybe_build_text_card(self, scene: dict[str, Any], design: dict[str, str]) -> dict[str, Any] | None:
        headline = str(scene.get("headline", "")).strip()
        evidence_mode = scene.get("evidenceMode", "atmosphere")
        narrative_role = scene.get("narrativeRole", "proof")
        style_confidence = scene.get("styleConfidence", "medium")

        if not headline:
            return None

        if evidence_mode == "stats" or re.search(r"\b\d+[%xX→\-]?\d*\b", headline):
            return {
                "text": headline,
                "subtext": scene.get("intent", ""),
                "style": "stat",
                "color": "gold" if design.get("stylePack") != "bold-motion-explainer" else "red",
            }

        if evidence_mode == "quote" or headline.startswith(("\"", "'")):
            return {
                "text": headline.strip("\"'"),
                "subtext": scene.get("intent", ""),
                "style": "quote",
                "color": "white",
            }

        if narrative_role in {"hook", "payoff"} and style_confidence == "high" and len(headline.split()) <= 7:
            return {
                "text": headline,
                "subtext": scene.get("intent", ""),
                "style": "cinematic",
                "color": "white",
            }

        return None

    def _build_manifest(
        self,
        title: str,
        scenes: list[dict[str, Any]],
        assets: list[AssetItem],
        audio_rel_path: str,
        *,
        enabled_style_packs: list[str],
        default_show_style: str,
        caption_strategy: str,
        asset_diversity_threshold: float,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if not assets:
            raise ValueError("No assets found. Provide at least one image in assets directory.")

        manifest_scenes: list[dict[str, Any]] = []
        scene_debug: list[dict[str, Any]] = []
        recent_sources: list[str] = []
        recent_categories: list[str] = []
        for idx, scene in enumerate(scenes, start=1):
            design = self._infer_scene_design(
                scene,
                enabled_style_packs=enabled_style_packs,
                default_show_style=default_show_style,
                caption_strategy=caption_strategy,
            )
            ranked = sorted(
                (
                    (
                        asset,
                        self._score_asset_for_scene(
                            scene,
                            asset,
                            design,
                            recent_sources=recent_sources,
                            recent_categories=recent_categories,
                            asset_diversity_threshold=asset_diversity_threshold,
                        ),
                    )
                    for asset in assets
                ),
                key=lambda item: item[1],
                reverse=True,
            )

            used_sources: set[str] = set()
            bg, bg_score = self._pick_layer_asset(ranked, used_sources, ("background",))
            bg_category = self._asset_category(bg)
            cutout, cutout_score = self._pick_layer_asset(
                ranked,
                used_sources,
                ("cutout",),
                avoid_categories={bg_category},
            )
            overlay, overlay_score = self._pick_layer_asset(
                ranked,
                used_sources,
                ("overlay", "text_supplement"),
                avoid_categories={bg_category, self._asset_category(cutout)},
            )

            design = {
                **design,
                "backgroundClutter": bg.clutter,
                "backgroundTextDensity": bg.text_density,
                "backgroundEvidenceValue": bg.evidence_value,
            }
            caption_text = str(scene.get("voiceover", "") or scene.get("intent", "")).strip()
            if design.get("captionStyle") == "chunked-explainer":
                caption_text = re.sub(r"\s+", " ", caption_text)

            layers = [
                self._layer_for_asset(bg, "background", 0, design),
                self._layer_for_asset(cutout, "cutout", 1, design),
                self._layer_for_asset(overlay, "overlay", 2, design),
            ]
            text_card = self._maybe_build_text_card(scene, design)

            manifest_scenes.append(
                {
                    "id": scene.get("id", f"scene-{idx:02d}"),
                    "startSec": int(scene["startSec"]),
                    "durationSec": int(scene["durationSec"]),
                    "headline": scene.get("headline", ""),
                    "intent": scene.get("intent", ""),
                    "voiceover": scene.get("voiceover", ""),
                    "keywords": scene.get("keywords", []),
                    "narrativeRole": scene.get("narrativeRole", "proof"),
                    "energyLevel": scene.get("energyLevel", "medium"),
                    "evidenceMode": scene.get("evidenceMode", "atmosphere"),
                    "styleConfidence": scene.get("styleConfidence", "medium"),
                    "layers": layers,
                    "design": design,
                    **({"textCard": text_card} if text_card else {}),
                    "caption": {
                        "headline": scene.get("headline", ""),
                        "body": caption_text,
                    },
                }
            )
            scene_debug.append(
                {
                    "scene_id": scene.get("id", f"scene-{idx:02d}"),
                    "style_pack": design.get("stylePack"),
                    "caption_style": design.get("captionStyle"),
                    "background": {"src": bg.rel_public_path, "score": round(bg_score, 3), "category": self._asset_category(bg)},
                    "cutout": {"src": cutout.rel_public_path, "score": round(cutout_score, 3), "category": self._asset_category(cutout)},
                    "overlay": {"src": overlay.rel_public_path, "score": round(overlay_score, 3), "category": self._asset_category(overlay)},
                    "top_candidates": [
                        {
                            "src": asset.rel_public_path,
                            "score": round(score, 3),
                            "best_use": asset.best_use,
                            "category": self._asset_category(asset),
                        }
                        for asset, score in ranked[:5]
                    ],
                }
            )
            recent_sources = (recent_sources + [bg.rel_public_path, cutout.rel_public_path, overlay.rel_public_path])[-8:]
            recent_categories = (
                recent_categories
                + [self._asset_category(bg), self._asset_category(cutout), self._asset_category(overlay)]
            )[-8:]

        manifest = {
            "meta": {
                "title": title,
                "fps": 30,
                "width": 1920,
                "height": 1080,
                "theme": "scrapbook-documentary",
                "defaultStylePack": _normalize_choice(default_show_style, set(STYLE_PACK_LIBRARY.keys()), DEFAULT_STYLE_PACK),
                "renderPipeline": "gcp-cloud-run",
                "captionStrategy": caption_strategy,
            },
            "audio": {"src": audio_rel_path},
            "globalStyle": {
                "background": "#080808",
                "paperOverlay": True,
                "filmGrain": True,
                "vignette": True,
            },
            "runMetadata": {
                "productionTarget": "gcp-cloud-run",
                "pipeline": [
                    "script/audio prep",
                    "asset collection",
                    "vision annotation",
                    "style-aware manifest generation",
                    "remotion render",
                    "vision review",
                ],
                "selectedStylePacks": sorted(
                    {
                        scene.get("design", {}).get("stylePack", DEFAULT_STYLE_PACK)
                        for scene in manifest_scenes
                    }
                ),
                "renderStatus": "planned",
                "artifacts": {
                    "audio": audio_rel_path,
                },
            },
            "scenes": manifest_scenes,
        }
        return manifest, scene_debug

    def plan(
        self,
        *,
        title: str,
        script_path: Path,
        public_dir: Path,
        asset_dirs: list[Path],
        audio_path: Path,
        output_manifest: Path,
        output_report: Path,
        target_seconds: int,
        max_scenes: int,
        annotate_with_vision: bool,
        annotate_limit: int,
        enabled_style_packs: list[str] | None = None,
        default_show_style: str = DEFAULT_STYLE_PACK,
        caption_strategy: str = "editorial-word-by-word",
        asset_diversity_threshold: float = 0.35,
    ) -> dict[str, Any]:
        script_text = _read_text(script_path)
        if target_seconds <= 0:
            target_seconds = _estimate_duration_sec(script_text)

        scenes = self._build_scene_plan(
            title=title,
            script_text=script_text,
            target_seconds=target_seconds,
            max_scenes=max_scenes,
        )

        assets = self._gather_assets(
            asset_dirs=asset_dirs,
            public_dir=public_dir,
            annotate_with_vision=annotate_with_vision,
            annotate_limit=annotate_limit,
        )

        audio_full, audio_rel = self._publicize_asset(audio_path, public_dir)
        if audio_full.suffix.lower() not in {".mp3", ".wav", ".m4a", ".aac"}:
            raise ValueError(f"Unsupported audio format for {audio_full}")

        manifest, scene_debug = self._build_manifest(
            title=title,
            scenes=scenes,
            assets=assets,
            audio_rel_path=audio_rel,
            enabled_style_packs=enabled_style_packs or list(STYLE_PACK_LIBRARY.keys()),
            default_show_style=default_show_style,
            caption_strategy=caption_strategy,
            asset_diversity_threshold=max(asset_diversity_threshold, 0.0),
        )

        output_manifest.parent.mkdir(parents=True, exist_ok=True)
        output_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        style_pack_counts: dict[str, int] = {}
        for scene in manifest["scenes"]:
            style_pack = scene.get("design", {}).get("stylePack", DEFAULT_STYLE_PACK)
            style_pack_counts[style_pack] = style_pack_counts.get(style_pack, 0) + 1

        avg_documentary_score = 0.0
        if assets:
            avg_documentary_score = round(
                sum(asset.documentary_score for asset in assets) / len(assets),
                2,
            )

        report = {
            "title": title,
            "target_seconds": target_seconds,
            "scene_count": len(manifest["scenes"]),
            "asset_count": len(assets),
            "manifest_path": str(output_manifest),
            "audio_path": audio_rel,
            "style_pack_counts": style_pack_counts,
            "default_show_style": _normalize_choice(default_show_style, set(STYLE_PACK_LIBRARY.keys()), DEFAULT_STYLE_PACK),
            "enabled_style_packs": enabled_style_packs or list(STYLE_PACK_LIBRARY.keys()),
            "caption_strategy": caption_strategy,
            "asset_diversity_threshold": asset_diversity_threshold,
            "config": {
                "enabled_style_packs": enabled_style_packs or list(STYLE_PACK_LIBRARY.keys()),
                "default_show_style": _normalize_choice(
                    default_show_style,
                    set(STYLE_PACK_LIBRARY.keys()),
                    DEFAULT_STYLE_PACK,
                ),
                "caption_strategy": caption_strategy,
                "asset_diversity_threshold": asset_diversity_threshold,
            },
            "render_pipeline": [
                "script/audio prep",
                "asset collection",
                "vision annotation",
                "style-aware manifest generation",
                "remotion render",
                "vision review",
            ],
            "run_metadata": manifest.get("runMetadata", {}),
            "scene_designs": [
                {
                    "scene_id": scene["id"],
                    "style_pack": scene.get("design", {}).get("stylePack"),
                    "caption_style": scene.get("design", {}).get("captionStyle"),
                    "narrative_role": scene.get("narrativeRole"),
                    "energy_level": scene.get("energyLevel"),
                    "evidence_mode": scene.get("evidenceMode"),
                }
                for scene in manifest["scenes"]
            ],
            "asset_score_summaries": scene_debug,
            "avg_documentary_score": avg_documentary_score,
            "asset_samples": [
                {
                    "path": a.rel_public_path,
                    "size": f"{a.width}x{a.height}" if a.width and a.height else "unknown",
                    "caption": a.caption,
                    "mood": a.mood,
                    "tags": a.tags or [],
                    "best_use": a.best_use,
                    "documentary_score": a.documentary_score,
                    "evidence_value": a.evidence_value,
                }
                for a in assets[:30]
            ],
        }
        output_report.parent.mkdir(parents=True, exist_ok=True)
        output_report.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    def review_render(
        self,
        *,
        video_path: Path,
        output_report: Path,
        sample_every_sec: int,
        max_frames: int,
        readability_floor: int = 70,
        clutter_tolerance: str = "medium",
    ) -> dict[str, Any]:
        if not video_path.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")

        with tempfile.TemporaryDirectory(prefix="edit_brain_frames_") as tmp:
            frame_dir = Path(tmp)
            fps_expr = f"1/{max(sample_every_sec, 1)}"
            cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(video_path),
                "-vf",
                f"fps={fps_expr}",
                str(frame_dir / "frame_%04d.jpg"),
            ]
            subprocess.run(cmd, check=True)

            frames = sorted(frame_dir.glob("frame_*.jpg"))[:max_frames]
            if not frames:
                raise RuntimeError("No frames extracted for review")

            frame_notes: list[dict[str, Any]] = []
            for frame in frames:
                note = self._vision(
                    frame,
                    "You are a documentary editing supervisor. "
                    "Evaluate this frame for composition clarity, readability, emotional impact, "
                    f"and visual clutter. Treat readability below {readability_floor}/100 as a failure. "
                    f"Clutter tolerance is {clutter_tolerance}. Reply in 3 bullets max.",
                )
                frame_notes.append({"frame": frame.name, "note": note})

        synthesis_prompt = (
            "You are a ruthless but constructive post-production supervisor. "
            "Given frame-by-frame notes, produce JSON with: "
            "overall_score (0-100), major_issues (array), quick_fixes (array), "
            "and priority_shots (array of frame names). "
            f"Use readability floor {readability_floor} and clutter tolerance {clutter_tolerance} when scoring.\n\n"
            f"NOTES:\n{json.dumps(frame_notes, indent=2)}"
        )
        raw = self._chat(synthesis_prompt, max_tokens=1800)

        try:
            summary = _extract_json_object(raw)
        except Exception:
            summary = {
                "overall_score": 65,
                "major_issues": ["Model returned non-JSON summary; inspect notes manually."],
                "quick_fixes": ["Increase text-safe margins", "Reduce clutter in dense scenes"],
                "priority_shots": [n["frame"] for n in frame_notes[:3]],
            }

        result = {
            "video": str(video_path),
            "sample_every_sec": sample_every_sec,
            "readability_floor": readability_floor,
            "clutter_tolerance": clutter_tolerance,
            "frames_reviewed": len(frame_notes),
            "frame_notes": frame_notes,
            "summary": summary,
        }
        output_report.parent.mkdir(parents=True, exist_ok=True)
        output_report.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result

    def watch_review_loop(
        self,
        *,
        video_path: Path,
        output_report: Path,
        sample_every_sec: int,
        max_frames: int,
        poll_interval_sec: int,
        readability_floor: int,
        clutter_tolerance: str,
    ) -> None:
        print(f"Watching {video_path} for changes. Press Ctrl+C to stop.")
        last_sig = ""
        while True:
            if video_path.exists():
                stat = video_path.stat()
                sig = f"{stat.st_mtime_ns}:{stat.st_size}"
                if sig != last_sig and stat.st_size > 1024:
                    print("Detected new render. Running review...")
                    try:
                        result = self.review_render(
                            video_path=video_path,
                            output_report=output_report,
                            sample_every_sec=sample_every_sec,
                            max_frames=max_frames,
                            readability_floor=readability_floor,
                            clutter_tolerance=clutter_tolerance,
                        )
                        score = result.get("summary", {}).get("overall_score")
                        print(f"Review complete. Score={score}. Report: {output_report}")
                    except Exception as exc:
                        print(f"Review failed: {exc}")
                    last_sig = sig
            time.sleep(max(poll_interval_sec, 2))


def _split_dirs(values: Iterable[str]) -> list[Path]:
    dirs: list[Path] = []
    for value in values:
        for chunk in value.split(","):
            p = Path(chunk.strip()).expanduser()
            if chunk.strip():
                dirs.append(p)
    return dirs


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="NVIDIA NIM editing brain for documentary workflows")
    p.add_argument("--base-url", default=os.getenv("NVIDIA_NIM_BASE_URL", DEFAULT_BASE_URL))
    p.add_argument("--api-key", default=os.getenv("NVIDIA_API_KEY", ""))
    p.add_argument("--llm-model", default=os.getenv("NVIDIA_NIM_MODEL", DEFAULT_LLM_MODEL))
    p.add_argument("--vision-model", default=os.getenv("NVIDIA_NIM_VISION_MODEL", DEFAULT_VISION_MODEL))

    sub = p.add_subparsers(dest="cmd", required=True)

    plan = sub.add_parser("plan", help="Generate edit manifest from script + assets")
    plan.add_argument("--title", required=True)
    plan.add_argument("--script-path", required=True)
    plan.add_argument("--public-dir", required=True)
    plan.add_argument("--assets-dir", action="append", required=True)
    plan.add_argument("--audio-path", required=True)
    plan.add_argument("--output-manifest", required=True)
    plan.add_argument("--output-report", required=True)
    plan.add_argument("--target-seconds", type=int, default=0)
    plan.add_argument("--max-scenes", type=int, default=18)
    plan.add_argument("--no-vision-asset-annotate", action="store_true")
    plan.add_argument("--vision-annotate-limit", type=int, default=20)
    plan.add_argument("--enabled-style-pack", action="append", default=[])
    plan.add_argument("--default-show-style", default=DEFAULT_STYLE_PACK)
    plan.add_argument("--caption-strategy", default="editorial-word-by-word")
    plan.add_argument("--asset-diversity-threshold", type=float, default=0.35)

    review = sub.add_parser("review", help="Review rendered video with vision model")
    review.add_argument("--video-path", required=True)
    review.add_argument("--output-report", required=True)
    review.add_argument("--sample-every-sec", type=int, default=6)
    review.add_argument("--max-frames", type=int, default=24)
    review.add_argument("--readability-floor", type=int, default=70)
    review.add_argument("--clutter-tolerance", default="medium")
    review.add_argument("--watch", action="store_true")
    review.add_argument("--poll-interval-sec", type=int, default=20)

    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    brain = NimEditingBrain(
        api_key=args.api_key,
        base_url=args.base_url,
        llm_model=args.llm_model,
        vision_model=args.vision_model,
    )

    if args.cmd == "plan":
        report = brain.plan(
            title=args.title,
            script_path=Path(args.script_path).expanduser(),
            public_dir=Path(args.public_dir).expanduser(),
            asset_dirs=_split_dirs(args.assets_dir),
            audio_path=Path(args.audio_path).expanduser(),
            output_manifest=Path(args.output_manifest).expanduser(),
            output_report=Path(args.output_report).expanduser(),
            target_seconds=args.target_seconds,
            max_scenes=args.max_scenes,
            annotate_with_vision=not args.no_vision_asset_annotate,
            annotate_limit=max(args.vision_annotate_limit, 0),
            enabled_style_packs=args.enabled_style_pack or None,
            default_show_style=args.default_show_style,
            caption_strategy=args.caption_strategy,
            asset_diversity_threshold=max(args.asset_diversity_threshold, 0.0),
        )
        print(json.dumps(report, indent=2))
        return

    if args.cmd == "review":
        if args.watch:
            brain.watch_review_loop(
                video_path=Path(args.video_path).expanduser(),
                output_report=Path(args.output_report).expanduser(),
                sample_every_sec=args.sample_every_sec,
                max_frames=args.max_frames,
                poll_interval_sec=args.poll_interval_sec,
                readability_floor=max(args.readability_floor, 1),
                clutter_tolerance=args.clutter_tolerance,
            )
            return

        report = brain.review_render(
            video_path=Path(args.video_path).expanduser(),
            output_report=Path(args.output_report).expanduser(),
            sample_every_sec=args.sample_every_sec,
            max_frames=args.max_frames,
            readability_floor=max(args.readability_floor, 1),
            clutter_tolerance=args.clutter_tolerance,
        )
        print(json.dumps(report.get("summary", {}), indent=2))
        return


if __name__ == "__main__":
    main()
