#!/usr/bin/env python3
"""
Bulk YouTube Transcript Puller
Uses yt-dlp to download subtitles/transcripts from YouTube videos.
Outputs .srt (timestamped) and .txt (clean text) files organized by channel.
"""

import subprocess
import os
import re
import sys
import json

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "youtube_transcripts")

# ---- VIDEO URLS TO PULL ----
# BoJack analysis channels + top video essayists
VIDEOS = [
    # --- BoJack Horseman Analysis Videos ---
    # Wisecrack - Philosophy of BoJack Horseman
    "https://www.youtube.com/watch?v=rORIDYHOFTQ",
    # Johnny 2 Cellos - The Inconsiderate Mr. Peanutbutter
    "https://www.youtube.com/watch?v=Kyl2MpNf1Yc",
    # Salari - The Most Depressing Cartoon Ever
    "https://www.youtube.com/watch?v=4a6WAzstGmA",
    # Sloan Stowe - The Sarah Lynn Problem
    "https://www.youtube.com/watch?v=6V0gS-csjag",
    # Mr Obsidian - Each Character's Fatal Flaw
    "https://www.youtube.com/watch?v=MWzIm5E5FHo",

    # --- Top Video Essayists (for hook/style study) ---
    # Like Stories of Old - most viewed
    "https://www.youtube.com/watch?v=w84uRYq0Uc8",
    # Pursuit of Wonder - Why Life Seems to Speed Up
    "https://www.youtube.com/watch?v=aIx2N-viNwY",
    # Nerdwriter - How Parasite Uses Architecture
    "https://www.youtube.com/watch?v=ma1rD2OP85c",
    # Super Eyepatch Wolf - Why Do We Find Things Creepy?
    "https://www.youtube.com/watch?v=PEikGKDVsCc",
    # The Take - BoJack's Diane
    "https://www.youtube.com/watch?v=eNxVR4v2gVk",
]


def srt_to_text(srt_path):
    """Convert .srt subtitle file to clean .txt (strip timestamps and numbering)."""
    if not os.path.exists(srt_path):
        return
    txt_path = srt_path.rsplit(".", 1)[0] + ".txt"
    lines = []
    with open(srt_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            # skip blank, numeric indices, timestamps
            if not line:
                continue
            if re.match(r"^\d+$", line):
                continue
            if re.match(r"\d{2}:\d{2}:\d{2}", line):
                continue
            # strip HTML tags from subs
            line = re.sub(r"<[^>]+>", "", line)
            if line:
                lines.append(line)
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  -> Cleaned text: {txt_path}")


def get_video_info(url):
    """Get video title and channel name without downloading."""
    try:
        result = subprocess.run(
            ["yt-dlp", "--skip-download", "--print", "%(channel)s|||%(title)s", url],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0 and "|||" in result.stdout.strip():
            channel, title = result.stdout.strip().split("|||", 1)
            return channel.strip(), title.strip()
    except Exception as e:
        print(f"  Warning: couldn't get info for {url}: {e}")
    return "unknown_channel", "unknown_video"


def sanitize(name):
    """Make a string filesystem-safe."""
    return re.sub(r'[<>:"/\\|?*]', '', name)[:100]


def download_transcript(url, output_dir):
    """Download subtitles for a single video using yt-dlp."""
    channel, title = get_video_info(url)
    channel_dir = os.path.join(output_dir, sanitize(channel))
    os.makedirs(channel_dir, exist_ok=True)

    safe_title = sanitize(title)
    print(f"\n[{channel}] {title}")
    print(f"  URL: {url}")

    # Try auto-generated subs first (en), then manual
    cmd = [
        "yt-dlp",
        "--skip-download",
        "--write-auto-sub",
        "--write-sub",
        "--sub-lang", "en",
        "--sub-format", "srt",
        "--convert-subs", "srt",
        "-o", os.path.join(channel_dir, f"{safe_title}.%(ext)s"),
        url
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            # Find the downloaded .srt file
            for f in os.listdir(channel_dir):
                if f.startswith(safe_title) and f.endswith(".srt"):
                    srt_path = os.path.join(channel_dir, f)
                    print(f"  -> Downloaded: {f}")
                    srt_to_text(srt_path)
                    return True
            print(f"  -> No subtitles found (video may not have English subs)")
        else:
            print(f"  -> Error: {result.stderr[:200]}")
    except subprocess.TimeoutExpired:
        print(f"  -> Timeout downloading subs")
    except Exception as e:
        print(f"  -> Error: {e}")
    return False


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Videos to process: {len(VIDEOS)}")
    print("=" * 60)

    success = 0
    for url in VIDEOS:
        if download_transcript(url, OUTPUT_DIR):
            success += 1

    print("\n" + "=" * 60)
    print(f"Done. {success}/{len(VIDEOS)} transcripts downloaded.")
    print(f"Files saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
