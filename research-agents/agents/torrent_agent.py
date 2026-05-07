"""
Torrent Agent — Show Library Loader
Downloads .torrent content directly to GCP/Azure storage at full speed using aria2c,
then builds a subtitle index for the show, making it "locked and loaded" for video essays.

Requirements:
  apt-get install aria2 ffmpeg  (or brew install aria2 ffmpeg on Mac)
  pip install google-cloud-storage

Usage:
  python torrent_agent.py --torrent /path/to/show.torrent --show "bojack" --dest gcs://bucket/shows/
  python torrent_agent.py --magnet "magnet:?xt=..." --show "sopranos" --dest /media/shows/
  python torrent_agent.py --show "bojack" --status   # Check readiness

NOTE: Only use with content you own rights to. This tool does not condone piracy.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parents[2]
SHOW_LIBRARY_DIR = ROOT_DIR / "show_library"
SHOW_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".m4v", ".avi"}
SUBTITLE_EXTS = {".srt", ".ass", ".vtt"}


@dataclass
class ShowStatus:
    name: str
    slug: str
    status: str           # "downloading" | "indexing" | "ready" | "error"
    progress_pct: float
    total_episodes: int
    indexed_episodes: int
    total_size_gb: float
    download_speed_mbps: float
    destination: str
    started_at: str
    finished_at: Optional[str]
    error: Optional[str]
    seasons: dict = field(default_factory=dict)  # {season: [episode_slugs]}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", name.lower().strip())


def _show_state_path(show_slug: str) -> Path:
    return SHOW_LIBRARY_DIR / show_slug / "status.json"


def load_show_status(show_slug: str) -> Optional[ShowStatus]:
    path = _show_state_path(show_slug)
    if not path.exists():
        return None
    with open(path) as f:
        data = json.load(f)
    return ShowStatus(**data)


def save_show_status(status: ShowStatus):
    path = _show_state_path(status.slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(asdict(status), f, indent=2)


def _check_aria2():
    if not shutil.which("aria2c"):
        print("[TorrentAgent] ✗ aria2c not found.")
        print("  Install: sudo apt-get install aria2  or  brew install aria2")
        sys.exit(1)


def _check_ffmpeg():
    if not shutil.which("ffmpeg"):
        print("[TorrentAgent] ⚠ ffmpeg not found. Frame extraction will fail.")
        print("  Install: sudo apt-get install ffmpeg  or  brew install ffmpeg")


def download_torrent(
    show_name: str,
    torrent_path: Optional[str] = None,
    magnet_uri: Optional[str] = None,
    destination: str = "",
    seed_time_minutes: int = 0,
) -> ShowStatus:
    """
    Download a torrent using aria2c at full speed.
    Streams directly to destination (local path or mounted GCS/Azure bucket).
    """
    _check_aria2()
    _check_ffmpeg()

    if not torrent_path and not magnet_uri:
        raise ValueError("Provide either --torrent or --magnet")

    slug = _slug(show_name)
    dest = Path(destination) if destination else SHOW_LIBRARY_DIR / slug / "media"
    dest.mkdir(parents=True, exist_ok=True)

    status = ShowStatus(
        name=show_name,
        slug=slug,
        status="downloading",
        progress_pct=0.0,
        total_episodes=0,
        indexed_episodes=0,
        total_size_gb=0.0,
        download_speed_mbps=0.0,
        destination=str(dest),
        started_at=datetime.utcnow().isoformat(),
        finished_at=None,
        error=None,
    )
    save_show_status(status)

    # Build aria2c command
    cmd = [
        "aria2c",
        "--dir", str(dest),
        "--max-connection-per-server=16",  # max parallelism per server
        "--split=16",                       # split each file into 16 parts
        "--min-split-size=1M",
        "--max-concurrent-downloads=5",
        "--file-allocation=none",           # faster start
        "--continue=true",
        "--seed-time=0" if seed_time_minutes == 0 else f"--seed-time={seed_time_minutes}",
        "--bt-enable-lpd=true",
        "--bt-max-peers=100",
        "--bt-tracker-interval=30",
        "--console-log-level=notice",
        "--summary-interval=10",
    ]

    if torrent_path:
        cmd.append(torrent_path)
    elif magnet_uri:
        cmd.append(magnet_uri)

    print(f"[TorrentAgent] Starting download: {show_name}")
    print(f"[TorrentAgent] Destination: {dest}")
    print(f"[TorrentAgent] Command: {' '.join(cmd[:6])} ...")

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue

            # Parse aria2c progress lines: [#xxxxxx XXXXMIB/XXXXMIB(XX%) CN:XX DL:XXXXKIB]
            progress_match = re.search(r"\((\d+)%\)", line)
            speed_match = re.search(r"DL:(\d+(?:\.\d+)?)(K|M)iB", line)

            if progress_match:
                status.progress_pct = float(progress_match.group(1))
            if speed_match:
                speed_val = float(speed_match.group(1))
                unit = speed_match.group(2)
                status.download_speed_mbps = (speed_val / 1024) if unit == "K" else speed_val / 8
            if progress_match or speed_match:
                save_show_status(status)
                print(f"\r[TorrentAgent] {status.progress_pct:.1f}% @ {status.download_speed_mbps:.1f} MB/s", end="", flush=True)

        proc.wait()
        if proc.returncode != 0:
            raise subprocess.CalledProcessError(proc.returncode, cmd)

    except subprocess.CalledProcessError as e:
        status.status = "error"
        status.error = str(e)
        save_show_status(status)
        print(f"\n[TorrentAgent] ✗ Download failed: {e}")
        return status

    print(f"\n[TorrentAgent] ✓ Download complete: {dest}")
    status.progress_pct = 100.0
    status.status = "indexing"
    status.download_speed_mbps = 0.0
    save_show_status(status)

    # Auto-index after download
    return build_subtitle_index(show_name, media_dir=str(dest))


def build_subtitle_index(show_name: str, media_dir: Optional[str] = None) -> ShowStatus:
    """
    Scan all video + subtitle files in the show directory,
    build a searchable subtitle_index.json, and mark show as ready.
    """
    slug = _slug(show_name)
    show_dir = SHOW_LIBRARY_DIR / slug
    media_path = Path(media_dir) if media_dir else show_dir / "media"

    status = load_show_status(slug) or ShowStatus(
        name=show_name, slug=slug, status="indexing",
        progress_pct=100.0, total_episodes=0, indexed_episodes=0,
        total_size_gb=0.0, download_speed_mbps=0.0,
        destination=str(media_path),
        started_at=datetime.utcnow().isoformat(),
        finished_at=None, error=None,
    )
    status.status = "indexing"
    save_show_status(status)

    print(f"[TorrentAgent] Building subtitle index for: {show_name}")

    # Find all video files and pair with subtitles
    video_files = sorted(media_path.rglob("*"))
    video_files = [f for f in video_files if f.suffix.lower() in VIDEO_EXTS]

    index_entries = []
    indexed = 0
    seasons: dict[str, list[str]] = {}
    total_size = 0

    for video in video_files:
        total_size += video.stat().st_size

        # Detect episode
        ep_match = re.search(r"[Ss](\d+)[Ee](\d+)", video.name)
        episode_slug = None
        season_num = None
        if ep_match:
            s, e = ep_match.group(1).zfill(2), ep_match.group(2).zfill(2)
            episode_slug = f"S{s}E{e}"
            season_num = f"Season {int(s)}"

        # Find matching subtitle file
        srt_path = None
        for ext in [".en.srt", ".srt", ".en.ass", ".ass", ".vtt"]:
            candidate = video.with_suffix("").with_suffix(ext)
            if candidate.exists():
                srt_path = candidate
                break

        # Also check for .srt in same directory with similar name
        if not srt_path:
            stem = video.stem
            for f in video.parent.iterdir():
                if f.suffix.lower() in SUBTITLE_EXTS and stem[:10] in f.stem:
                    srt_path = f
                    break

        if srt_path:
            entries = _parse_srt_file(srt_path, episode_slug, str(video))
            index_entries.extend(entries)
            indexed += 1
            print(f"  [indexed] {episode_slug or video.name}: {len(entries)} subtitle lines")
        else:
            print(f"  [no srt]  {episode_slug or video.name}")

        if season_num and episode_slug:
            seasons.setdefault(season_num, []).append(episode_slug)

    # Save index
    show_dir.mkdir(parents=True, exist_ok=True)
    index_path = show_dir / "subtitle_index.json"
    with open(index_path, "w") as f:
        json.dump(index_entries, f)

    status.status = "ready"
    status.total_episodes = len(video_files)
    status.indexed_episodes = indexed
    status.total_size_gb = total_size / (1024 ** 3)
    status.finished_at = datetime.utcnow().isoformat()
    status.seasons = seasons
    save_show_status(status)

    print(f"\n[TorrentAgent] ✓ {show_name} is LOCKED AND LOADED")
    print(f"  Episodes: {indexed}/{len(video_files)} indexed")
    print(f"  Subtitle entries: {len(index_entries)}")
    print(f"  Size: {status.total_size_gb:.1f} GB")
    print(f"  Index: {index_path}")

    return status


def _parse_srt_file(srt_path: Path, episode: Optional[str], video_path: str) -> list[dict]:
    """Parse .srt into timestamped entries for the index."""
    entries = []
    try:
        content = srt_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return []

    blocks = re.split(r"\n\n+", content.strip())
    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        time_match = re.match(
            r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})",
            lines[1] if len(lines) > 1 else "",
        )
        if not time_match:
            continue
        h, m, s, ms = (int(time_match.group(i)) for i in range(1, 5))
        start_sec = h * 3600 + m * 60 + s + ms / 1000.0
        text = " ".join(lines[2:]).strip()
        text = re.sub(r"<[^>]+>", "", text).strip()
        text = re.sub(r"\{[^}]+\}", "", text).strip()  # strip .ass tags
        if not text or len(text) < 3:
            continue
        entries.append({
            "episode": episode,
            "video_path": video_path,
            "start_sec": start_sec,
            "text": text,
            "text_lower": text.lower(),
        })
    return entries


def list_shows() -> list[ShowStatus]:
    """List all shows in the library with their status."""
    shows = []
    for status_file in SHOW_LIBRARY_DIR.rglob("status.json"):
        try:
            with open(status_file) as f:
                data = json.load(f)
            shows.append(ShowStatus(**data))
        except Exception:
            pass
    return sorted(shows, key=lambda s: s.name)


def print_library():
    shows = list_shows()
    if not shows:
        print("[ShowLibrary] Empty. Add shows with: python torrent_agent.py --torrent <file> --show <name>")
        return

    print("\n📺 SHOW LIBRARY\n" + "=" * 60)
    for s in shows:
        icon = {"ready": "✅", "downloading": "⬇️ ", "indexing": "🔍", "error": "❌"}.get(s.status, "❓")
        print(f"{icon} {s.name:<30} {s.status:<12} {s.total_size_gb:.1f}GB  {s.indexed_episodes}/{s.total_episodes} eps")
        if s.status == "downloading":
            print(f"    Progress: {s.progress_pct:.0f}% @ {s.download_speed_mbps:.1f} MB/s")
        if s.error:
            print(f"    Error: {s.error}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Torrent Agent — Show Library Manager")
    parser.add_argument("--torrent", help="Path to .torrent file")
    parser.add_argument("--magnet", help="Magnet URI")
    parser.add_argument("--show", help="Show name (e.g. 'bojack' or 'The Sopranos')")
    parser.add_argument("--dest", default="", help="Download destination (local path or GCS mount)")
    parser.add_argument("--index-only", help="Path to already-downloaded media dir to just index")
    parser.add_argument("--status", action="store_true", help="Show library status")
    parser.add_argument("--seed-time", type=int, default=0, help="Minutes to seed after download (default: 0)")
    args = parser.parse_args()

    if args.status:
        print_library()
    elif args.index_only and args.show:
        result = build_subtitle_index(args.show, media_dir=args.index_only)
        print(f"\nStatus: {result.status}")
    elif (args.torrent or args.magnet) and args.show:
        result = download_torrent(
            show_name=args.show,
            torrent_path=args.torrent,
            magnet_uri=args.magnet,
            destination=args.dest,
            seed_time_minutes=args.seed_time,
        )
        print(f"\nFinal status: {result.status}")
    else:
        parser.print_help()
