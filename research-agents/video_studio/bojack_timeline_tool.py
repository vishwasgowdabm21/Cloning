#!/usr/bin/env python3
"""
BoJack timeline tooling for exact episode lookup and fast frame retrieval.

Why this exists:
- We need subtitle-level timing, not just loose script matching.
- We should not pre-splice five seasons into one giant source video.
- Parallel agents need a fast local lookup surface for "give me 4 frames from
  the BoJack + Sarah Lynn planetarium sequence" style requests.

This module can:
1. Download English BoJack subtitles with timestamps from OpenSubtitles.
2. Build a searchable per-episode subtitle index and attach local video paths.
3. Query the index using a line, paragraph, or whole essay draft.
4. Extract exact frames or trimmed clips from a matched episode window.
5. Run a lightweight local HTTP service for parallel agent calls.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import Any

try:
    from google.cloud import storage

    STORAGE_AVAILABLE = True
except ImportError:
    STORAGE_AVAILABLE = False


IMDB_ID = "3398228"  # BoJack Horseman
EPISODE_COUNTS = {
    1: 12,
    2: 12,
    3: 12,
    4: 12,
    5: 12,
    6: 16,
}
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".m4v", ".avi"}
STOP_WORDS = {
    "about",
    "after",
    "again",
    "all",
    "also",
    "and",
    "any",
    "are",
    "back",
    "because",
    "been",
    "before",
    "being",
    "between",
    "both",
    "but",
    "came",
    "come",
    "did",
    "does",
    "down",
    "each",
    "even",
    "from",
    "get",
    "gets",
    "got",
    "had",
    "has",
    "have",
    "her",
    "here",
    "hers",
    "him",
    "his",
    "how",
    "into",
    "its",
    "just",
    "like",
    "look",
    "made",
    "make",
    "many",
    "more",
    "most",
    "much",
    "need",
    "only",
    "other",
    "our",
    "out",
    "over",
    "really",
    "said",
    "same",
    "she",
    "should",
    "some",
    "than",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "time",
    "very",
    "want",
    "were",
    "what",
    "when",
    "which",
    "while",
    "with",
    "would",
    "your",
}


@dataclass
class SubtitleCue:
    start_sec: float
    end_sec: float
    text: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _episode_id(season: int, episode: int) -> str:
    return f"S{season:02d}E{episode:02d}"


def _parse_gcs_uri(uri: str) -> tuple[str, str]:
    normalized = (uri or "").strip()
    if not normalized.startswith("gs://"):
        raise ValueError(f"Not a GCS URI: {uri}")
    bucket_and_path = normalized[5:]
    bucket, _, blob_path = bucket_and_path.partition("/")
    if not bucket or not blob_path:
        raise ValueError(f"Invalid GCS URI: {uri}")
    return bucket, blob_path


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _normalize_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"\[[^\]]+\]", " ", text)
    text = re.sub(r"\([^\)]*\)", " ", text)
    text = re.sub(r"[^a-zA-Z0-9' ]+", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9']{3,}", _normalize_text(text))
    return [token for token in tokens if token not in STOP_WORDS]


def _extract_episode_from_text(text: str) -> tuple[int, int] | None:
    match = re.search(r"[Ss](\d{1,2})[Ee](\d{1,2})", text)
    if match:
        return int(match.group(1)), int(match.group(2))
    season_match = re.search(r"season[_\-\s]?(\d{1,2})", text, re.IGNORECASE)
    episode_match = re.search(r"episode[_\-\s]?(\d{1,2})", text, re.IGNORECASE)
    if season_match and episode_match:
        return int(season_match.group(1)), int(episode_match.group(1))
    return None


def _parse_episode_from_path(path: Path) -> tuple[int, int] | None:
    for candidate in [path.name, path.stem, str(path.parent), str(path)]:
        parsed = _extract_episode_from_text(candidate)
        if parsed:
            return parsed
    return None


def _parse_srt_timestamp(value: str) -> float:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(millis) / 1000.0
    )


def parse_srt(text: str) -> list[SubtitleCue]:
    blocks = re.split(r"\n\s*\n", text.strip())
    cues: list[SubtitleCue] = []
    for block in blocks:
        lines = [line.strip("\ufeff").strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        if "-->" not in lines[0] and len(lines) >= 3 and "-->" in lines[1]:
            lines = lines[1:]
        if "-->" not in lines[0]:
            continue
        start_raw, end_raw = [part.strip() for part in lines[0].split("-->", 1)]
        try:
            start_sec = _parse_srt_timestamp(start_raw)
            end_sec = _parse_srt_timestamp(end_raw)
        except Exception:
            continue
        cue_text = re.sub(r"\s+", " ", " ".join(lines[1:])).strip()
        if not cue_text:
            continue
        cues.append(SubtitleCue(start_sec=start_sec, end_sec=end_sec, text=cue_text))
    return cues


def _download_opensubtitles_srt(season: int, episode: int) -> tuple[str, dict[str, Any]]:
    search_url = (
        "https://rest.opensubtitles.org/search/"
        f"episode-{episode}/imdbid-{IMDB_ID}/season-{season}/sublanguageid-eng"
    )
    req = urllib.request.Request(search_url, headers={"User-Agent": "TemporaryUserAgent"})
    with urllib.request.urlopen(req, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload:
        raise RuntimeError("No subtitles returned by OpenSubtitles")

    best = sorted(
        payload,
        key=lambda item: int(item.get("SubDownloadsCnt", 0)),
        reverse=True,
    )[0]
    download_url = best.get("SubDownloadLink")
    if not download_url:
        raise RuntimeError("Subtitle record missing download link")

    dl_req = urllib.request.Request(download_url, headers={"User-Agent": "TemporaryUserAgent"})
    with urllib.request.urlopen(dl_req, timeout=30) as response:
        gzipped = response.read()
    srt = gzip.GzipFile(fileobj=BytesIO(gzipped)).read().decode("utf-8", errors="ignore")
    return srt, best


def fetch_subtitles(output_dir: Path, seasons: list[int] | None = None, force: bool = False) -> dict[str, Any]:
    seasons = seasons or sorted(EPISODE_COUNTS.keys())
    output_dir.mkdir(parents=True, exist_ok=True)

    saved = 0
    failures: list[dict[str, Any]] = []
    for season in seasons:
        episode_count = EPISODE_COUNTS.get(season)
        if not episode_count:
            continue
        for episode in range(1, episode_count + 1):
            episode_key = _episode_id(season, episode)
            dest = output_dir / f"{episode_key}.srt"
            meta_dest = output_dir / f"{episode_key}.meta.json"
            if dest.exists() and meta_dest.exists() and not force:
                saved += 1
                continue
            try:
                srt_text, meta = _download_opensubtitles_srt(season, episode)
                dest.write_text(srt_text, encoding="utf-8")
                _write_json(
                    meta_dest,
                    {
                        "episodeId": episode_key,
                        "season": season,
                        "episode": episode,
                        "source": "OpenSubtitles REST",
                        "fetchedAt": _utc_now_iso(),
                        "metadata": meta,
                    },
                )
                saved += 1
            except Exception as exc:
                failures.append(
                    {
                        "episodeId": episode_key,
                        "season": season,
                        "episode": episode,
                        "error": str(exc),
                    }
                )
    report = {
        "outputDir": str(output_dir),
        "savedCount": saved,
        "failureCount": len(failures),
        "failures": failures,
    }
    return report


def discover_videos(episodes_dir: Path) -> dict[str, str]:
    results: dict[str, str] = {}
    if not episodes_dir.exists():
        return results

    for path in episodes_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXTS:
            continue
        parsed = _parse_episode_from_path(path)
        if not parsed:
            continue
        season, episode = parsed
        episode_key = _episode_id(season, episode)
        existing = results.get(episode_key)
        if existing is None or len(str(path)) < len(existing):
            results[episode_key] = str(path.resolve())
    return results


def discover_gcs_videos(gcs_prefix: str) -> dict[str, str]:
    prefix = gcs_prefix.strip()
    if not prefix:
        return {}
    if not prefix.endswith("/"):
        prefix = prefix + "/"

    cmd = [
        "gcloud",
        "storage",
        "ls",
        "--recursive",
        prefix,
    ]
    completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if completed.returncode != 0:
        raise RuntimeError(f"Failed to list GCS objects under {prefix}: {completed.stderr.strip()}")

    results: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        uri = line.strip()
        if not uri or not any(uri.lower().endswith(ext) for ext in VIDEO_EXTS):
            continue
        parsed = _extract_episode_from_text(uri)
        if not parsed:
            continue
        season, episode = parsed
        episode_key = _episode_id(season, episode)
        existing = results.get(episode_key)
        if existing is None or len(uri) < len(existing):
            results[episode_key] = uri
    return results


def discover_scripts(scripts_dir: Path) -> dict[str, str]:
    results: dict[str, str] = {}
    if not scripts_dir.exists():
        return results

    for path in scripts_dir.rglob("*.txt"):
        parsed = _parse_episode_from_path(path)
        if not parsed:
            continue
        season, episode = parsed
        results[_episode_id(season, episode)] = str(path.resolve())
    return results


def _build_windows(
    cues: list[SubtitleCue],
    *,
    max_window_cues: int,
    max_window_seconds: float,
    max_chars: int,
) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []
    for start_idx in range(len(cues)):
        text_parts: list[str] = []
        start_sec = cues[start_idx].start_sec
        end_sec = cues[start_idx].end_sec
        for end_idx in range(start_idx, min(len(cues), start_idx + max_window_cues)):
            cue = cues[end_idx]
            if cue.end_sec - start_sec > max_window_seconds and end_idx > start_idx:
                break
            text_parts.append(cue.text)
            end_sec = cue.end_sec
            window_text = re.sub(r"\s+", " ", " ".join(text_parts)).strip()
            if not window_text:
                continue
            if len(window_text) > max_chars:
                break
            windows.append(
                {
                    "startCue": start_idx,
                    "endCue": end_idx,
                    "startSec": round(start_sec, 3),
                    "endSec": round(end_sec, 3),
                    "text": window_text,
                }
            )
    return windows


def build_index(
    *,
    subtitles_dir: Path,
    output_path: Path,
    episodes_dir: Path | None = None,
    scripts_dir: Path | None = None,
    gcs_prefix: str | None = None,
    max_window_cues: int = 5,
    max_window_seconds: float = 18.0,
    max_chars: int = 320,
) -> dict[str, Any]:
    subtitle_files = sorted(subtitles_dir.rglob("*.srt"))
    if not subtitle_files:
        raise FileNotFoundError(f"No .srt subtitle files found under {subtitles_dir}")

    video_map = discover_videos(episodes_dir) if episodes_dir else {}
    gcs_map = discover_gcs_videos(gcs_prefix) if gcs_prefix else {}
    script_map = discover_scripts(scripts_dir) if scripts_dir else {}

    episodes: list[dict[str, Any]] = []
    for subtitle_file in subtitle_files:
        parsed = _parse_episode_from_path(subtitle_file)
        if not parsed:
            continue
        season, episode = parsed
        episode_key = _episode_id(season, episode)
        srt_text = subtitle_file.read_text(encoding="utf-8", errors="ignore")
        cues = parse_srt(srt_text)
        if not cues:
            continue
        script_text = ""
        script_path = script_map.get(episode_key)
        if script_path:
            script_text = Path(script_path).read_text(encoding="utf-8", errors="ignore")
        searchable_text = re.sub(
            r"\s+",
            " ",
            f"{' '.join(cue.text for cue in cues)} {script_text[:15000]}",
        ).strip()
        windows = _build_windows(
            cues,
            max_window_cues=max_window_cues,
            max_window_seconds=max_window_seconds,
            max_chars=max_chars,
        )
        episodes.append(
            {
                "episodeId": episode_key,
                "season": season,
                "episode": episode,
                "subtitlePath": str(subtitle_file.resolve()),
                "videoPath": video_map.get(episode_key),
                "gcsUri": gcs_map.get(episode_key),
                "scriptPath": script_path,
                "cueCount": len(cues),
                "searchableText": searchable_text,
                "windows": windows,
            }
        )

    payload = {
        "version": 1,
        "generatedAt": _utc_now_iso(),
        "subtitlesDir": str(subtitles_dir.resolve()),
        "episodesDir": str(episodes_dir.resolve()) if episodes_dir else None,
        "scriptsDir": str(scripts_dir.resolve()) if scripts_dir else None,
        "gcsPrefix": gcs_prefix,
        "windowConfig": {
            "maxWindowCues": max_window_cues,
            "maxWindowSeconds": max_window_seconds,
            "maxChars": max_chars,
        },
        "episodeCount": len(episodes),
        "episodesWithVideo": sum(1 for episode in episodes if episode.get("videoPath")),
        "episodesWithGcsUri": sum(1 for episode in episodes if episode.get("gcsUri")),
        "episodes": episodes,
    }
    _write_json(output_path, payload)
    return payload


def _prepare_index(index: dict[str, Any]) -> dict[str, Any]:
    for episode in index.get("episodes", []):
        searchable = episode.get("searchableText", "")
        episode["_searchNorm"] = _normalize_text(searchable)
        episode["_searchTokens"] = Counter(_tokenize(searchable))
        for window in episode.get("windows", []):
            normalized = _normalize_text(window.get("text", ""))
            window["_norm"] = normalized
            window["_tokens"] = Counter(_tokenize(normalized))
    return index


def load_index(index_path: Path) -> dict[str, Any]:
    return _prepare_index(_load_json(index_path))


def _bigrams(tokens: list[str]) -> list[str]:
    return [" ".join(tokens[idx:idx + 2]) for idx in range(max(len(tokens) - 1, 0))]


def _score_candidate(
    query_text: str,
    query_tokens: Counter[str],
    candidate_text: str,
    candidate_tokens: Counter[str],
) -> float:
    if not query_tokens or not candidate_tokens:
        return 0.0

    overlap = sum(min(count, candidate_tokens.get(token, 0)) for token, count in query_tokens.items())
    if overlap == 0:
        return 0.0

    unique_overlap = sum(1 for token in query_tokens if token in candidate_tokens)
    query_token_list = list(query_tokens.elements())
    density = overlap / max(len(query_token_list), 1)
    score = density * 10.0 + unique_overlap * 0.45

    normalized_query = _normalize_text(query_text)
    normalized_candidate = _normalize_text(candidate_text)
    if normalized_query and normalized_query in normalized_candidate:
        score += 12.0

    for phrase in _bigrams(list(query_tokens.keys()))[:12]:
        if phrase and phrase in normalized_candidate:
            score += 0.8

    if len(normalized_query) > 24 and normalized_query[:40] in normalized_candidate:
        score += 1.5

    return round(score, 4)


def _source_available(episode_or_match: dict[str, Any]) -> bool:
    return bool(episode_or_match.get("videoPath") or episode_or_match.get("gcsUri"))


def _placeholder_payload(match: dict[str, Any], reason: str) -> dict[str, Any]:
    duration = max(float(match.get("endSec", 0)) - float(match.get("startSec", 0)), 0.2)
    return {
        **match,
        "sourceAvailable": False,
        "placeholderRequired": True,
        "placeholderReason": reason,
        "placeholderDurationSec": round(duration, 3),
        "placeholderLabel": f"{match.get('episodeId', 'UNKNOWN')} missing source",
        "frames": [],
    }


def lookup_query(
    index: dict[str, Any],
    query: str,
    *,
    top_k: int = 12,
    episode_limit: int = 6,
) -> dict[str, Any]:
    query = query.strip()
    if not query:
        raise ValueError("Query must not be empty")

    query_counter = Counter(_tokenize(query))
    if not query_counter:
        raise ValueError("Query did not contain enough searchable tokens")

    episode_scores: list[tuple[dict[str, Any], float]] = []
    for episode in index.get("episodes", []):
        score = _score_candidate(query, query_counter, episode.get("_searchNorm", ""), episode.get("_searchTokens", Counter()))
        if score > 0:
            episode_scores.append((episode, score))
    episode_scores.sort(key=lambda item: item[1], reverse=True)
    candidate_episodes = [episode for episode, _ in episode_scores[:max(episode_limit, 1)]]

    matches: list[dict[str, Any]] = []
    for episode in candidate_episodes:
        for window in episode.get("windows", []):
            score = _score_candidate(query, query_counter, window.get("_norm", ""), window.get("_tokens", Counter()))
            if score <= 0:
                continue
            matches.append(
                {
                    "episodeId": episode["episodeId"],
                    "season": episode["season"],
                    "episode": episode["episode"],
                    "videoPath": episode.get("videoPath"),
                    "gcsUri": episode.get("gcsUri"),
                    "sourceAvailable": _source_available(episode),
                    "subtitlePath": episode.get("subtitlePath"),
                    "scriptPath": episode.get("scriptPath"),
                    "score": score,
                    "startSec": window["startSec"],
                    "endSec": window["endSec"],
                    "text": window["text"],
                }
            )
    matches.sort(key=lambda item: item["score"], reverse=True)
    return {
        "query": query,
        "topEpisodeCandidates": [
            {
                "episodeId": episode["episodeId"],
                "season": episode["season"],
                "episode": episode["episode"],
                "score": score,
                "videoPath": episode.get("videoPath"),
                "gcsUri": episode.get("gcsUri"),
                "sourceAvailable": _source_available(episode),
            }
            for episode, score in episode_scores[:max(episode_limit, 1)]
        ],
        "matches": matches[:max(top_k, 1)],
    }


def _split_script_blocks(script_text: str) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", script_text) if block.strip()]
    if blocks:
        return blocks
    normalized = script_text.strip()
    return [normalized] if normalized else []


def match_script(
    index: dict[str, Any],
    script_text: str,
    *,
    top_k_per_block: int = 5,
    episode_limit: int = 6,
    max_blocks: int = 18,
) -> dict[str, Any]:
    blocks = _split_script_blocks(script_text)[:max_blocks]
    results: list[dict[str, Any]] = []
    for block_index, block in enumerate(blocks, start=1):
        if len(_tokenize(block)) < 4:
            continue
        lookup = lookup_query(
            index,
            block,
            top_k=top_k_per_block,
            episode_limit=episode_limit,
        )
        results.append(
            {
                "blockIndex": block_index,
                "query": block,
                "matches": lookup["matches"],
            }
        )
    return {
        "blockCount": len(blocks),
        "matchedBlocks": len(results),
        "results": results,
    }


def _run_command(cmd: list[str]) -> None:
    completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if completed.returncode != 0:
        raise RuntimeError(
            f"Command failed ({completed.returncode}): {' '.join(cmd)}\n{completed.stderr.strip()}"
        )


def _sample_timestamps(start_sec: float, end_sec: float, count: int) -> list[float]:
    duration = max(end_sec - start_sec, 0.2)
    if count <= 1:
        return [round(start_sec + duration / 2, 3)]
    return [
        round(start_sec + duration * ((idx + 0.5) / count), 3)
        for idx in range(count)
    ]


def extract_frames(
    *,
    video_path: Path,
    start_sec: float,
    end_sec: float,
    count: int,
    output_dir: Path,
    prefix: str,
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamps = _sample_timestamps(start_sec, end_sec, count)

    def worker(item: tuple[int, float]) -> str:
        index, timestamp = item
        output_path = output_dir / f"{prefix}_{index + 1:02d}_{timestamp:08.3f}.jpg"
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-ss",
            f"{timestamp:.3f}",
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(output_path),
        ]
        _run_command(cmd)
        return str(output_path.resolve())

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(timestamps) or 1)) as pool:
        return list(pool.map(worker, list(enumerate(timestamps))))


def extract_clip(
    *,
    video_path: Path,
    start_sec: float,
    end_sec: float,
    output_path: Path,
) -> str:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(end_sec - start_sec, 0.2)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-ss",
        f"{start_sec:.3f}",
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        str(output_path),
    ]
    _run_command(cmd)
    return str(output_path.resolve())


def ensure_local_video(
    *,
    video_path: str | None,
    gcs_uri: str | None,
    cache_dir: Path,
) -> Path:
    if video_path:
        local = Path(video_path).expanduser()
        if local.exists():
            return local
    if not gcs_uri:
        raise FileNotFoundError("No local video path or GCS URI available for this episode")

    cache_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(gcs_uri.rstrip("/")).name
    local_path = cache_dir / filename
    if local_path.exists() and local_path.stat().st_size > 0:
        return local_path

    if STORAGE_AVAILABLE:
        bucket_name, blob_path = _parse_gcs_uri(gcs_uri)
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        blob.download_to_filename(str(local_path))
        if local_path.exists() and local_path.stat().st_size > 0:
            return local_path

    cmd = ["gcloud", "storage", "cp", gcs_uri, str(local_path)]
    _run_command(cmd)
    return local_path


def retrieve_frames(
    index: dict[str, Any],
    *,
    query: str,
    output_dir: Path,
    cache_dir: Path,
    matches: int = 3,
    frames_per_match: int = 4,
    clip_padding_sec: float = 0.8,
) -> dict[str, Any]:
    lookup = lookup_query(index, query, top_k=max(matches, 1), episode_limit=max(matches, 3))
    retrieved: list[dict[str, Any]] = []
    for match in lookup["matches"][:max(matches, 1)]:
        try:
            local_video = ensure_local_video(
                video_path=match.get("videoPath"),
                gcs_uri=match.get("gcsUri"),
                cache_dir=cache_dir,
            )
        except Exception as exc:
            retrieved.append(_placeholder_payload(match, str(exc)))
            continue
        start_sec = max(float(match["startSec"]) - clip_padding_sec, 0.0)
        end_sec = float(match["endSec"]) + clip_padding_sec
        prefix = f"{match['episodeId']}_{int(round(start_sec * 1000)):08d}"
        frames = extract_frames(
            video_path=local_video,
            start_sec=start_sec,
            end_sec=end_sec,
            count=max(frames_per_match, 1),
            output_dir=output_dir,
            prefix=prefix,
        )
        retrieved.append(
            {
                **match,
                "sourceAvailable": True,
                "placeholderRequired": False,
                "localVideoPath": str(local_video),
                "extractionStartSec": round(start_sec, 3),
                "extractionEndSec": round(end_sec, 3),
                "frames": frames,
            }
        )
    return {
        "query": query,
        "requestedMatches": matches,
        "framesPerMatch": frames_per_match,
        "results": retrieved,
    }


class _TimelineHttpHandler(BaseHTTPRequestHandler):
    server_version = "BojackTimelineTool/1.0"

    def _json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length) if content_length > 0 else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            episode_count = len(self.server.timeline_index.get("episodes", []))  # type: ignore[attr-defined]
            self._send(HTTPStatus.OK, {"ok": True, "episodeCount": episode_count})
            return
        self._send(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        try:
            body = self._json_body()
            if self.path == "/lookup":
                query = str(body.get("query", "")).strip()
                payload = lookup_query(
                    self.server.timeline_index,  # type: ignore[attr-defined]
                    query,
                    top_k=int(body.get("top_k", 12)),
                    episode_limit=int(body.get("episode_limit", 6)),
                )
                self._send(HTTPStatus.OK, payload)
                return

            if self.path == "/match-script":
                script_text = str(body.get("script_text", "")).strip()
                if not script_text:
                    script_path = body.get("script_path")
                    if script_path:
                        script_text = Path(str(script_path)).read_text(encoding="utf-8")
                payload = match_script(
                    self.server.timeline_index,  # type: ignore[attr-defined]
                    script_text,
                    top_k_per_block=int(body.get("top_k_per_block", 5)),
                    episode_limit=int(body.get("episode_limit", 6)),
                    max_blocks=int(body.get("max_blocks", 18)),
                )
                self._send(HTTPStatus.OK, payload)
                return

            if self.path == "/retrieve/frames":
                query = str(body.get("query", "")).strip()
                output_dir = Path(str(body.get("output_dir", "./tmp/bojack_frames"))).expanduser()
                payload = retrieve_frames(
                    self.server.timeline_index,  # type: ignore[attr-defined]
                    query=query,
                    output_dir=output_dir,
                    cache_dir=Path(str(body.get("cache_dir", "./research-agents/output/bojack/video_cache"))).expanduser(),
                    matches=int(body.get("matches", 3)),
                    frames_per_match=int(body.get("frames_per_match", 4)),
                    clip_padding_sec=float(body.get("clip_padding_sec", 0.8)),
                )
                self._send(HTTPStatus.OK, payload)
                return

            if self.path == "/extract/clip":
                video_path = Path(str(body.get("video_path", ""))).expanduser()
                if not video_path.exists():
                    episode_id = str(body.get("episode_id", "")).strip().upper()
                    video_path_value = None
                    gcs_uri = str(body.get("gcs_uri", "")).strip() or None
                    for episode in self.server.timeline_index.get("episodes", []):  # type: ignore[attr-defined]
                        if episode.get("episodeId") == episode_id and episode.get("videoPath"):
                            video_path_value = episode["videoPath"]
                            break
                        if episode.get("episodeId") == episode_id and episode.get("gcsUri"):
                            gcs_uri = str(episode["gcsUri"])
                            break
                    if not video_path_value and not gcs_uri:
                        raise FileNotFoundError(f"Could not resolve video for {episode_id or video_path}")
                    video_path = ensure_local_video(
                        video_path=video_path_value,
                        gcs_uri=gcs_uri,
                        cache_dir=Path(str(body.get("cache_dir", "./research-agents/output/bojack/video_cache"))).expanduser(),
                    )
                output_path = Path(str(body.get("output_path", "./tmp/bojack_clip.mp4"))).expanduser()
                clip_path = extract_clip(
                    video_path=video_path,
                    start_sec=float(body.get("start_sec", 0)),
                    end_sec=float(body.get("end_sec", 1)),
                    output_path=output_path,
                )
                self._send(HTTPStatus.OK, {"clipPath": clip_path})
                return

            self._send(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})
        except Exception as exc:
            self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def serve(index_path: Path, host: str, port: int) -> None:
    index = load_index(index_path)
    server = ThreadingHTTPServer((host, port), _TimelineHttpHandler)
    server.timeline_index = index  # type: ignore[attr-defined]
    print(json.dumps({"service": "bojack-timeline-tool", "host": host, "port": port, "index": str(index_path)}, indent=2))
    server.serve_forever()


def _split_int_list(raw: str) -> list[int]:
    values: list[int] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start_raw, end_raw = chunk.split("-", 1)
            start = int(start_raw)
            end = int(end_raw)
            values.extend(list(range(start, end + 1)))
        else:
            values.append(int(chunk))
    return sorted(set(values))


def _read_script_from_args(script_path: str | None, script_text: str | None) -> str:
    if script_text:
        return script_text
    if script_path:
        return Path(script_path).expanduser().read_text(encoding="utf-8")
    raise ValueError("Provide either --script-path or --script-text")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="BoJack subtitle index and retrieval tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    fetch = sub.add_parser("fetch-subs", help="Download BoJack subtitles with timestamps")
    fetch.add_argument("--output-dir", required=True)
    fetch.add_argument("--seasons", default="1-6")
    fetch.add_argument("--force", action="store_true")

    build = sub.add_parser("build-index", help="Build searchable subtitle index")
    build.add_argument("--subtitles-dir", required=True)
    build.add_argument("--output-index", required=True)
    build.add_argument("--episodes-dir")
    build.add_argument("--scripts-dir")
    build.add_argument("--gcs-prefix")
    build.add_argument("--max-window-cues", type=int, default=5)
    build.add_argument("--max-window-seconds", type=float, default=18.0)
    build.add_argument("--max-chars", type=int, default=320)

    lookup = sub.add_parser("lookup", help="Lookup one query against the subtitle index")
    lookup.add_argument("--index-path", required=True)
    lookup.add_argument("--query", required=True)
    lookup.add_argument("--top-k", type=int, default=12)
    lookup.add_argument("--episode-limit", type=int, default=6)

    match = sub.add_parser("match-script", help="Match a full essay script block-by-block")
    match.add_argument("--index-path", required=True)
    match.add_argument("--script-path")
    match.add_argument("--script-text")
    match.add_argument("--top-k-per-block", type=int, default=5)
    match.add_argument("--episode-limit", type=int, default=6)
    match.add_argument("--max-blocks", type=int, default=18)

    frames = sub.add_parser("retrieve-frames", help="Lookup a query and extract candidate frames")
    frames.add_argument("--index-path", required=True)
    frames.add_argument("--query", required=True)
    frames.add_argument("--output-dir", required=True)
    frames.add_argument("--cache-dir", default="research-agents/output/bojack/video_cache")
    frames.add_argument("--matches", type=int, default=3)
    frames.add_argument("--frames-per-match", type=int, default=4)
    frames.add_argument("--clip-padding-sec", type=float, default=0.8)

    clip = sub.add_parser("extract-clip", help="Extract an exact clip from a local episode file")
    clip.add_argument("--video-path")
    clip.add_argument("--index-path")
    clip.add_argument("--episode-id")
    clip.add_argument("--gcs-uri")
    clip.add_argument("--cache-dir", default="research-agents/output/bojack/video_cache")
    clip.add_argument("--start-sec", type=float, required=True)
    clip.add_argument("--end-sec", type=float, required=True)
    clip.add_argument("--output-path", required=True)

    service = sub.add_parser("serve", help="Run a lightweight local HTTP service")
    service.add_argument("--index-path", required=True)
    service.add_argument("--host", default="127.0.0.1")
    service.add_argument("--port", type=int, default=8765)

    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.cmd == "fetch-subs":
        report = fetch_subtitles(
            output_dir=Path(args.output_dir).expanduser(),
            seasons=_split_int_list(args.seasons),
            force=args.force,
        )
        print(json.dumps(report, indent=2))
        return

    if args.cmd == "build-index":
        report = build_index(
            subtitles_dir=Path(args.subtitles_dir).expanduser(),
            output_path=Path(args.output_index).expanduser(),
            episodes_dir=Path(args.episodes_dir).expanduser() if args.episodes_dir else None,
            scripts_dir=Path(args.scripts_dir).expanduser() if args.scripts_dir else None,
            gcs_prefix=args.gcs_prefix,
            max_window_cues=max(args.max_window_cues, 1),
            max_window_seconds=max(args.max_window_seconds, 2.0),
            max_chars=max(args.max_chars, 80),
        )
        print(json.dumps({
            "indexPath": str(Path(args.output_index).expanduser()),
            "episodeCount": report["episodeCount"],
            "episodesWithVideo": report["episodesWithVideo"],
            "episodesWithGcsUri": report["episodesWithGcsUri"],
            "generatedAt": report["generatedAt"],
        }, indent=2))
        return

    if args.cmd == "lookup":
        index = load_index(Path(args.index_path).expanduser())
        print(json.dumps(
            lookup_query(
                index,
                args.query,
                top_k=max(args.top_k, 1),
                episode_limit=max(args.episode_limit, 1),
            ),
            indent=2,
        ))
        return

    if args.cmd == "match-script":
        index = load_index(Path(args.index_path).expanduser())
        script_text = _read_script_from_args(args.script_path, args.script_text)
        print(json.dumps(
            match_script(
                index,
                script_text,
                top_k_per_block=max(args.top_k_per_block, 1),
                episode_limit=max(args.episode_limit, 1),
                max_blocks=max(args.max_blocks, 1),
            ),
            indent=2,
        ))
        return

    if args.cmd == "retrieve-frames":
        index = load_index(Path(args.index_path).expanduser())
        print(json.dumps(
            retrieve_frames(
                index,
                query=args.query,
                output_dir=Path(args.output_dir).expanduser(),
                cache_dir=Path(args.cache_dir).expanduser(),
                matches=max(args.matches, 1),
                frames_per_match=max(args.frames_per_match, 1),
                clip_padding_sec=max(args.clip_padding_sec, 0.0),
            ),
            indent=2,
        ))
        return

    if args.cmd == "extract-clip":
        video_path: Path | None = None
        if args.video_path:
            video_path = Path(args.video_path).expanduser()
        elif args.gcs_uri:
            video_path = ensure_local_video(
                video_path=None,
                gcs_uri=args.gcs_uri,
                cache_dir=Path(args.cache_dir).expanduser(),
            )
        elif args.index_path and args.episode_id:
            index = load_index(Path(args.index_path).expanduser())
            episode_id = str(args.episode_id).strip().upper()
            for episode in index.get("episodes", []):
                if episode.get("episodeId") == episode_id and episode.get("videoPath"):
                    video_path = Path(str(episode["videoPath"]))
                    break
                if episode.get("episodeId") == episode_id and episode.get("gcsUri"):
                    video_path = ensure_local_video(
                        video_path=None,
                        gcs_uri=str(episode["gcsUri"]),
                        cache_dir=Path(args.cache_dir).expanduser(),
                    )
                    break
        if not video_path:
            raise SystemExit("Could not resolve video path. Provide --video-path, --gcs-uri, or --index-path + --episode-id")
        print(json.dumps(
            {
                "clipPath": extract_clip(
                    video_path=video_path,
                    start_sec=args.start_sec,
                    end_sec=args.end_sec,
                    output_path=Path(args.output_path).expanduser(),
                )
            },
            indent=2,
        ))
        return

    if args.cmd == "serve":
        serve(
            index_path=Path(args.index_path).expanduser(),
            host=args.host,
            port=args.port,
        )
        return

    raise SystemExit(f"Unknown command: {args.cmd}")


if __name__ == "__main__":
    main()
