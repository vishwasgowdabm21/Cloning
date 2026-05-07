#!/usr/bin/env python3
"""
YouTube Script Training Pipeline
Downloads transcripts from the best video essayists to learn
YouTube-specific writing patterns, then writes an Epstein script.
"""
import asyncio, os, sys, json, re
sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv
load_dotenv()

from utils.logger import agent_log, console
from rich.panel import Panel

try:
    from youtube_transcript_api import YouTubeTranscriptApi
except ImportError:
    print("pip install youtube-transcript-api"); sys.exit(1)

try:
    import scrapetube
except ImportError:
    print("pip install scrapetube"); sys.exit(1)

from openai import OpenAI

OUTPUT = os.path.join(os.path.dirname(__file__), "output", "script_training")
os.makedirs(OUTPUT, exist_ok=True)

# ═══════════════════════════════════════
# Phase 1: Download transcripts from the BEST video essayists
# These are the creators who define high-retention YouTube writing
# ═══════════════════════════════════════

TRAINING_VIDEOS = {
    # Top video essayists — their most viewed / best-structured videos
    "nerdwriter": [
        "https://www.youtube.com/watch?v=4dn76ZPkDeA",  # How Spielberg Directs
        "https://www.youtube.com/watch?v=Ukk5TFt6yeQ",  # Trump: Demagogue
    ],
    "veritasium": [
        "https://www.youtube.com/watch?v=HeQX2HjkcNo",  # Most misunderstood concept
        "https://www.youtube.com/watch?v=3LopI4YeC4I",  # A story of turbulence
    ],
    "johnny_harris": [
        "https://www.youtube.com/watch?v=GXPBV_cONvE",  # Why the US invaded
        "https://www.youtube.com/watch?v=dKfkJSNiSco",  # Real reason for borders
    ],
    "super_eyepatch_wolf": [
        "https://www.youtube.com/watch?v=66tQR7koR_Q",  # Man who destroyed the internet
    ],
    "like_stories_of_old": [
        "https://www.youtube.com/watch?v=6cdonzg9xzQ",  # Cinema & philosophy
    ],
    "pursuit_of_wonder": [
        "https://www.youtube.com/watch?v=4u5I4LB-KMA",  # What happens after death
    ],
    "kurzgesagt": [
        "https://www.youtube.com/watch?v=JXeJANDKwDc",  # Optimistic nihilism
    ],

    # TOP EPSTEIN videos (most viewed / best analysis)
    "epstein_best": [
        "https://www.youtube.com/watch?v=QT19bDkkbKo",  # Hidden in Plain Sight
        "https://www.youtube.com/watch?v=VQOOxOl9l80",  # Netflix Filthy Rich
        "https://www.youtube.com/watch?v=cHHhLMXQgOY",  # JCS-style psychology analysis
        "https://www.youtube.com/watch?v=sPJfkRBq6po",  # Epstein true story deep dive
    ],

    # Psychology / true crime essayists
    "psychology_format": [
        "https://www.youtube.com/watch?v=Mwt35SEeR9w",  # JCS psychology interrogation
        "https://www.youtube.com/watch?v=HkRjIq8C4mI",  # Coffeehouse Crime
    ],
}


def extract_video_id(url):
    patterns = [
        r'v=([a-zA-Z0-9_-]{11})',
        r'youtu\.be/([a-zA-Z0-9_-]{11})',
    ]
    for p in patterns:
        m = re.search(p, url)
        if m: return m.group(1)
    return None


def download_transcript(video_id):
    """Download transcript, return as clean text."""
    try:
        transcript = YouTubeTranscriptApi.get_transcript(video_id, languages=['en'])
        lines = [entry['text'] for entry in transcript]
        return ' '.join(lines)
    except Exception:
        try:
            tlists = YouTubeTranscriptApi.list_transcripts(video_id)
            for t in tlists:
                transcript = t.fetch()
                lines = [entry['text'] for entry in transcript]
                return ' '.join(lines)
        except Exception as e:
            return None


