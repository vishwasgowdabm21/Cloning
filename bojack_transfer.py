import urllib.request
import re
import os
import subprocess
import urllib.parse

BASE_URL = "https://mirror.hep.gg/Plex/TV_Shows/BoJack%20Horseman/"
UPLOAD_SCRIPT = "/root/telegram_pipeline/upload_to_telegram.sh"

def get_links(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req) as res:
            html = res.read().decode("utf-8")
            return re.findall(r'href="([^"]+)"', html)
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return []

def main():
    print("Starting BoJack Transfer Pipeline...")
    for season in sorted([L for L in get_links(BASE_URL) if L.startswith("Season")]):
        season_url = BASE_URL + season
        print(f"\n--- {urllib.parse.unquote(season).strip('/')} ---")
        for file in sorted([L for L in get_links(season_url) if L.endswith((".mp4", ".mkv"))]):
            file_url = season_url + file
            fname = urllib.parse.unquote(file).split("/")[-1]
            local_path = os.path.join("/root/telegram_pipeline", fname)
            print(f"Downloading {fname}...")
            
            # Extract metadata from filename
            caption = fname
            match = re.search(r'S(\d+)E(\d+)\s+-\s+(.*?)(?=\s+Bluray|\s+1080p|\.mkv|\.mp4)', fname, re.IGNORECASE)
            if match:
                s, e, t = match.groups()
                # Clean up repeated show name in title if present
                t = re.sub(r'^BoJack Horseman\s*-\s*', '', t).strip()
                caption = f"#BoJackHorseman #Season{s}\n📺 **BoJack Horseman: S{s}E{e}**\n🎬 {t}\n\n*Transferred securely via OpenClaw Pipeline*"

            try:
                subprocess.run(["wget", "-c", "-q", "--show-progress", "-O", local_path, file_url], check=True)
                print(f"Uploading {fname} to Telegram...")
                subprocess.run([UPLOAD_SCRIPT, local_path, "--caption", caption], check=True)
                if os.path.exists(local_path):
                    os.remove(local_path)
            except Exception as e:
                print(f"Error on {fname}: {e}")

if __name__ == "__main__":
    main()
