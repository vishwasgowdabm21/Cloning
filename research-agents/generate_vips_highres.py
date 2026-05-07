import os, requests, base64

api_key = os.getenv("NVIDIA_API_KEY")
if not api_key:
    raise ValueError("Missing API key")

invoke_url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell"
headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

prompts = {
    "trump.jpg": "A tall man with a messy blonde comb-over and red tie standing at a podium, realistic 8k, journalistic photography",
    "clinton.jpg": "A tall man with silver hair in a dark suit standing at a podium, realistic 8k, journalistic photography",
    "fbi.jpg": "FBI headquarters building establishing shot, overcast day, realistic 4k, documentary style",
    "musk.jpg": "A modern tech billionaire with short dark hair in a sleek black t-shirt standing confidently at a product launch, realistic 8k, journalistic photography"
}

out_dir = "../epstein-video/public/assets/generated/vips"

for filename, prompt in prompts.items():
    # Attempt 1024 x 1024 for highest resolution, 
    # but I want to use aspect_ratio if supported, flux usually maps closest to w/h
    # Let's try 1024 x 576. If that fails, fallback to 1024x1024.
    payload = {
        "prompt": prompt,
        "seed": 42
    }
    print(f"Generating {filename}...")
    res = requests.post(invoke_url, headers=headers, json=payload)
    if res.status_code == 200:
        data = res.json()
        if "data" in data and len(data["data"]) > 0:
            b64 = data["data"][0]["b64_json"]
            img_data = base64.b64decode(b64)
            with open(os.path.join(out_dir, filename), "wb") as f:
                f.write(img_data)
            print(f"Saved {filename}")
        else:
            print(f"Failed {filename}: Unexpected JSON structure {data}")
    else:
        print(f"Failed {filename}: HTTP {res.status_code} {res.text}")
