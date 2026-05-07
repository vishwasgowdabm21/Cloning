#!/usr/bin/env python3
"""
Smart AI Director v2 - Uses NVIDIA Vision to analyze images and make editorial decisions
"""
import json
import os
import urllib.request
from pathlib import Path
import base64

NVIDIA_KEY = os.getenv("NVIDIA_API_KEY")

def encode_image(image_path: str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def identify_image(image_path: str) -> str:
    """Use NV-CLIP or Vision to identify what's in the image"""
    if not NVIDIA_KEY:
        return "unknown"
    
    image_b64 = encode_image(image_path)
    image_name = Path(image_path).name
    
    prompt = """Identify who or what is in this image. Be specific.
If it's a person, give their name if recognizable.
If it's a building, name it.
If it's an event, describe it.
Output ONLY a one-line description, nothing else."""

    payload = {
        "model": "meta/llama-3.2-90b-vision-instruct",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                    {"type": "text", "text": prompt}
                ]
            }
        ],
        "temperature": 0.1,
        "max_tokens": 64
    }
    
    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {NVIDIA_KEY}",
            "Content-Type": "application/json"
        }
    )
    
    try:
        with urllib.request.urlopen(req) as response:
            res_json = json.loads(response.read().decode("utf-8"))
            return res_json["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"Error identifying {image_name}: {e}")
        return "unknown"

def scan_and_identify_images(folder: str) -> dict:
    """Scan folder and identify all images using AI"""
    image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    images = [f for f in Path(folder).iterdir() if f.suffix.lower() in image_extensions]
    
    identified = {}
    for img_path in images:
        print(f"Identifying: {img_path.name}...")
        description = identify_image(str(img_path))
        identified[img_path.name] = description
    
    return identified

def smart_direct(identified_images: dict, script_context: str) -> dict:
    """Make editorial decisions based on identified images"""
    if not NVIDIA_KEY:
        print("Set NVIDIA_API_KEY!")
        return {}
    
    images_list = "\n".join([f"- {name}: {desc}" for name, desc in identified_images.items()])
    
    prompt = f"""You are a master documentary director. Based on the identified images and script context, 
decide where to place them in the video.

IDENTIFIED IMAGES:
{images_list}

SCRIPT TIMESTAMPS AND CONTENT:
{script_context}

Return JSON with:
{{
    "fast_cuts": [
        {{"timestamp_sec": float, "duration_sec": 1.0-2.0, "image_src": "filename", "reason": "why this image here"}}
    ],
    "enhanced_tickers": [
        {{"timestamp_sec": float, "duration_sec": 3.0, "headline": "text", "subheadline": "context", "source_image": "filename"}}
    ]
}}

Rules:
- Match images to script moments where they make sense
- Fast cuts: 1-2 seconds max for impact
- Only use images that actually match the content
- Return ONLY valid JSON"""

    payload = {
        "model": "meta/llama-3.3-70b-instruct",
        "messages": [
            {"role": "system", "content": "You are a JSON-only video director."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
        "max_tokens": 2048
    }
    
    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {NVIDIA_KEY}",
            "Content-Type": "application/json"
        }
    )
    
    print("Making smart editorial decisions...")
    with urllib.request.urlopen(req) as response:
        res_json = json.loads(response.read().decode("utf-8"))
        content = res_json["choices"][0]["message"]["content"]
        content = content.replace("```json", "").replace("```", "").strip()
        return json.loads(content)

def main():
    # Load script context
    with open("src/assets/audio/timestamps.json", "r") as f:
        ts_data = json.load(f)
    
    segments = ts_data.get("segments", [])
    context_lines = []
    for s in segments[:30]:  # First 30 segments for context
        context_lines.append(f"[{round(s['start'], 1)}s] {s['text'].strip()[:100]}")
    script_context = "\n".join(context_lines)
    
    # Scan and identify images in generated folder
    print("=== Scanning and identifying images ===")
    identified = scan_and_identify_images("public/assets/generated")
    
    # Save identification results
    with open("src/assets/image_identification.json", "w") as f:
        json.dump(identified, f, indent=2)
    print(f"\nSaved identification to image_identification.json")
    
    # Make smart editorial decisions
    print("\n=== Making editorial decisions ===")
    decisions = smart_direct(identified, script_context)
    
    with open("src/assets/audio/smart_ai_decisions.json", "w") as f:
        json.dump(decisions, f, indent=2)
    
    print(f"\nDecisions saved!")
    print(f"Fast cuts: {len(decisions.get('fast_cuts', []))}")
    print(f"Enhanced tickers: {len(decisions.get('enhanced_tickers', []))}")

if __name__ == "__main__":
    main()
