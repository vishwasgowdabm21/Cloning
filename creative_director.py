"""
Creative Director — Dynamic Script Generator
Replaces hardcoded Epstein scripts with real LLM-driven research and narrative generation.
Supports any topic. Uses OpenAI/Claude API for actual research synthesis.
"""

import os
import json
import asyncio
from typing import List, Dict, Optional

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


NARRATIVE_STRUCTURES = {
    "exposé": {
        "description": "Reveal buried truth, build tension, deliver evidence",
        "beats": ["hook_revelation", "proof", "escalation", "implications", "payoff"],
    },
    "explainer": {
        "description": "Break down a complex topic for a general audience",
        "beats": ["hook_question", "context", "breakdown", "counterpoint", "synthesis"],
    },
    "essay": {
        "description": "Personal analytical deep dive with thesis",
        "beats": ["cold_open", "thesis", "evidence_1", "evidence_2", "reframe", "conclusion"],
    },
    "timeline": {
        "description": "Chronological event breakdown with stakes",
        "beats": ["hook_now", "origins", "escalation", "turning_point", "aftermath"],
    },
    "debate": {
        "description": "Two sides, real analysis, verdict",
        "beats": ["framing", "side_a", "side_b", "crossfire", "verdict"],
    },
}

STYLE_PACKS = {
    "editorial-documentary": {
        "motionPreset": "documentary-push",
        "captionStyle": "editorial-word-by-word",
        "fontPair": "documentary-sans",
        "textureHint": "grain-matte",
        "transitionHint": "soft-fade",
        "colorGrade": "desaturated-cool",
    },
    "hybrid-social-explainer": {
        "motionPreset": "parallax-glide",
        "captionStyle": "chunked-explainer",
        "fontPair": "hybrid-sans",
        "textureHint": "xerox-paper",
        "transitionHint": "match-cut",
        "colorGrade": "warm-neutral",
    },
    "bold-motion-explainer": {
        "motionPreset": "urgent-cut",
        "captionStyle": "chunked-explainer",
        "fontPair": "social-condensed",
        "textureHint": "film-grain-gold",
        "transitionHint": "hard-cut",
        "colorGrade": "high-contrast",
    },
}

SCRIPT_SYSTEM_PROMPT = """You are a world-class documentary video essay writer.
Your scripts sound like they were written by a journalist who also loves cinema.
Every sentence earns its place. You write for ears, not eyes — short sentences, rhythm, breath.

You MUST follow this structure exactly:
- Hook: First 3 sentences must stop a scroll. No "In this video..." openings. Start with a fact, a contradiction, or an image.
- Visual cues: Every paragraph gets a [VISUAL: <specific scene description>] tag on its own line.
- Pacing: Mark natural pause points with [BEAT] on their own line.
- Duration math: ~130 words per minute at documentary pace. Target requested duration.
- End with something that makes people comment.

Output format: Pure script text with [VISUAL: ...] and [BEAT] inline tags. No headers, no markdown."""

SCRIPT_USER_PROMPT = """Write a {duration}-second video essay script about: {topic}

Narrative structure: {structure_type} — {structure_desc}
Style: {style}
Target platform: {platform}

Research context:
{research_context}

Important: Include specific facts, dates, names, numbers. No vague claims.
Write exactly {word_count} words (±10%)."""


