import os
import requests

images = {
    "trump": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/56/Donald_Trump_official_portrait.jpg/640px-Donald_Trump_official_portrait.jpg",
    "clinton": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d3/Bill_Clinton.jpg/640px-Bill_Clinton.jpg",
    "musk": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cb/Elon_Musk_Royal_Society_crop.jpg/640px-Elon_Musk_Royal_Society_crop.jpg",
    "fbi": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ad/J._Edgar_Hoover_Building_in_Washington%2C_D.C..jpg/640px-J._Edgar_Hoover_Building_in_Washington%2C_D.C..jpg"
}

out_dir = "/Users/akshaye/Documents/Claw Bot/epstein-video/public/assets/generated/vips"
os.makedirs(out_dir, exist_ok=True)

headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

for name, url in images.items():
    try:
        r = requests.get(url, headers=headers)
        if r.status_code == 200:
            with open(os.path.join(out_dir, f"{name}.jpg"), "wb") as f:
                f.write(r.content)
            print(f"Downloaded {name}")
        else:
            print(f"Failed to download {name}: HTTP {r.status_code}")
    except Exception as e:
        print(f"Failed to download {name}: {e}")
