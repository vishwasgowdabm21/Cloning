import json
import os
import urllib.request
from typing import TypedDict, List
from pathlib import Path

NVIDIA_KEY = os.getenv("NVIDIA_API_KEY")

class DirectorResponse(TypedDict):
    fast_cuts: List[dict]
    news_tickers: List[dict]

def main():
    if not NVIDIA_KEY:
        print("Set NVIDIA_API_KEY!")
        return

    # Load timestamps
    with open("src/assets/audio/timestamps.json", "r") as f:
        ts_data = json.load(f)
    
    # Just grab segments to send as context
    segments = ts_data.get("segments", [])
    context_lines = []
    
    # Chunk them to save token space while keeping timestamps
    for s in segments:
        context_lines.append(f"[{round(s['start'], 1)} - {round(s['end'], 1)}] {s['text'].strip()}")
    
    script_context = "\n".join(context_lines)

    prompt = f"""You are a master documentary director using AI to execute intelligent editorial judgment.
Analyze the following timestamped video essay script.

We have the following visual components we want to intelligently inject into the video based on the script:
1. FastCutImage: Fast, high-impact inserts of famous people or concepts mentioned (e.g., Donald Trump, Bill Clinton, Elon Musk (tech billionaire), FBI). 
2. NewsTicker: A lower-third "news telecast" style element to highlight important numbers, times, or places (e.g., "1961", "13 MONTHS", "200 POWERFUL PEOPLE", "65% OF SUBJECTS", "50,000 UPVOTES").

Choose the absolute best moments to inject these.
Return pure JSON only in the following format:
{{
  "fast_cuts": [
    {{"timestamp_sec": float, "duration_sec": 1.5, "image_src": "trump.jpg|clinton.jpg|musk.jpg|fbi.jpg"}},
    ...
  ],
  "news_tickers": [
    {{"timestamp_sec": float, "duration_sec": 3.0, "headline": "SHORT HEADLINE", "subheadline": "Contextual detail"}}
  ]
}}

Rules:
- Do NOT output any markdown blocks (No ```json ... ```). Output the raw JSON string directly.
- Pick exact timestamps based on when the words are spoken in the script.
- Keep fast cuts short (0.5 to 1.5 seconds) and only for Trump, Clinton, Musk, and FBI (use placeholder JPG names as noted above). 
- NewsTicker duration should be 3-5 seconds. Put about 5-8 tickers across the script.
- Return ONLY valid JSON.

SCRIPT:
{script_context}
"""

    data = {
        "model": "meta/llama-3.3-70b-instruct",
        "messages": [
            {"role": "system", "content": "You are a master JSON-only video director."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.2,
        "max_tokens": 2048
    }

    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(data).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {NVIDIA_KEY}",
            "Content-Type": "application/json"
        }
    )

    print("Asking NVIDIA NIM for intelligent editorial decisions...")
    with urllib.request.urlopen(req) as response:
        res_json = json.loads(response.read().decode("utf-8"))
        content = res_json["choices"][0]["message"]["content"]
        
        # Cleanup
        content = content.replace("```json", "").replace("```", "").strip()
        
        decisions = json.loads(content)
        
        with open("src/assets/audio/ai_director_decisions.json", "w") as out:
            json.dump(decisions, out, indent=2)
        
        print(f"Decisions saved! Generated {len(decisions.get('fast_cuts', []))} cuts and {len(decisions.get('news_tickers', []))} tickers.")

if __name__ == "__main__":
    main()
