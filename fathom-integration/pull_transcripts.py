#!/usr/bin/env python3
"""
Fathom AI Transcript Puller
============================
CLI tool to pull call transcripts, summaries, and action items
from your Fathom AI account.

Usage:
    python pull_transcripts.py                    # Show help
    python pull_transcripts.py --test             # Test API connection
    python pull_transcripts.py --list             # List all meetings  
    python pull_transcripts.py --list --days 30   # Meetings from last 30 days
    python pull_transcripts.py --pull             # Download all transcripts
    python pull_transcripts.py --pull --days 7    # Download last 7 days
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.markdown import Markdown
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

from fathom_client import FathomClient, format_transcript, format_meeting_summary

# Output directory for downloaded transcripts
OUTPUT_DIR = Path(__file__).parent / "transcripts"

console = Console() if HAS_RICH else None


def print_header(text: str):
    if HAS_RICH:
        console.print(Panel(f"[bold orange1]{text}[/]", border_style="purple"))
    else:
        print(f"\n{'='*60}\n  {text}\n{'='*60}\n")


def print_info(text: str):
    if HAS_RICH:
        console.print(f"  [dim]{text}[/]")
    else:
        print(f"  {text}")


def print_success(text: str):
    if HAS_RICH:
        console.print(f"  [green]✅ {text}[/]")
    else:
        print(f"  ✅ {text}")


def print_error(text: str):
    if HAS_RICH:
        console.print(f"  [red]❌ {text}[/]")
    else:
        print(f"  ❌ {text}")


def test_connection(client: FathomClient):
    """Test the Fathom API connection."""
    print_header("Testing Fathom AI Connection")
    
    if client.test_connection():
        print_success("API key is valid! Connection successful.")
        
        data = client.list_meetings(limit=1)
        meetings = data.get("items", [])
        if meetings:
            m = meetings[0]
            title = m.get("title") or m.get("meeting_title", "Untitled")
            date = m.get("created_at", "")
            print_info(f'Most recent meeting: "{title}" ({date})')
            print_success("Found meetings in your account. You're all set!")
        else:
            print_info("No meetings found yet, but the connection works!")
    else:
        print_error("Connection failed. Check your FATHOM_API_KEY in .env")


def list_meetings(client: FathomClient, days: int = None):
    """List meetings, optionally filtered by date range."""
    if days:
        print_header(f"Meetings from the Last {days} Days")
        meetings = client.get_recent_meetings(days=days)
    else:
        print_header("All Meetings")
        meetings = client.list_all_meetings()

    if not meetings:
        print_info("No meetings found.")
        return

    if HAS_RICH:
        table = Table(title=f"Found {len(meetings)} meetings", show_lines=True)
        table.add_column("#", style="dim", width=4)
        table.add_column("Title", style="bold orange1", max_width=40)
        table.add_column("Date", style="cyan", width=22)
        table.add_column("Recording ID", style="dim", max_width=24)
        table.add_column("Share URL", style="blue", max_width=30)

        for i, m in enumerate(meetings, 1):
            title = m.get("title") or m.get("meeting_title") or "Untitled"
            date = m.get("created_at") or m.get("recording_start_time") or "N/A"
            rec_id = m.get("recording_id", "—")
            share_url = m.get("share_url", "—")

            # Truncate for display
            if len(str(date)) > 20:
                date = str(date)[:20]
            if share_url and len(share_url) > 28:
                share_url = "..." + share_url[-25:]

            table.add_row(str(i), str(title), str(date), str(rec_id), share_url)

        console.print(table)
    else:
        print(f"\nFound {len(meetings)} meetings:\n")
        for i, m in enumerate(meetings, 1):
            title = m.get("title") or m.get("meeting_title") or "Untitled"
            date = m.get("created_at", "N/A")
            rec_id = m.get("recording_id", "?")
            print(f"  {i}. [{rec_id}] {title} — {date}")

    return meetings


def pull_transcripts(client: FathomClient, days: int = None, recording_id: str = None):
    """Download transcripts and save them as markdown files."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if recording_id:
        print_header(f"Pulling Transcript for {recording_id}")
        try:
            meeting = client.get_recording(recording_id)
            meetings = [meeting]
        except Exception:
            # If direct fetch fails, find it in the list
            all_meetings = client.list_all_meetings(include_transcript=True)
            meetings = [m for m in all_meetings if m.get("recording_id") == recording_id]
    elif days:
        print_header(f"Pulling Transcripts from Last {days} Days")
        meetings = client.get_recent_meetings(days=days)
    else:
        print_header("Pulling All Transcripts")
        meetings = client.list_all_meetings(include_transcript=True)

    if not meetings:
        print_info("No meetings found.")
        return

    print_info(f"Found {len(meetings)} meetings. Downloading transcripts...\n")

    downloaded = 0
    errors = 0

    for i, m in enumerate(meetings, 1):
        rec_id = m.get("recording_id", "unknown")
        title = m.get("title") or m.get("meeting_title") or "Untitled"
        date = m.get("created_at") or m.get("recording_start_time") or ""

        # Create a safe filename
        safe_title = "".join(c if c.isalnum() or c in " -_" else "" for c in title)
        safe_title = safe_title.strip()[:60]
        date_prefix = str(date)[:10] if date else "unknown"
        filename = f"{date_prefix}_{safe_title}.md"

        print_info(f"[{i}/{len(meetings)}] {title}...")

        try:
            # Build the summary
            doc_parts = [format_meeting_summary(m)]

            # Get transcript - either embedded or via separate API call
            transcript_data = m.get("transcript")
            if not transcript_data and rec_id != "unknown":
                try:
                    transcript_data = client.get_transcript(rec_id)
                except Exception as te:
                    print_info(f"  (Could not fetch separate transcript: {te})")

            if transcript_data:
                transcript_text = format_transcript(transcript_data)
                doc_parts.append(f"\n## Transcript\n\n{transcript_text}")
            else:
                doc_parts.append("\n## Transcript\n\n_No transcript available._")

            # Save to file
            filepath = OUTPUT_DIR / filename
            filepath.write_text("\n".join(doc_parts), encoding="utf-8")
            print_success(f"Saved → transcripts/{filename}")
            downloaded += 1

        except Exception as e:
            print_error(f"Failed: {e}")
            errors += 1

    print()
    print_header("Download Complete")
    print_success(f"Downloaded: {downloaded} transcripts")
    if errors:
        print_error(f"Errors: {errors}")
    print_info(f"Output directory: {OUTPUT_DIR.resolve()}")


