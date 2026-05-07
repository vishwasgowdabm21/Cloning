#!/usr/bin/env python3
"""
BoJack Horseman Episode Script Downloader v4 (OpenSubtitles REST)
Uses opensubtitles.org to download English subtitles for ALL episodes.
Extracts the text to plain text scripts.
"""

import os
import re
import time
import json
import gzip
import urllib.request
from io import BytesIO

OUTPUT_DIR = "bojack_scripts_os"
IMDB_ID = "3398228" # BoJack Horseman

# Episodes per season
EPISODE_COUNTS = {
    1: 12,
    2: 12,
    3: 12,
    4: 12,
    5: 12,
    6: 16,
}

def srt_to_text(srt_text):
    """Convert .srt subtitle text to clean plain text."""
    lines = []
    for line in srt_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if re.match(r"^\d+$", line):
            continue
        if re.match(r"\d{2}:\d{2}:\d{2}", line):
            continue
        # Strip simple HTML
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            lines.append(line)
    return "\n".join(lines)


def download_episode(season, episode):
    url = f"https://rest.opensubtitles.org/search/episode-{episode}/imdbid-{IMDB_ID}/season-{season}/sublanguageid-eng"
    req = urllib.request.Request(url, headers={
        "User-Agent": "TemporaryUserAgent"
    })
    
    try:
        with urllib.request.urlopen(req) as res:
            data = json.loads(res.read().decode('utf-8'))
            if not data:
                return False, "No results"
            
            # Sort by rating or downloads
            best_sub = sorted(data, key=lambda x: int(x.get('SubDownloadsCnt', 0)), reverse=True)[0]
            dl_url = best_sub.get('SubDownloadLink')
            
            # Download the gz file
            dl_req = urllib.request.Request(dl_url, headers={"User-Agent": "TemporaryUserAgent"})
            with urllib.request.urlopen(dl_req) as dl_res:
                gzipped_content = dl_res.read()
                srt_content = gzip.GzipFile(fileobj=BytesIO(gzipped_content)).read().decode('utf-8', errors='ignore')
                
                txt_content = srt_to_text(srt_content)
                
                season_dir = os.path.join(OUTPUT_DIR, f"Season_{season}")
                os.makedirs(season_dir, exist_ok=True)
                
                movie_name = best_sub.get('MovieName', f"Episode_{episode}").replace("/", "-").replace('"', '')
                filename = f"S{season:02d}E{episode:02d} - {movie_name}.txt"
                filepath = os.path.join(season_dir, filename)
                
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(f"# {movie_name}\n\n{txt_content}")
                
                return True, filepath
                
    except Exception as e:
        return False, str(e)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print("BoJack Horseman Script Downloader (OpenSubtitles)")
    print("=" * 60)
    
    total = 0
    total_episodes = sum(EPISODE_COUNTS.values())
    
    for season, count in EPISODE_COUNTS.items():
        print(f"\n--- Season {season} ---")
        for episode in range(1, count + 1):
            print(f"  [GET] S{season:02d}E{episode:02d}")
            success, result = download_episode(season, episode)
            if success:
                print(f"        -> Saved: {os.path.basename(result)}")
                total += 1
            else:
                print(f"        -> Error: {result}")
            time.sleep(1) # respectful delay to not get blocked
            
    print("\n" + "=" * 60)
    print(f"Done. Downloaded {total}/{total_episodes} scripts.")

if __name__ == "__main__":
    main()
