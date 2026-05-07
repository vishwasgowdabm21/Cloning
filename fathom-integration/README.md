# 📞 Fathom AI Transcript Puller

Pull your call transcripts, AI summaries, and action items from [Fathom AI](https://fathom.video) directly into organized markdown files.

## Quick Start

### 1. Set up credentials

```bash
cp .env.example .env
```

Edit `.env` and paste your Fathom API key:
```
FATHOM_API_KEY=your_actual_api_key_here
FATHOM_WEBHOOK_SECRET=your_webhook_secret_here
```

> 📍 You can find your API key in **Fathom → Settings → API Access**

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Test the connection

```bash
python pull_transcripts.py --test
```

### 4. Use it!

```bash
# List all your meetings
python pull_transcripts.py --list

# List meetings from the last 7 days
python pull_transcripts.py --list --days 7

# Download ALL transcripts as markdown files
python pull_transcripts.py --pull

# Download transcripts from last 30 days only
python pull_transcripts.py --pull --days 30

# Download a specific meeting by its recording ID
python pull_transcripts.py --pull --id abc123-def456

# Debug: View raw API response
python pull_transcripts.py --raw
```

## Output

Transcripts are saved to `./transcripts/` as markdown files with:
- 📝 Meeting title & date
- ⏱️ Duration
- 👥 Attendees
- 📋 AI Summary
- ✅ Action Items
- 🎙️ Full transcript with speaker labels and timestamps

Each file is named: `YYYY-MM-DD_Meeting-Title.md`

## Files

| File | Purpose |
|------|---------|
| `fathom_client.py` | Core API client (importable module) |
| `pull_transcripts.py` | CLI tool for pulling transcripts |
| `.env` | Your API credentials (not committed) |
| `transcripts/` | Downloaded transcript files |

## Using as a Python Module

```python
from fathom_client import FathomClient

client = FathomClient(api_key="your_key")

# List meetings
meetings = client.list_all_meetings()

# Get a specific transcript
transcript = client.get_transcript("recording_id_here")
```
