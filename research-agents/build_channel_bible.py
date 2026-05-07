#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys

from dotenv import load_dotenv
from openai import OpenAI

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from claw_memory import MemoryStore


def parse_args():
    parser = argparse.ArgumentParser(description="Generate a channel bible from creator intel.")
    parser.add_argument("--creator", default="", help="Creator profile id or creator name")
    parser.add_argument("--channel-name", default="", help="Target channel bible name")
    return parser.parse_args()


def extract_json_block(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found in model output")
    return json.loads(text[start : end + 1])


def main():
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
    args = parse_args()
    memory = MemoryStore()

    creators = memory.list_collection("creator_profiles", limit=30)
    creator = None
    if args.creator:
        for candidate in creators:
            creator_name = candidate.get("creator", "")
            if args.creator.lower() in candidate.get("id", "").lower() or args.creator.lower() in creator_name.lower():
                creator = candidate
                break
    elif creators:
        creator = creators[0]

    if not creator:
        raise SystemExit("No creator profile found to build a channel bible from.")

    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise SystemExit("NVIDIA_API_KEY missing")

    model = os.getenv("NVIDIA_NIM_MODEL", "meta/llama-3.3-70b-instruct")
    base_url = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
    client = OpenAI(api_key=api_key, base_url=base_url)

    learned_rules = [item["rule"] for item in memory.list_collection("learned_rules", limit=12)]
    active_brief = memory.get_singleton("active_brief") or {}

    prompt = f"""You are designing a CHANNEL BIBLE for a YouTube automation second brain.

This is not generic brand strategy. It is operating doctrine for a high-agency creator system.

Use the creator intelligence below plus the operator lessons to generate a channel bible JSON object with these keys:
- name
- thesis
- voice
- current_experiment
- guardrails (array of short strings)

Make it sharp, useful, and operational. Do not write vague inspirational garbage.
Guardrails should be specific enough to guide script, title, thumbnail, and structure decisions.

ACTIVE BRIEF:
{json.dumps(active_brief, ensure_ascii=False, indent=2)}

LEARNED RULES:
{json.dumps(learned_rules, ensure_ascii=False, indent=2)}

CREATOR INTEL:
{json.dumps(creator, ensure_ascii=False, indent=2)}

If the target channel name is provided, use it. Otherwise infer from context.
Target channel name: {args.channel_name or creator.get("creator", "New Channel")}

Return JSON only.
"""

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        max_tokens=1200,
    )
    payload = extract_json_block(response.choices[0].message.content or "")
    if args.channel_name:
        payload["name"] = args.channel_name
    stored = memory.upsert_channel_bible(payload)
    print(json.dumps(stored, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
