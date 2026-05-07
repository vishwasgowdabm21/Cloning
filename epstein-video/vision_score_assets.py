#!/usr/bin/env python3
"""
Use NVIDIA NIM vision to review chosen cue assets against nearby narration.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
from typing import Any

from openai import OpenAI


PROJECT_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = PROJECT_DIR / "public"
DEFAULT_EDIT_MAP = PROJECT_DIR / "src" / "assets" / "audio" / "edit_map.json"
DEFAULT_TIMESTAMPS = PROJECT_DIR / "src" / "assets" / "audio" / "timestamps.json"
DEFAULT_REPORT = PROJECT_DIR / "out" / "vision_asset_review.json"
DEFAULT_BASE_URL = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
DEFAULT_VISION_MODEL = os.getenv("NVIDIA_NIM_VISION_MODEL", "meta/llama-3.2-90b-vision-instruct")

ASSET_DIRS = {
    "Image": PUBLIC_DIR / "assets" / "generated",
    "ContextImage": PUBLIC_DIR / "assets" / "contextual",
    "RedditDocument": PUBLIC_DIR / "assets" / "reddit",
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _segment_context(segments: list[dict[str, Any]], timestamp_sec: float) -> str:
    nearby: list[str] = []
    for segment in segments:
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", 0.0))
        if end < max(0.0, timestamp_sec - 4.0):
            continue
        if start > timestamp_sec + 6.0:
            break
        text = " ".join(str(segment.get("text", "")).split())
        if text:
            nearby.append(text)
    return " ".join(nearby[:3]).strip()


def _mime_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "image/jpeg"


def _extract_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.replace("```json", "").replace("```", "").strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {
        "usable": None,
        "context_match": "unknown",
        "subject": "",
        "caption": raw[:220],
        "poster_or_scan_risk": "unknown",
        "text_heavy": "unknown",
        "notes": raw[:400],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Vision-review cue assets with NVIDIA NIM.")
    parser.add_argument("--edit-map", default=str(DEFAULT_EDIT_MAP))
    parser.add_argument("--timestamps", default=str(DEFAULT_TIMESTAMPS))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--max-timestamp-sec", type=float)
    return parser.parse_args()


def main() -> int:
    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise SystemExit("NVIDIA_API_KEY is required for vision review.")

    args = parse_args()
    edit_map = _load_json(Path(args.edit_map).expanduser().resolve())
    timestamps = _load_json(Path(args.timestamps).expanduser().resolve())
    report_path = Path(args.report).expanduser().resolve()
    segments = timestamps.get("segments", []) if isinstance(timestamps, dict) else []
    if not isinstance(edit_map, list):
        raise SystemExit("Edit map must be a list.")

    client = OpenAI(base_url=DEFAULT_BASE_URL, api_key=api_key)
    reviewed: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    for cue in edit_map:
        if not isinstance(cue, dict):
            continue
        timestamp_sec = float(cue.get("timestamp_sec", 0.0))
        if args.max_timestamp_sec is not None and timestamp_sec > args.max_timestamp_sec:
            continue
        cue_type = str(cue.get("type") or "")
        props = cue.get("props") or {}
        src = props.get("src")
        asset_root = ASSET_DIRS.get(cue_type)
        if not asset_root or not src:
            continue

        asset_path = asset_root / str(src)
        if not asset_path.exists() or str(asset_path) in seen_paths:
            continue
        seen_paths.add(str(asset_path))

        context = _segment_context(segments, timestamp_sec)
        with asset_path.open("rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("utf-8")

        prompt = (
            "You are reviewing one documentary edit asset. "
            "Narration context: "
            f"{context or 'No nearby narration provided.'} "
            "Return JSON only with keys: usable, context_match, subject, caption, "
            "poster_or_scan_risk, text_heavy, notes. "
            "usable should be true or false. "
            "context_match should be strong, partial, weak, or wrong. "
            "poster_or_scan_risk and text_heavy should be low, medium, or high."
        )

        response = client.chat.completions.create(
            model=DEFAULT_VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{_mime_for(asset_path)};base64,{encoded}"},
                        },
                    ],
                }
            ],
            max_tokens=600,
            temperature=0.1,
            timeout=90,
        )
        raw = response.choices[0].message.content or ""
        reviewed.append(
            {
                "timestamp_sec": round(timestamp_sec, 2),
                "type": cue_type,
                "src": str(src),
                "context": context,
                "vision": _extract_json(raw),
            }
        )

    failures = [
        item
        for item in reviewed
        if (item.get("vision") or {}).get("usable") is False
        or (item.get("vision") or {}).get("context_match") in {"weak", "wrong"}
    ]
    report = {
        "status": "ok" if not failures else "failed",
        "reviewed_count": len(reviewed),
        "failures": failures,
        "items": reviewed,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
