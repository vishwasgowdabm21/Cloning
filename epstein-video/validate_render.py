#!/usr/bin/env python3
"""
Validate the Epstein render pipeline for broken assets and suspicious blank screens.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat


PROJECT_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = PROJECT_DIR / "public"
DEFAULT_EDIT_MAP = PROJECT_DIR / "src" / "assets" / "audio" / "edit_map.json"
DEFAULT_TIMESTAMPS = PROJECT_DIR / "src" / "assets" / "audio" / "timestamps.json"
DEFAULT_VIDEO = PROJECT_DIR / "out" / "video.mp4"

ASSET_DIRS = {
    "Image": PUBLIC_DIR / "assets" / "generated",
    "ContextImage": PUBLIC_DIR / "assets" / "contextual",
    "RedditDocument": PUBLIC_DIR / "assets" / "reddit",
}
ASSET_TYPE_DIRS = {
    "generated": PUBLIC_DIR / "assets" / "generated",
    "contextual": PUBLIC_DIR / "assets" / "contextual",
    "reddit": PUBLIC_DIR / "assets" / "reddit",
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _ffprobe_duration(video_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(video_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def _extract_frame(video_path: Path, timestamp_sec: float, output_path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            str(max(timestamp_sec, 0.0)),
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(output_path),
        ],
        check=True,
    )


def _frame_stats(frame_path: Path) -> dict[str, float]:
    with Image.open(frame_path) as image:
        grayscale = image.convert("L")
        stat = ImageStat.Stat(grayscale)
        mean = float(stat.mean[0])
        variance = float(stat.var[0])
    return {
        "mean_luma": round(mean, 2),
        "variance": round(variance, 2),
    }


def validate_inputs(edit_map_path: Path, timestamps_path: Path) -> tuple[list[str], dict[str, Any]]:
    failures: list[str] = []
    details: dict[str, Any] = {}

    edit_map = _load_json(edit_map_path)
    timestamps = _load_json(timestamps_path)
    cues = edit_map if isinstance(edit_map, list) else []
    segments = timestamps.get("segments", []) if isinstance(timestamps, dict) else []

    details["cue_count"] = len(cues)
    details["segment_count"] = len(segments)

    if not cues:
        failures.append("Edit map has no cues.")
        return failures, details

    if not segments:
        failures.append("Timestamps file has no segments.")
        return failures, details

    first_cue = float(cues[0].get("timestamp_sec", 999))
    last_segment_end = float(segments[-1].get("end", 0.0))
    details["first_cue_sec"] = round(first_cue, 3)
    details["last_segment_end_sec"] = round(last_segment_end, 3)

    if first_cue > 1.0:
        failures.append(f"First visual cue starts too late at {first_cue:.2f}s.")

    missing_assets: list[str] = []
    for cue in cues:
        cue_type = cue.get("type")
        src = cue.get("props", {}).get("src")
        if not src:
            continue
        if cue_type == "PortraitCard":
            asset_type = str(cue.get("props", {}).get("assetType") or "")
            asset_root = ASSET_TYPE_DIRS.get(asset_type)
        else:
            asset_root = ASSET_DIRS.get(cue_type)
        if asset_root is None:
            continue
        asset_path = asset_root / str(src)
        if not asset_path.exists():
            missing_assets.append(str(asset_path))

    if missing_assets:
        failures.append(f"Missing cue assets: {len(missing_assets)}")
    details["missing_assets"] = missing_assets[:20]

    return failures, details


def validate_rendered_video(video_path: Path) -> tuple[list[str], dict[str, Any]]:
    return validate_rendered_video_with_threshold(video_path, min_duration_sec=30.0)


def validate_rendered_video_with_threshold(
    video_path: Path,
    *,
    min_duration_sec: float,
) -> tuple[list[str], dict[str, Any]]:
    failures: list[str] = []
    details: dict[str, Any] = {}

    if not video_path.exists():
        failures.append(f"Rendered video not found: {video_path}")
        return failures, details

    duration = _ffprobe_duration(video_path)
    details["duration_sec"] = round(duration, 2)
    details["min_duration_sec"] = round(min_duration_sec, 2)
    if duration < min_duration_sec:
        failures.append(f"Rendered video is unexpectedly short: {duration:.2f}s")

    sample_times = [
        0.5,
        min(5.0, max(duration - 1.0, 0.5)),
        max(duration * 0.33, 0.5),
        max(duration * 0.66, 0.5),
        max(duration - 1.0, 0.5),
    ]

    frame_stats: list[dict[str, Any]] = []
    blank_like = 0
    with tempfile.TemporaryDirectory(prefix="epstein_validate_") as tmp:
        tmpdir = Path(tmp)
        for idx, sample_time in enumerate(sample_times, start=1):
            frame_path = tmpdir / f"frame_{idx:02d}.png"
            _extract_frame(video_path, sample_time, frame_path)
            stats = _frame_stats(frame_path)
            record = {
                "timestamp_sec": round(sample_time, 2),
                **stats,
            }
            frame_stats.append(record)
            if stats["mean_luma"] < 12 and stats["variance"] < 18:
                blank_like += 1

    details["frame_samples"] = frame_stats
    if blank_like >= 2:
        failures.append(f"{blank_like} sampled frames looked blank or nearly blank.")

    return failures, details


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate an Epstein render for broken output.")
    parser.add_argument("--edit-map", default=str(DEFAULT_EDIT_MAP))
    parser.add_argument("--timestamps", default=str(DEFAULT_TIMESTAMPS))
    parser.add_argument("--video", default=str(DEFAULT_VIDEO))
    parser.add_argument("--report", default=str(PROJECT_DIR / "out" / "validation_report.json"))
    parser.add_argument("--min-duration-sec", type=float, default=30.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    edit_map_path = Path(args.edit_map).expanduser().resolve()
    timestamps_path = Path(args.timestamps).expanduser().resolve()
    video_path = Path(args.video).expanduser().resolve()
    report_path = Path(args.report).expanduser().resolve()

    input_failures, input_details = validate_inputs(edit_map_path, timestamps_path)
    video_failures, video_details = validate_rendered_video_with_threshold(
        video_path,
        min_duration_sec=max(args.min_duration_sec, 0.0),
    )

    failures = input_failures + video_failures
    report = {
        "status": "ok" if not failures else "failed",
        "failures": failures,
        "input_checks": input_details,
        "video_checks": video_details,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
