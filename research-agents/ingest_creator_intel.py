#!/usr/bin/env python3
import argparse
import asyncio
import json
import os
import sys

from dotenv import load_dotenv

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

RESEARCH_DIR = os.path.join(ROOT_DIR, "research-agents")
if RESEARCH_DIR not in sys.path:
    sys.path.insert(0, RESEARCH_DIR)

load_dotenv(os.path.join(RESEARCH_DIR, ".env"))

from agents.youtube_agent import YouTubeAgent
from utils.storage import ResultStore


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest creator intelligence into shared memory.")
    parser.add_argument("--creator-url", default="")
    parser.add_argument("--video-url", default="")
    parser.add_argument("--label", default="Creator Intel Intake")
    parser.add_argument("--max-videos", type=int, default=12)
    parser.add_argument("--keyword", action="append", default=[])
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    topic = args.label.strip() or args.creator_url or args.video_url or "Creator Intel Intake"
    output_dir = os.path.join(ROOT_DIR, "dashboard", "data", "creator_ingest")
    store = ResultStore(output_dir, topic)
    config = {
        "topic": topic,
        "youtube_channels": [args.creator_url] if args.creator_url else [],
        "youtube_creator_seeds": [args.creator_url] if args.creator_url else [],
        "youtube_videos": [args.video_url] if args.video_url else [],
        "max_videos_per_channel": max(1, min(40, int(args.max_videos or 12))),
        "youtube_keywords": [keyword for keyword in args.keyword if keyword],
        "youtube_sub_lang": "en",
        "youtube_resolve_profiles_from_videos": True,
        "youtube_analyze_creators": True,
    }
    agent = YouTubeAgent(config, store)
    collected = await agent.start()
    store.save_to_disk()
    payload = {
        "status": "ok",
        "items_collected": collected,
        "output_dir": store.base_dir,
        "topic": topic,
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
