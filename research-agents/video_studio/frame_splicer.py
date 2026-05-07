"""
Frame Splicer — Intelligent Script-to-Frame Extractor
Reads [VISUAL: ...] cues from a script, matches them to subtitle timestamps
in the loaded show library, and extracts exact frames using ffmpeg.

Usage:
  python frame_splicer.py --script final_script.txt --show bojack --output /projects/myvideo/frames/
  python frame_splicer.py --script script.txt --show-dir /media/sopranos/ --output ./frames/
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import hashlib
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, asdict

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


ROOT_DIR = Path(__file__).resolve().parents[2]
SHOW_LIBRARY_DIR = ROOT_DIR / "show_library"
PROJECTS_DIR = ROOT_DIR / "projects"


@dataclass
class VisualCue:
    """A [VISUAL: ...] tag extracted from a script."""
    index: int
    raw: str                  # Full cue text
    show_hint: Optional[str]  # e.g. "S4E6" if mentioned
    semantic_query: str       # Clean description for subtitle matching
    script_position: float    # 0.0-1.0 position in script


@dataclass
class MatchedFrame:
    """A resolved frame from a matched subtitle."""
    cue_index: int
    cue_raw: str
    episode_path: str
    timestamp_sec: float
    subtitle_line: str
    match_score: float
    frame_output_path: str


def extract_visual_cues(script_text: str) -> list[VisualCue]:
    """Parse all [VISUAL: ...] cues from a script."""
    cues = []
    lines = script_text.split("\n")
    total_lines = len(lines)

    for i, line in enumerate(lines):
        line = line.strip()
        match = re.match(r"\[VISUAL:\s*(.+?)\]", line, re.IGNORECASE)
        if not match:
            continue

        raw = match.group(1).strip()

        # Extract episode hint like S4E6, s01e03, Season 4 Episode 6
        show_hint = None
        ep_match = re.search(r"[Ss](\d+)[Ee](\d+)", raw)
        if ep_match:
            show_hint = f"S{ep_match.group(1).zfill(2)}E{ep_match.group(2).zfill(2)}"

        # Clean query: remove episode hints and parenthetical directions
        semantic_query = re.sub(r"[Ss]\d+[Ee]\d+\s*[—–-]?\s*", "", raw)
        semantic_query = re.sub(r"\([^)]+\)", "", semantic_query).strip(" —–-")

        cues.append(VisualCue(
            index=len(cues),
            raw=raw,
            show_hint=show_hint,
            semantic_query=semantic_query,
            script_position=i / max(total_lines, 1),
        ))

    return cues


def load_subtitle_index(show_dir: Path) -> list[dict]:
    """Load subtitle index JSON built by bojack_timeline_tool or show_indexer."""
    index_path = show_dir / "subtitle_index.json"
    if index_path.exists():
        with open(index_path) as f:
            return json.load(f)

    # Fallback: scan for .srt files and build minimal index
    print(f"[FrameSplicer] No subtitle_index.json in {show_dir}. Scanning .srt files...")
    entries = []
    for srt_file in sorted(show_dir.rglob("*.srt")):
        ep_hint = None
        ep_match = re.search(r"[Ss](\d+)[Ee](\d+)", srt_file.name)
        if ep_match:
            ep_hint = f"S{ep_match.group(1).zfill(2)}E{ep_match.group(2).zfill(2)}"

        # Find matching video file
        video_path = None
        for ext in [".mp4", ".mkv", ".mov", ".m4v", ".avi"]:
            candidate = srt_file.with_suffix(ext)
            if candidate.exists():
                video_path = str(candidate)
                break

        entries.extend(_parse_srt(srt_file, ep_hint, video_path))

    print(f"[FrameSplicer] Built index with {len(entries)} subtitle entries from {show_dir}")
    return entries


def _parse_srt(srt_path: Path, episode: Optional[str], video_path: Optional[str]) -> list[dict]:
    """Parse an .srt file into timestamped subtitle entries."""
    entries = []
    content = srt_path.read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\n\n+", content.strip())

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        time_match = re.match(
            r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})",
            lines[1] if len(lines) > 1 else "",
        )
        if not time_match:
            continue

        h, m, s, ms = int(time_match.group(1)), int(time_match.group(2)), int(time_match.group(3)), int(time_match.group(4))
        start_sec = h * 3600 + m * 60 + s + ms / 1000.0

        text = " ".join(lines[2:]).strip()
        text = re.sub(r"<[^>]+>", "", text)  # strip HTML tags
        if not text:
            continue

        entries.append({
            "episode": episode,
            "video_path": video_path,
            "start_sec": start_sec,
            "text": text,
            "text_lower": text.lower(),
        })

    return entries


def _keyword_score(query: str, subtitle_text: str) -> float:
    """Simple keyword overlap score (0.0-1.0). Fast, no ML needed."""
    stop_words = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "of", "is", "it", "with"}
    query_words = {w.lower() for w in re.findall(r"\w+", query) if w.lower() not in stop_words}
    sub_words = {w.lower() for w in re.findall(r"\w+", subtitle_text)}
    if not query_words:
        return 0.0
    return len(query_words & sub_words) / len(query_words)


def _llm_match_cues(cues: list[VisualCue], index: list[dict], top_k: int = 5) -> dict[int, list[dict]]:
    """Use LLM to semantically match visual cues to subtitle candidates."""
    if not (ANTHROPIC_AVAILABLE or OPENAI_AVAILABLE):
        return {}

    candidates_per_cue = {}
    for cue in cues:
        # Pre-filter: keyword score to get top_k*3 candidates fast
        scored = []
        episode_filter = cue.show_hint  # e.g. "S04E06"

        for entry in index:
            if episode_filter and entry.get("episode") != episode_filter:
                # Still check if it partially matches
                if episode_filter.lower() not in (entry.get("episode") or "").lower():
                    continue
            score = _keyword_score(cue.semantic_query, entry["text"])
            if score > 0:
                scored.append((score, entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        candidates_per_cue[cue.index] = [e for _, e in scored[:top_k * 3]]

    return candidates_per_cue


def match_cues_to_frames(
    cues: list[VisualCue],
    subtitle_index: list[dict],
    use_llm: bool = True,
) -> list[MatchedFrame]:
    """Match each visual cue to the best subtitle timestamp."""
    matched = []

    for cue in cues:
        best_entry = None
        best_score = 0.0

        episode_filter = cue.show_hint

        for entry in subtitle_index:
            # Filter to episode if explicitly mentioned
            if episode_filter:
                ep = entry.get("episode", "")
                if ep and ep.upper() != episode_filter.upper():
                    continue

            score = _keyword_score(cue.semantic_query, entry["text"])
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry and best_entry.get("video_path") and best_score > 0.1:
            matched.append(MatchedFrame(
                cue_index=cue.index,
                cue_raw=cue.raw,
                episode_path=best_entry["video_path"],
                timestamp_sec=best_entry["start_sec"],
                subtitle_line=best_entry["text"],
                match_score=best_score,
                frame_output_path="",  # filled after extraction
            ))
        else:
            print(f"[FrameSplicer] ⚠ No match for cue {cue.index}: {cue.raw[:60]}")

    return matched


def extract_frames(
    matches: list[MatchedFrame],
    output_dir: Path,
    context_seconds: float = 0.5,
) -> list[MatchedFrame]:
    """
    Extract one frame per matched subtitle timestamp using ffmpeg.
    Seeks to timestamp + context_seconds offset for better framing.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []

    for match in matches:
        seek_time = match.timestamp_sec + context_seconds
        out_name = f"frame_{match.cue_index:04d}_{int(seek_time * 1000):08d}.jpg"
        out_path = output_dir / out_name

        cmd = [
            "ffmpeg",
            "-ss", str(seek_time),
            "-i", match.episode_path,
            "-vframes", "1",
            "-q:v", "2",        # high quality JPEG
            "-vf", "scale=1920:-2",  # force 1080p width
            str(out_path),
            "-y",
            "-loglevel", "error",
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True)
            match.frame_output_path = str(out_path)
            print(f"[FrameSplicer] ✓ Frame {match.cue_index}: {out_name} (score={match.match_score:.2f})")
            results.append(match)
        except subprocess.CalledProcessError as e:
            print(f"[FrameSplicer] ✗ Failed frame {match.cue_index}: {e.stderr.decode()[:200]}")

    return results


