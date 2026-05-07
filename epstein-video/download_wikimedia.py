import os
import urllib.request

images = {
    "trump": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/56/Donald_Trump_official_portrait.jpg/1200px-Donald_Trump_official_portrait.jpg",
    "clinton": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d3/Bill_Clinton.jpg/1200px-Bill_Clinton.jpg",
    "fbi": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ad/J._Edgar_Hoover_Building_in_Washington%2C_D.C..jpg/1200px-J._Edgar_Hoover_Building_in_Washington%2C_D.C..jpg",
    "epstein": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Jeffrey_Epstein_at_Harvard.jpg/1200px-Jeffrey_Epstein_at_Harvard.jpg",
    "wexner": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/91/Leslie_Wexner_2017.jpg/1200px-Leslie_Wexner_2017.jpg"
}

out_dir = "/Users/akshaye/Documents/Claw Bot/epstein-video/public/assets/generated/"
os.makedirs(out_dir, exist_ok=True)

for name, url in images.items():
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36'})
    try:
        with urllib.request.urlopen(req) as response:
            with open(os.path.join(out_dir, f"{name}.jpg"), 'wb') as f:
                f.write(response.read())
        print(f"Downloaded {name}.jpg")
    except Exception as e:
        print(f"Failed {name}: {e}")