async def main():
    console.print(Panel(
        "[bold]YouTube Script Training Pipeline[/bold]\n"
        "Phase 1: Download best video essay transcripts\n"
        "Phase 2: Analyze retention patterns\n"
        "Phase 3: Write Epstein video essay",
        title="🎬 Script Training", border_style="magenta",
    ))

    # ═══ Phase 1: Download Training Transcripts ═══
    agent_log("trainer", "Phase 1: Downloading training transcripts", "start")
    training_data = {}

    for category, urls in TRAINING_VIDEOS.items():
        training_data[category] = []
        for url in urls:
            vid_id = extract_video_id(url)
            if not vid_id: continue

            agent_log("trainer", f"Downloading: {category}/{vid_id}", "fetch")
            text = download_transcript(vid_id)
            if text:
                training_data[category].append({
                    "video_id": vid_id,
                    "url": url,
                    "transcript": text,
                    "word_count": len(text.split()),
                })
                agent_log("trainer", f"✓ {vid_id} ({len(text.split())} words)", "success")
            else:
                agent_log("trainer", f"✗ {vid_id} — no transcript", "warning")

    # Save training data
    with open(os.path.join(OUTPUT, "training_transcripts.json"), "w") as f:
        json.dump(training_data, f, indent=2, ensure_ascii=False)

    total_words = sum(t["word_count"] for cat in training_data.values() for t in cat)
    total_vids = sum(len(v) for v in training_data.values())
    agent_log("trainer", f"Downloaded {total_vids} transcripts ({total_words} total words)", "done")

    # ═══ Phase 2: Analyze patterns with DeepSeek ═══
    agent_log("trainer", "Phase 2: Analyzing YouTube writing patterns with DeepSeek", "analyze")

    client = OpenAI(
        base_url="https://integrate.api.nvidia.com/v1",
        api_key=os.getenv("NVIDIA_API_KEY"),
    )

    # Build training context
    training_context = ""
    for category, transcripts in training_data.items():
        training_context += f"\n=== {category.upper()} ===\n"
        for t in transcripts:
            # Include first 2000 words (hook + structure visible)
            words = t["transcript"].split()
            excerpt = " ".join(words[:2000])
            training_context += f"\n[{t['video_id']}] ({t['word_count']} words):\n{excerpt}\n...\n"

    # Use DeepSeek to analyze patterns
    analysis_prompt = f"""You are a YouTube analytics expert who has studied every top-performing video essay channel.

Analyze these transcripts from the best video essayists (Nerdwriter, Veritasium, Johnny Harris, Super Eyepatch Wolf, Like Stories of Old, Kurzgesagt) AND top Epstein investigation videos.

Extract the SPECIFIC YouTube writing techniques that drive retention:

1. HOOK STRUCTURES — How do the first 30 seconds work? What EXACT patterns do they use?
2. OPEN LOOPS — Where and how do they plant curiosity gaps?
3. PATTERN INTERRUPTS — How do they break monotony every 60-90 seconds?
4. REINCORPORATION — How do they call back to the hook?
5. EMOTIONAL PACING — Map the emotional arc (tension/release/tension)
6. SENTENCE RHYTHM — Short. Long. Medium. How do they vary cadence?
7. TRANSITION TECHNIQUES — How do they move between sections WITHOUT losing viewers?
8. B-ROLL TRIGGERS — What kinds of sentences trigger visual changes?
9. "WAIT WHAT" MOMENTS — Where do they drop bombshells?
10. THE PAYOFF — How do endings call back to openings?

Also specifically analyze the EPSTEIN videos:
- What emotional frame works best for this topic?
- How do successful creators handle the sensitive content?
- What hooks got millions of views?
- How do they balance information density with emotional impact?

Be EXTREMELY SPECIFIC. Give examples from the transcripts. This will be used to write a high-retention Epstein psychology video essay.

TRANSCRIPTS:
{training_context[:25000]}"""

    agent_log("trainer", "Sending to DeepSeek V3.2 for analysis...", "analyze")
    try:
        resp = await asyncio.to_thread(lambda: client.chat.completions.create(
            model="deepseek-ai/deepseek-v3.2",
            messages=[{"role": "user", "content": analysis_prompt}],
            temperature=0.3,
            max_tokens=8192,
        ))
        pattern_analysis = resp.choices[0].message.content
    except Exception as e:
        agent_log("trainer", f"DeepSeek error: {e}, trying llama", "warning")
        resp = await asyncio.to_thread(lambda: client.chat.completions.create(
            model="meta/llama-3.3-70b-instruct",
            messages=[{"role": "user", "content": analysis_prompt}],
            temperature=0.3,
            max_tokens=8192,
        ))
        pattern_analysis = resp.choices[0].message.content

    with open(os.path.join(OUTPUT, "youtube_patterns.md"), "w") as f:
        f.write("# YouTube Video Essay Pattern Analysis\n\n")
        f.write(pattern_analysis)

    agent_log("trainer", "Pattern analysis complete", "done")

    # ═══ Phase 3: Load Epstein research data ═══
    agent_log("trainer", "Phase 3: Loading Epstein research", "analyze")

    research_data = ""

    # Reddit top posts + claims
    reddit_path = "output/Epstein Deep Scrape/all_posts.json"
    if os.path.exists(reddit_path):
        with open(reddit_path) as f:
            posts = json.load(f)
        # Get top posts by score
        def parse_score(s):
            s = str(s).strip().replace(',','')
            if not s or s == '•': return 0
            m = re.match(r'([\d.]+)k', s, re.I)
            if m: return int(float(m.group(1))*1000)
            try: return int(s)
            except: return 0

        posts.sort(key=lambda x: parse_score(x.get('score',0)), reverse=True)
        research_data += "\n=== TOP REDDIT POSTS ===\n"
        for p in posts[:30]:
            research_data += f"[{p.get('score','?')}] {p.get('title','')}\n"
            if p.get('comments'):
                for c in p['comments'][:3]:
                    research_data += f"  Comment [{c.get('score','?')}]: {c.get('body','')[:300]}\n"

    # Claims
    claims_path = "output/Epstein Deep Scrape/claims.json"
    if os.path.exists(claims_path):
        with open(claims_path) as f:
            claims = json.load(f)
        research_data += "\n=== NOTABLE CLAIMS FROM REDDIT ===\n"
        for c in claims[:40]:
            research_data += f"- [{c.get('score','?')}] {c.get('claim','')[:200]}\n"

    # YouTube transcripts (excerpts from the best ones)
    yt_dir = "output/Jeffrey Epstein Research/youtube"
    if os.path.isdir(yt_dir):
        research_data += "\n=== YOUTUBE TRANSCRIPT EXCERPTS ===\n"
        for fname in sorted(os.listdir(yt_dir)):
            if fname.endswith('.txt'):
                fpath = os.path.join(yt_dir, fname)
                with open(fpath) as f:
                    text = f.read()
                # Take highlights (first 500 + middle 500 words)
                words = text.split()
                excerpt = ' '.join(words[:500])
                if len(words) > 1500:
                    mid = len(words)//2
                    excerpt += '\n...\n' + ' '.join(words[mid:mid+500])
                research_data += f"\n[{fname}]:\n{excerpt}\n"

    # User profiles
    users_path = "output/Epstein Deep Scrape/user_profiles.json"
    if os.path.exists(users_path):
        with open(users_path) as f:
            users = json.load(f)
        research_data += "\n=== KEY REDDIT INVESTIGATORS ===\n"
        for user, data in list(users.items())[:10]:
            research_data += f"u/{user}: {data['total_posts']} posts, topics: {', '.join(data['titles'][:5])}\n"

    agent_log("trainer", f"Research data: {len(research_data)} chars", "info")

    # ═══ Phase 4: Write the script ═══
    agent_log("trainer", "Phase 4: Writing video essay script", "start")

    script_prompt = f"""You are writing a YouTube video essay script about the Jeffrey Epstein case, 
specifically focused on the PSYCHOLOGY OF COMPLICITY — how 200+ people enabled a monster.

## YOUR YOUTUBE TRAINING (Follow these patterns EXACTLY)
{pattern_analysis[:8000]}

## WHAT THIS VIDEO IS ABOUT
Title concepts: "The 200 People Who Watched It Happen" / "Why Nobody Stopped Jeffrey Epstein" / "The Psychology of Looking Away"

This is for a PSYCHOLOGY channel. The angle is NOT "Epstein was bad" (everyone knows that).
The angle IS: "What does it say about ALL OF US that hundreds of people — smart, powerful, educated people — watched this happen and did NOTHING?"

The psychological frameworks to weave in:
- Milgram Obedience Experiments (people can do terrible things when authority says it's OK)
- Bandura's Moral Disengagement (how humans switch off their conscience)
- Bystander Effect (diffusion of responsibility at scale)
- Groupthink (Irving Janis — the pressure to maintain consensus)
- Hannah Arendt's "Banality of Evil" (evil isn't special — it's mundane compliance)
- Cognitive Dissonance (I'm a good person, so what I'm seeing can't be what I think it is)

## RESEARCH DATA
{research_data[:15000]}

## SCRIPT REQUIREMENTS

1. **LENGTH**: 4000-5000 words (~25-30 min video)
2. **FORMAT**: YouTube video essay — NOT a documentary, NOT an article
3. **VOICE**: Direct, conversational, like you're telling a friend something that kept you up at night
4. **STRUCTURE**: 
   - Cold open (first 15 seconds MUST hook or they click away)
   - Opening question that creates an OPEN LOOP
   - Pattern interrupt every 60-90 seconds
   - Multiple "wait, what?" moments
   - Callback to the hook at the midpoint
   - Bigger callback at the end
   - Final line that recontextualizes EVERYTHING

5. **FORMATTING**:
   - [B-ROLL: description] for visual cues
   - [CUT TO: description] for hard visual cuts
   - [PAUSE 2s] for dramatic beats
   - [MUSIC: mood shift] when emotional tone changes
   - [GRAPHIC: description] for on-screen text/data
   - [TIMESTAMP XX:XX] every ~60 seconds
   - Paragraphs = one breath of narration (~15-20 seconds each)

6. **YOUTUBE-SPECIFIC TECHNIQUES** you MUST use:
   - Start mid-story (NOT with context)
   - Use second person ("You" not "we" or "one")
   - Short sentences for impact. Then longer ones for the complex ideas.
   - Rhetorical questions as transitions
   - "Here's the thing..." / "But that's not even the crazy part..." / "And this is where it gets dark..."
   - Tease future reveals: "We'll come back to that name later."
   - Pattern interrupts: change the rhythm, drop a stat, ask a question
   - End sections with mini-cliffhangers
   - THE PAYOFF LINE must connect to the opening 

7. **WHAT NOT TO DO**:
   - Don't start with "Jeffrey Epstein was..." (boring, everyone knows)
   - Don't list facts chronologically (that's a documentary, not an essay)
   - Don't be preachy or moralistic
   - Don't use academic language
   - Don't be gratuitous with crime details — this is psychology, not true crime
   - Don't tell the viewer what to think — lead them there

Write the COMPLETE script now. Every word counts. This needs to be a 10M+ views video."""

    agent_log("trainer", "Sending to DeepSeek V3.2 for script writing...", "analyze")

    try:
        resp = await asyncio.to_thread(lambda: client.chat.completions.create(
            model="deepseek-ai/deepseek-v3.2",
            messages=[
                {"role": "system", "content": "You are the best YouTube video essay scriptwriter in the world. Your scripts consistently get 10M+ views because of their retention patterns, emotional pacing, and 'holy shit' moments. You write like Nerdwriter meets JCS Criminal Psychology meets Johnny Harris."},
                {"role": "user", "content": script_prompt},
            ],
            temperature=0.75,
            max_tokens=16384,
        ))
        script = resp.choices[0].message.content
    except Exception as e:
        agent_log("trainer", f"DeepSeek error: {e}, trying QwQ", "warning")
        try:
            resp = await asyncio.to_thread(lambda: client.chat.completions.create(
                model="qwen/qwq-32b",
                messages=[
                    {"role": "system", "content": "You are the best YouTube video essay scriptwriter in the world."},
                    {"role": "user", "content": script_prompt},
                ],
                temperature=0.75,
                max_tokens=16384,
            ))
            script = resp.choices[0].message.content
        except Exception as e2:
            agent_log("trainer", f"QwQ error too: {e2}, using Llama", "warning")
            resp = await asyncio.to_thread(lambda: client.chat.completions.create(
                model="meta/llama-3.1-405b-instruct",
                messages=[
                    {"role": "system", "content": "You are the best YouTube video essay scriptwriter in the world."},
                    {"role": "user", "content": script_prompt},
                ],
                temperature=0.75,
                max_tokens=8192,
            ))
            script = resp.choices[0].message.content

    # Save
    script_path = os.path.join(OUTPUT, "epstein_psychology_script.md")
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(script)

    word_count = len(script.split())
    agent_log("trainer", f"Script written: {word_count} words", "success")

    console.print(Panel(
        f"📝 Script: {script_path}\n"
        f"📊 Words: {word_count}\n"
        f"🎯 Training data: {total_vids} videos analyzed\n"
        f"📚 Research data: {len(research_data)//1000}KB fed in",
        title="[bold green]✅ Script Complete[/bold green]",
        border_style="green",
    ))


if __name__ == "__main__":
    asyncio.run(main())
