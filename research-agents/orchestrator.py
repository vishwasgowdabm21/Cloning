#!/usr/bin/env python3
"""
Research Agents Orchestrator
Spawns all agents concurrently, waits for data collection,
then runs analyst + script writer for synthesis.
"""
import asyncio, os, sys, time, json
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from utils.logger import agent_log, agent_panel, console
from utils.storage import ResultStore
from agents import (
    RedditAgent, WebScraperAgent, EmailAgent,
    ImageAgent, YouTubeAgent, AnalystAgent,
    ScriptWriterAgent, VisionAgent, EditingBrainAgent,
)

# Phase 1: Data collection agents
COLLECTOR_AGENTS = {
    "reddit": RedditAgent,
    "web_scraper": WebScraperAgent,
    "email": EmailAgent,
    "image": ImageAgent,
    "youtube": YouTubeAgent,
}

# Phase 2: Analysis agents (run after collection)
ANALYSIS_AGENTS = {
    "vision": VisionAgent,
    "editing_brain": EditingBrainAgent,
    "analyst": AnalystAgent,
    "script_writer": ScriptWriterAgent,
}


async def run_research(config: dict):
    load_dotenv()
    topic = config.get("topic", "")
    output_dir = config.get("output_dir", os.path.join(os.path.dirname(__file__), "output"))
    enabled_collectors = config.get("enabled_agents", list(COLLECTOR_AGENTS.keys()))
    enabled_analysis = config.get("enabled_analysis", ["analyst"])
    timeout = config.get("timeout_seconds", 300)

    console.print(Panel(
        f"[bold]Topic:[/bold] {topic}\n"
        f"[bold]Collectors:[/bold] {', '.join(enabled_collectors)}\n"
        f"[bold]Analysis:[/bold] {', '.join(enabled_analysis)}\n"
        f"[bold]Timeout:[/bold] {timeout}s\n"
        f"[bold]Output:[/bold] {output_dir}",
        title="🔬 [bold blue]Research Agents Orchestrator[/bold blue] 🔬",
        border_style="blue",
    ))

    store = ResultStore(output_dir, topic)

    # ═══ Phase 1: Data Collection (concurrent) ═══
    agent_log("orchestrator", f"Phase 1: Spawning {len(enabled_collectors)} collector agents", "start")
    tasks = {}
    for name in enabled_collectors:
        if name in COLLECTOR_AGENTS:
            agent = COLLECTOR_AGENTS[name](config, store)
            tasks[name] = asyncio.create_task(agent.start())

    start = time.time()
    done, pending = await asyncio.wait(tasks.values(), timeout=timeout, return_when=asyncio.ALL_COMPLETED)
    for t in pending:
        t.cancel()

    elapsed = time.time() - start
    agent_log("orchestrator", f"Phase 1 complete in {elapsed:.1f}s", "done")

    # Results table
    table = Table(title="📊 Collection Results", show_lines=True)
    table.add_column("Agent", style="bold")
    table.add_column("Items", justify="right")
    table.add_column("Status")
    for name, task in tasks.items():
        try:
            count = task.result() if task.done() else 0
            status = "[green]✓[/green]" if count > 0 else "[yellow]0[/yellow]"
            table.add_row(name, str(count), status)
        except Exception as e:
            table.add_row(name, "—", f"[red]{e}[/red]")
    console.print(table)
    store.save_to_disk()

    # ═══ Phase 2: Analysis (sequential — vision → analyst → script) ═══
    agent_log("orchestrator", f"Phase 2: Running {len(enabled_analysis)} analysis agents", "start")

    for name in enabled_analysis:
        if name in ANALYSIS_AGENTS:
            agent = ANALYSIS_AGENTS[name](config, store)
            await agent.start()

    store.save_to_disk()
    console.print(Panel(
        f"📂 {store.base_dir}\n{store.summary()}",
        title="[bold green]✅ Research Complete[/bold green]",
        border_style="green",
    ))


def main():
    config_path = os.path.join(os.path.dirname(__file__), "research_config.json")
    if os.path.exists(config_path):
        with open(config_path) as f:
            config = json.load(f)
    else:
        config = {
            "topic": sys.argv[1] if len(sys.argv) > 1 else "research topic",
            "enabled_agents": ["web_scraper", "youtube"],
            "enabled_analysis": ["analyst"],
            "timeout_seconds": 300,
        }
        with open(config_path, "w") as f:
            json.dump(config, f, indent=2)
        console.print(f"[yellow]Created config: {config_path} — edit and re-run[/yellow]")

    asyncio.run(run_research(config))

if __name__ == "__main__":
    main()