def dump_raw(client: FathomClient, recording_id: str = None):
    """Dump raw API responses for debugging."""
    print_header("Raw API Response")

    if recording_id:
        data = client.get_recording(recording_id)
    else:
        data = client.list_meetings(limit=5, include_transcript=True)

    print(json.dumps(data, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(
        description="📞 Fathom AI Transcript Puller — Pull your call transcripts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pull_transcripts.py --test              Test your API connection
  python pull_transcripts.py --list              List all meetings
  python pull_transcripts.py --list --days 7     List meetings from last week
  python pull_transcripts.py --pull              Download all transcripts
  python pull_transcripts.py --pull --days 30    Download last 30 days
  python pull_transcripts.py --raw               View raw API response
        """
    )

    parser.add_argument("--test", action="store_true",
                        help="Test the API connection")
    parser.add_argument("--list", action="store_true",
                        help="List meetings")
    parser.add_argument("--pull", action="store_true",
                        help="Download transcripts to ./transcripts/")
    parser.add_argument("--days", type=int, default=None,
                        help="Filter to last N days (use with --list or --pull)")
    parser.add_argument("--id", type=str, default=None,
                        help="Specific recording ID (use with --pull)")
    parser.add_argument("--raw", action="store_true",
                        help="Dump raw API response (for debugging)")
    parser.add_argument("--api-key", type=str, default=None,
                        help="Fathom API key (overrides .env)")

    args = parser.parse_args()

    if not any([args.test, args.list, args.pull, args.raw]):
        parser.print_help()
        print()
        print_info("Tip: Start with --test to verify your API connection!")
        sys.exit(0)

    try:
        client = FathomClient(api_key=args.api_key)
    except ValueError as e:
        print_error(str(e))
        print_info("Create a .env file from .env.example and add your API key.")
        sys.exit(1)

    if args.test:
        test_connection(client)
    elif args.raw:
        dump_raw(client, recording_id=args.id)
    elif args.list:
        list_meetings(client, days=args.days)
    elif args.pull:
        if args.id:
            pull_transcripts(client, recording_id=args.id)
        else:
            pull_transcripts(client, days=args.days)


if __name__ == "__main__":
    main()
