"""
Shared logging & pretty-print utilities for all agents.
Uses Rich for beautiful terminal output.
"""

import os
import json
import time
from typing import Union, List, Any
from datetime import datetime
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.markdown import Markdown

console = Console()

# Agent color map
AGENT_COLORS = {
    "reddit": "red",
    "web_scraper": "cyan",
    "email": "yellow",
    "image": "magenta",
    "youtube": "green",
    "analyst": "bold white",
    "orchestrator": "bold blue",
}


def agent_log(agent_name: str, message: str, level: str = "info"):
    """Pretty-print a log message for an agent."""
    color = AGENT_COLORS.get(agent_name, "white")
    icon = {
        "info": "ℹ️ ",
        "success": "✅",
        "warning": "⚠️ ",
        "error": "❌",
        "start": "🚀",
        "done": "🏁",
        "fetch": "📥",
        "analyze": "🧠",
    }.get(level, "•")
    
    timestamp = datetime.now().strftime("%H:%M:%S")
    console.print(
        f"[dim]{timestamp}[/dim] {icon} [{color}][{agent_name.upper():^12}][/{color}] {message}"
    )


def agent_panel(agent_name: str, title: str, content: str):
    """Show a bordered panel for an agent."""
    color = AGENT_COLORS.get(agent_name, "white")
    console.print(Panel(content, title=f"[bold]{title}[/bold]", border_style=color))


def save_results(output_dir: str, agent_name: str, data: Union[dict, list], filename: str = "results.json"):
    """Save agent results to a JSON file."""
    agent_dir = os.path.join(output_dir, agent_name)
    os.makedirs(agent_dir, exist_ok=True)
    filepath = os.path.join(agent_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    agent_log(agent_name, f"Saved results → {filepath}", "success")
    return filepath


def save_text(output_dir: str, agent_name: str, text: str, filename: str):
    """Save text content to a file."""
    agent_dir = os.path.join(output_dir, agent_name)
    os.makedirs(agent_dir, exist_ok=True)
    filepath = os.path.join(agent_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(text)
    return filepath


def get_progress():
    """Get a Rich progress bar instance."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console,
    )


def print_summary_table(title: str, rows: List[dict]):
    """Print a summary table from a list of dicts."""
    if not rows:
        return
    table = Table(title=title, show_lines=True)
    for key in rows[0].keys():
        table.add_column(key.replace("_", " ").title(), overflow="fold")
    for row in rows:
        table.add_row(*[str(v)[:80] for v in row.values()])
    console.print(table)
