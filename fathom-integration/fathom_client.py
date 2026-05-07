"""
Fathom AI API Client
====================
Connects to the Fathom AI API to pull meeting recordings,
transcripts, summaries, and action items.

API Docs: https://fathom.video (API section in settings)
Base URL: https://api.fathom.ai/external/v1/
Auth: X-Api-Key header

Response structure:
  - List meetings returns { items: [...], next_cursor, limit }
  - Each meeting has: title, meeting_title, recording_id, created_at,
    transcript, default_summary, action_items, calendar_invitees, etc.
"""

import os
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

# Load .env from the same directory as this script
load_dotenv(Path(__file__).parent / ".env")

BASE_URL = "https://api.fathom.ai/external/v1"

class FathomClient:
    """Client for the Fathom AI API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("FATHOM_API_KEY")
        if not self.api_key:
            raise ValueError(
                "FATHOM_API_KEY is required. "
                "Set it in .env or pass it to FathomClient(api_key=...)"
            )
        self.session = requests.Session()
        self.session.headers.update({
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
        })
        # Rate limiting: Fathom allows 60 calls/min
        self._last_request_time = 0
        self._min_interval = 1.0  # 1 second between requests to be safe

    def _request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """Make a rate-limited request to the Fathom API."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)

        url = f"{BASE_URL}/{endpoint.lstrip('/')}"
        resp = self.session.request(method, url, **kwargs)
        self._last_request_time = time.time()

        if resp.status_code == 401:
            raise PermissionError("Invalid API key. Check your FATHOM_API_KEY.")
        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", 60))
            print(f"⏳ Rate limited. Waiting {retry_after}s...")
            time.sleep(retry_after)
            return self._request(method, endpoint, **kwargs)

        resp.raise_for_status()
        return resp

    # ── Meetings ──────────────────────────────────────────────

    def list_meetings(
        self,
        limit: int = 20,
        include_transcript: bool = False,
        cursor: Optional[str] = None,
    ) -> dict:
        """
        List recent meetings.

        Args:
            limit: Maximum number of meetings to return (max 50)
            include_transcript: If True, includes transcript in each meeting
            cursor: Pagination cursor for fetching next page

        Returns:
            dict with 'items' (list of meetings), 'next_cursor', 'limit'
        """
        params = {"limit": min(limit, 50)}
        if include_transcript:
            params["include_transcript"] = "true"
        if cursor:
            params["cursor"] = cursor

        resp = self._request("GET", "/meetings", params=params)
        return resp.json()

    def list_all_meetings(self, include_transcript: bool = False) -> list:
        """Fetch ALL meetings by paginating through all pages."""
        all_meetings = []
        cursor = None

        while True:
            data = self.list_meetings(
                limit=50,
                include_transcript=include_transcript,
                cursor=cursor,
            )

            meetings = data.get("items", [])
            if not meetings:
                break

            all_meetings.extend(meetings)
            cursor = data.get("next_cursor")
            if not cursor:
                break

            print(f"  📄 Fetched {len(all_meetings)} meetings so far...")

        return all_meetings

    # ── Transcripts ───────────────────────────────────────────

    def get_transcript(self, recording_id: str) -> dict:
        """
        Fetch the transcript for a specific recording.

        Returns the transcript with speaker labels and timestamps.
        """
        resp = self._request("GET", f"/recordings/{recording_id}/transcript")
        return resp.json()

    # ── Single Recording Details ──────────────────────────────

    def get_recording(self, recording_id: str) -> dict:
        """Get full details for a single recording."""
        resp = self._request("GET", f"/recordings/{recording_id}")
        return resp.json()

    # ── Convenience Methods ───────────────────────────────────

    def get_recent_meetings(self, days: int = 7) -> list:
        """Get meetings from the last N days."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        all_meetings = self.list_all_meetings()

        recent = []
        for m in all_meetings:
            date_str = m.get("created_at") or m.get("recording_start_time", "")
            if date_str:
                try:
                    for fmt in ["%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"]:
                        try:
                            meeting_date = datetime.strptime(date_str, fmt)
                            if meeting_date >= cutoff:
                                recent.append(m)
                            break
                        except ValueError:
                            continue
                except Exception:
                    recent.append(m)
            else:
                recent.append(m)

        return recent

    def test_connection(self) -> bool:
        """Test if the API key is valid by fetching one meeting."""
        try:
            data = self.list_meetings(limit=1)
            return True
        except PermissionError:
            return False
        except Exception as e:
            print(f"Connection error: {e}")
            return False


def format_transcript(transcript_data) -> str:
    """
    Format a transcript into readable text with speaker labels.

    Handles both:
      - A list of utterance dicts (when transcript is embedded in meeting)
      - A dict with an 'utterances'/'transcript' key
    """
    lines = []

    # If it's already a list (embedded transcript), use directly
    if isinstance(transcript_data, list):
        utterances = transcript_data
    elif isinstance(transcript_data, dict):
        utterances = (
            transcript_data.get("utterances")
            or transcript_data.get("transcript")
            or transcript_data.get("segments")
            or transcript_data.get("items")
            or []
        )
    elif isinstance(transcript_data, str):
        return transcript_data
    else:
        return str(transcript_data)

    if isinstance(utterances, str):
        return utterances

    if isinstance(utterances, list):
        for entry in utterances:
            if not isinstance(entry, dict):
                lines.append(str(entry))
                continue

            # Speaker can be a string or a dict with display_name
            speaker_raw = entry.get("speaker", entry.get("speaker_name", "Unknown"))
            if isinstance(speaker_raw, dict):
                speaker = speaker_raw.get("display_name", speaker_raw.get("name", "Unknown"))
            else:
                speaker = str(speaker_raw)

            text = entry.get("text", entry.get("content", ""))
            timestamp = entry.get("timestamp", entry.get("start", ""))

            if timestamp:
                if isinstance(timestamp, (int, float)):
                    mins = int(timestamp // 60)
                    secs = int(timestamp % 60)
                    timestamp = f"{mins:02d}:{secs:02d}"
                lines.append(f"[{timestamp}] **{speaker}**: {text}")
            else:
                lines.append(f"**{speaker}**: {text}")

    return "\n".join(lines) if lines else json.dumps(transcript_data, indent=2)


def format_meeting_summary(meeting: dict) -> str:
    """Format a meeting's metadata into a comprehensive readable summary."""
    title = meeting.get("title") or meeting.get("meeting_title") or "Untitled"
    date = meeting.get("created_at") or meeting.get("recording_start_time") or "Unknown date"
    rec_start = meeting.get("recording_start_time", "")
    rec_end = meeting.get("recording_end_time", "")
    sched_start = meeting.get("scheduled_start_time", "")
    sched_end = meeting.get("scheduled_end_time", "")
    summary = meeting.get("default_summary") or meeting.get("summary") or ""
    action_items = meeting.get("action_items") or []
    invitees = meeting.get("calendar_invitees") or []
    recorded_by = meeting.get("recorded_by") or {}
    share_url = meeting.get("share_url", "")
    fathom_url = meeting.get("url", "")
    recording_id = meeting.get("recording_id", "")
    transcript_lang = meeting.get("transcript_language", "")
    domains_type = meeting.get("calendar_invitees_domains_type", "")
    crm_matches = meeting.get("crm_matches")

    parts = [f"# {title}"]
    parts.append("")  # blank line after title

    # ── Meeting Info Table ──
    parts.append("## Meeting Info")
    parts.append("")
    parts.append(f"| Field | Value |")
    parts.append(f"|-------|-------|")
    parts.append(f"| **Date** | {date} |")

    # Calculate duration from start/end times
    duration_str = ""
    if rec_start and rec_end:
        try:
            for fmt in ["%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ"]:
                try:
                    start_dt = datetime.strptime(rec_start, fmt)
                    end_dt = datetime.strptime(rec_end, fmt)
                    total_secs = int((end_dt - start_dt).total_seconds())
                    hours = total_secs // 3600
                    mins = (total_secs % 3600) // 60
                    if hours > 0:
                        duration_str = f"{hours}h {mins}m"
                    else:
                        duration_str = f"{mins} minutes"
                    break
                except ValueError:
                    continue
        except Exception:
            pass

    if duration_str:
        parts.append(f"| **Duration** | {duration_str} |")
    if rec_start:
        parts.append(f"| **Recording Started** | {rec_start} |")
    if rec_end:
        parts.append(f"| **Recording Ended** | {rec_end} |")
    if sched_start:
        parts.append(f"| **Scheduled Start** | {sched_start} |")
    if sched_end:
        parts.append(f"| **Scheduled End** | {sched_end} |")
    if recording_id:
        parts.append(f"| **Recording ID** | {recording_id} |")
    if transcript_lang:
        parts.append(f"| **Language** | {transcript_lang} |")
    if domains_type:
        parts.append(f"| **Meeting Type** | {domains_type.replace('_', ' ').title()} |")
    if fathom_url:
        parts.append(f"| **Fathom URL** | {fathom_url} |")
    if share_url:
        parts.append(f"| **Share URL** | {share_url} |")

    # ── Recorded By ──
    if recorded_by:
        name = recorded_by.get("name", "")
        email = recorded_by.get("email", "")
        domain = recorded_by.get("email_domain", "")
        team = recorded_by.get("team", "")
        parts.append("")
        parts.append("## Recorded By")
        parts.append("")
        parts.append(f"- **Name:** {name}")
        parts.append(f"- **Email:** {email}")
        if domain:
            parts.append(f"- **Domain:** {domain}")
        if team:
            parts.append(f"- **Team:** {team}")

    # ── Attendees / Calendar Invitees ──
    if invitees:
        parts.append("")
        parts.append("## Attendees")
        parts.append("")
        parts.append("| Name | Email | Domain | Internal/External | Matched Speaker |")
        parts.append("|------|-------|--------|-------------------|-----------------|")
        for inv in invitees:
            if isinstance(inv, dict):
                name = inv.get("name") or "—"
                email = inv.get("email") or "—"
                domain = inv.get("email_domain") or "—"
                ext_status = "External" if inv.get("is_external") else "Internal"
                matched = inv.get("matched_speaker_display_name") or "—"
                parts.append(f"| {name} | {email} | {domain} | {ext_status} | {matched} |")
            else:
                parts.append(f"| {inv} | — | — | — | — |")

    # ── CRM Matches ──
    if crm_matches:
        parts.append("")
        parts.append("## CRM Matches")
        parts.append("")
        if isinstance(crm_matches, list):
            for match in crm_matches:
                if isinstance(match, dict):
                    parts.append(f"- {json.dumps(match)}")
                else:
                    parts.append(f"- {match}")
        elif isinstance(crm_matches, dict):
            for k, v in crm_matches.items():
                parts.append(f"- **{k}:** {v}")
        else:
            parts.append(f"- {crm_matches}")

    # ── AI Summary ──
    if summary:
        parts.append("")
        parts.append("## AI Summary")
        parts.append("")
        parts.append(str(summary))

    # ── Action Items ──
    if action_items:
        parts.append("")
        parts.append("## Action Items")
        parts.append("")
        for item in action_items:
            if isinstance(item, dict):
                text = item.get("text", item.get("description", str(item)))
                assignee = item.get("assignee", "")
                due = item.get("due_date", "")
                prefix = f"**@{assignee}** " if assignee else ""
                suffix = f" _(due: {due})_" if due else ""
                parts.append(f"- [ ] {prefix}{text}{suffix}")
            else:
                parts.append(f"- [ ] {item}")

    parts.append("")  # trailing newline
    return "\n".join(parts)