class CreativeDirector:
    """
    Generates high-quality video scripts from any topic using LLM synthesis.
    Falls back gracefully through available models.
    """

    def __init__(self):
        self.openai_client = None
        self.anthropic_client = None
        self._init_clients()

    def _init_clients(self):
        openai_key = os.getenv("OPENAI_API_KEY")
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        nim_key = os.getenv("NVIDIA_API_KEY")

        if OPENAI_AVAILABLE:
            if openai_key:
                self.openai_client = OpenAI(api_key=openai_key)
            elif nim_key:
                # Use NVIDIA NIM as OpenAI-compatible endpoint
                self.openai_client = OpenAI(
                    base_url=os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
                    api_key=nim_key,
                )

        if ANTHROPIC_AVAILABLE and anthropic_key:
            self.anthropic_client = anthropic.Anthropic(api_key=anthropic_key)

    def _call_llm(self, system: str, user: str, max_tokens: int = 2000) -> str:
        """Call best available LLM. Priority: Anthropic → OpenAI/NIM."""
        if self.anthropic_client:
            resp = self.anthropic_client.messages.create(
                model="claude-opus-4-6",
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return resp.content[0].text

        if self.openai_client:
            resp = self.openai_client.chat.completions.create(
                model=os.getenv("LLM_MODEL", "meta/llama-3.3-70b-instruct"),
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=max_tokens,
                temperature=0.85,
            )
            return resp.choices[0].message.content

        raise RuntimeError(
            "No LLM available. Set ANTHROPIC_API_KEY, OPENAI_API_KEY, or NVIDIA_API_KEY."
        )

    def generate_script(
        self,
        topic: str,
        duration: int = 60,
        structure_type: str = "exposé",
        style_pack: str = "editorial-documentary",
        platform: str = "youtube",
        research_context: str = "",
    ) -> Dict:
        """Generate a single script for a topic."""
        structure = NARRATIVE_STRUCTURES.get(structure_type, NARRATIVE_STRUCTURES["exposé"])
        style = STYLE_PACKS.get(style_pack, STYLE_PACKS["editorial-documentary"])
        word_count = int(duration * 130 / 60)

        user_prompt = SCRIPT_USER_PROMPT.format(
            duration=duration,
            topic=topic,
            structure_type=structure_type,
            structure_desc=structure["description"],
            style=style_pack,
            platform=platform,
            research_context=research_context or f"General knowledge about: {topic}",
            word_count=word_count,
        )

        script_text = self._call_llm(SCRIPT_SYSTEM_PROMPT, user_prompt, max_tokens=2500)

        # Extract visual cues from script
        visual_cues = []
        for line in script_text.split("\n"):
            line = line.strip()
            if line.startswith("[VISUAL:") and line.endswith("]"):
                visual_cues.append(line[8:-1].strip())

        return {
            "title": self._generate_title(topic, structure_type),
            "topic": topic,
            "structure": structure_type,
            "style_pack": style_pack,
            "style": style,
            "platform": platform,
            "duration": duration,
            "voice_text": script_text,
            "visual_cues": visual_cues,
            "word_count": len(script_text.split()),
            "channel": self._infer_channel(topic),
        }

    def generate_scripts(
        self,
        topic: str,
        count: int = 3,
        duration: int = 60,
        platforms: Optional[List[str]] = None,
    ) -> List[Dict]:
        """Generate multiple script variants for a topic (different structures/styles)."""
        if platforms is None:
            platforms = ["youtube"]

        structures = list(NARRATIVE_STRUCTURES.keys())
        scripts = []

        for i in range(min(count, len(structures))):
            structure = structures[i % len(structures)]
            style = list(STYLE_PACKS.keys())[i % len(STYLE_PACKS)]
            platform = platforms[i % len(platforms)]
            try:
                script = self.generate_script(
                    topic=topic,
                    duration=duration,
                    structure_type=structure,
                    style_pack=style,
                    platform=platform,
                )
                scripts.append(script)
            except Exception as e:
                print(f"[CreativeDirector] Failed to generate script {i+1}: {e}")

        return scripts

    def _generate_title(self, topic: str, structure: str) -> str:
        """Generate a click-worthy title for the script."""
        prompt = f"""Generate 1 click-worthy YouTube title for a {structure}-style video about: {topic}
Rules: Under 70 chars. No clickbait words like "SHOCKING" or "YOU WON'T BELIEVE".
Make it specific, intriguing, journalistic. Just the title, no explanation."""
        try:
            return self._call_llm("You write precise, journalistic YouTube titles.", prompt, max_tokens=50).strip().strip('"')
        except Exception:
            return topic.upper()[:70]

    def _infer_channel(self, topic: str) -> str:
        """Infer the best channel category from topic."""
        topic_lower = topic.lower()
        if any(w in topic_lower for w in ["politics", "government", "election", "trump", "biden", "scandal"]):
            return "Political Analysis"
        if any(w in topic_lower for w in ["tv", "show", "film", "movie", "series", "episode", "bojack", "netflix"]):
            return "Pop Culture Essays"
        if any(w in topic_lower for w in ["tech", "ai", "silicon", "startup", "apple", "google"]):
            return "Tech Deep Dives"
        if any(w in topic_lower for w in ["crime", "murder", "trial", "case", "investigation"]):
            return "True Crime"
        if any(w in topic_lower for w in ["history", "war", "empire", "revolution"]):
            return "History"
        return "Documentary"


if __name__ == "__main__":
    import sys
    topic = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "The collapse of the FTX crypto exchange"
    cd = CreativeDirector()
    print(f"Generating script for: {topic}\n")
    scripts = cd.generate_scripts(topic=topic, count=1, duration=90)
    print(json.dumps(scripts, indent=2))
