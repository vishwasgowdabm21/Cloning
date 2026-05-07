#!/usr/bin/env python3
"""
AI Image Analyzer using NVIDIA Llama 3.2 Vision
Analyzes images and provides editorial suggestions for video placement
"""
import json
import os
import urllib.request
from typing import TypedDict, List
from pathlib import Path
import base64

NVIDIA_KEY = os.getenv("NVIDIA_API_KEY")

def encode_image(image_path: str) -> str:
    """Encode image to base64 for API"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def analyze_image_with_nvidia(image_path: str, context: str) -> dict:
    """Use NVIDIA Llama 3.2 Vision to analyze an image"""
    if not NVIDIA_KEY:
        print("Set NVIDIA_API_KEY!")
        return {}
    
    image_b64 = encode_image(image_path)
    image_name = Path(image_path).name
    
    prompt = f"""You are a video editor analyzing an image for a documentary about Jeffrey Epstein.
The documentary explores the psychology of why powerful people enabled Epstein's crimes.

CONTEXT FROM SCRIPT:
{context}

Analyze this image and return JSON with:
{{
    "suitable_for_documentary": true/false,
    "what_is_shown": "description of the image content",
    "emotional_tone": "e.g., ominous, authoritative, disturbing, neutral",
    "suggested_placement": "timestamp or scene where this would work best",
    "confidence": 0.0-1.0
}}

Only output valid JSON, no markdown."""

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
        "temperature": 0.3,
        "max_tokens": 512
    }
    
    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {NVIDIA_KEY}",
            "Content-Type": "application/json"
        }
    )
    
    print(f"Analyzing {image_name}...")
    try:
        with urllib.request.urlopen(req) as response:
            res_json = json.loads(response.read().decode("utf-8"))
            content = res_json["choices"][0]["message"]["content"]
            return json.loads(content)
    except Exception as e:
        print(f"Error analyzing {image_name}: {e}")
        return {}

def analyze_images_in_folder(folder: str, script_context: str, output_file: str = "image_analysis.json"):
    """Analyze all images in a folder and save results"""
    image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    images = [f for f in Path(folder).iterdir() if f.suffix.lower() in image_extensions]
    
    results = {}
    for img_path in images:
        result = analyze_image_with_nvidia(str(img_path), script_context)
        results[img_path.name] = result
    
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)
    
    print(f"\nAnalysis saved to {output_file}")
    print(f"Analyzed {len(images)} images")
    return results

if __name__ == "__main__":
    script_context = """
    - Introduction about 200 powerful people who knew about Epstein
    - Milgram experiment: 65% obeyed authority to administer severe shocks
    - Manhattan townhouse dinner party 2011 with elites
    - Reddit investigators exposing the network
    - Key figures: Trump, Clinton, Musk, FBI, Wexner
    - The banality of evil - Hannah Arendt
    """
    
    results = analyze_images_in_folder(
        "public/assets/generated",
        script_context,
        "src/assets/image_analysis.json"
    )
    
    for img, data in results.items():
        print(f"\n{img}:")
        print(f"  Suitable: {data.get('suitable_for_documentary')}")
        print(f"  What: {data.get('what_is_shown')}")
        print(f"  Tone: {data.get('emotional_tone')}")
