#!/usr/bin/env python3
"""
Quick-start: Download Epstein-related transcripts from
@LawAndCrime and @drgexplains channels RIGHT NOW.
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from utils.logger import agent_log, console
from utils.storage import ResultStore
from agents.youtube_agent import YouTubeAgent
from rich.panel import Panel

async def main():
    console.print(Panel(
        "[bold]Epstein Research — YouTube Transcript Download[/bold]\n"
        "Channels: @LawAndCrime, @drgexplains\n"
        "Keywords: epstein, jeffrey epstein, ghislaine, maxwell",
        title="🎬 YouTube Agent — Quick Start",
        border_style="green",
    ))

    config = {
        "topic": "Jeffrey Epstein",
        "youtube_channels": [
            "https://www.youtube.com/@LawAndCrime",
            "https://www.youtube.com/@drgexplains",
        ],
        "youtube_videos": [],
        "max_videos_per_channel": 50,
        "youtube_keywords": [
            "epstein", "jeffrey epstein", "ghislaine", "maxwell",
            "epstein island", "epstein list", "epstein files",
            "epstein documents", "epstein case", "epstein trial",
        ],
        "youtube_sub_lang": "en",
    }

    output_dir = os.path.join(os.path.dirname(__file__), "output")
    store = ResultStore(output_dir, "Jeffrey Epstein Research")
    agent = YouTubeAgent(config, store)
    count = await agent.start()
    store.save_to_disk()

    console.print(Panel(
        f"Downloaded {count} transcripts\n"
        f"Output: {store.base_dir}",
        title="[bold green]Done[/bold green]",
        border_style="green",
    ))

if __name__ == "__main__":
    asyncio.run(main())