def splice(
    script_path: str,
    show_name: Optional[str] = None,
    show_dir: Optional[str] = None,
    output_dir: Optional[str] = None,
    context_seconds: float = 0.5,
) -> dict:
    """
    Full pipeline: script → parse cues → match subtitles → extract frames.
    Returns manifest dict with frame paths and cue metadata.
    """
    # Resolve show directory
    if show_dir:
        resolved_show_dir = Path(show_dir)
    elif show_name:
        resolved_show_dir = SHOW_LIBRARY_DIR / show_name.lower().replace(" ", "_")
    else:
        raise ValueError("Provide either --show or --show-dir")

    if not resolved_show_dir.exists():
        raise FileNotFoundError(f"Show directory not found: {resolved_show_dir}\nRun torrent_agent.py or show_indexer.py first.")

    # Resolve output directory
    script_slug = Path(script_path).stem.lower().replace(" ", "_")[:40]
    resolved_output = Path(output_dir) if output_dir else PROJECTS_DIR / script_slug / "frames"

    # Load script
    script_text = Path(script_path).read_text(encoding="utf-8")
    print(f"[FrameSplicer] Script loaded: {len(script_text.split())} words")

    # Parse visual cues
    cues = extract_visual_cues(script_text)
    print(f"[FrameSplicer] Found {len(cues)} visual cues")

    if not cues:
        print("[FrameSplicer] ⚠ No [VISUAL: ...] cues found in script. Add them to enable frame extraction.")
        return {"cues": [], "frames": [], "output_dir": str(resolved_output)}

    # Load subtitle index
    subtitle_index = load_subtitle_index(resolved_show_dir)
    print(f"[FrameSplicer] Subtitle index: {len(subtitle_index)} entries")

    # Match cues to frames
    matches = match_cues_to_frames(cues, subtitle_index)
    print(f"[FrameSplicer] Matched {len(matches)}/{len(cues)} cues")

    # Extract frames
    extracted = extract_frames(matches, resolved_output, context_seconds)
    print(f"[FrameSplicer] Extracted {len(extracted)} frames to {resolved_output}")

    # Build manifest
    manifest = {
        "script": str(script_path),
        "show": show_name or show_dir,
        "total_cues": len(cues),
        "matched": len(matches),
        "extracted": len(extracted),
        "output_dir": str(resolved_output),
        "frames": [
            {
                "cue_index": m.cue_index,
                "cue": m.cue_raw,
                "episode": m.episode_path,
                "timestamp_sec": m.timestamp_sec,
                "subtitle_matched": m.subtitle_line,
                "match_score": m.match_score,
                "frame_path": m.frame_output_path,
            }
            for m in extracted
        ],
    }

    manifest_path = resolved_output.parent / "frames_manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"[FrameSplicer] Manifest saved: {manifest_path}")

    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract frames from a show using script visual cues.")
    parser.add_argument("--script", required=True, help="Path to script .txt file with [VISUAL: ...] cues")
    parser.add_argument("--show", help="Show name in the library (e.g. 'bojack')")
    parser.add_argument("--show-dir", help="Direct path to show directory with video files + subtitles")
    parser.add_argument("--output", help="Output directory for extracted frames")
    parser.add_argument("--context", type=float, default=0.5, help="Seconds after subtitle start to capture frame")
    args = parser.parse_args()

    result = splice(
        script_path=args.script,
        show_name=args.show,
        show_dir=args.show_dir,
        output_dir=args.output,
        context_seconds=args.context,
    )
    print(f"\n✅ Done. {result['extracted']} frames in {result['output_dir']}")
