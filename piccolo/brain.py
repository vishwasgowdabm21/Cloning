#!/usr/bin/env python3
"""
piccolo.brain — The Director

Thinks like the intersection of:
  a documentary filmmaker (pacing, emotional arc)
  an autonomous system (perceive → predict → plan → act)
  a visual designer (what the eye lands on, what it remembers)

Takes a script. Returns a scene plan where every scene knows:
  - what it says
  - what it shows (image prompt ready for Flux)
  - how it moves (layer kinds + motion intent)
  - when it changes
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from openai import OpenAI


# ─── defaults ────────────────────────────────────────────────────────────────

NIM_BASE_URL    = "https://integrate.api.nvidia.com/v1"
LLM_MODEL       = "meta/llama-3.3-70b-instruct"
VISION_MODEL    = "meta/llama-3.2-90b-vision-instruct"


# ─── helpers ─────────────────────────────────────────────────────────────────

def _json_from(raw: str) -> dict | list:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\[{].*?[\]}])\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    for candidate in sorted(re.findall(r"[\[{][\s\S]*?[\]}]", text), key=len, reverse=True):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError("No valid JSON found in model output")


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:48]


# ─── Brain ────────────────────────────────────────────────────────────────────

class Brain:
    """
    The Director. It reads the script and tells every frame what to be.

    Two passes:
      1. plan()  — structural edit: scene boundaries, pacing, emotional arc
      2. enrich() — visual design: per-scene Flux prompts, layer kinds,
                    text-card decisions, motion intent

    The two-pass approach mirrors how a real director works:
    first you cut for rhythm, then you design for feeling.
    """

    def __init__(self, api_key: str, base_url: str = NIM_BASE_URL,
                 llm: str = LLM_MODEL, vision: str = VISION_MODEL):
        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self.llm = llm
        self.vision = vision

    # ── internal calls ────────────────────────────────────────────────────────

    def _chat(self, user: str, system: str = "", max_tokens: int = 4000) -> str:
        msgs: list[dict] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": user})
        r = self.client.chat.completions.create(
            model=self.llm, messages=msgs,
            temperature=0.35, max_tokens=max_tokens,
        )
        return r.choices[0].message.content or ""

    def _see(self, image_path: Path, question: str) -> str:
        import base64
        ext = image_path.suffix.lower()
        mime = "png" if ext == ".png" else "jpeg"
        b64 = base64.b64encode(image_path.read_bytes()).decode()
        r = self.client.chat.completions.create(
            model=self.vision,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": question},
                    {"type": "image_url",
                     "image_url": {"url": f"data:image/{mime};base64,{b64}"}},
                ],
            }],
            temperature=0.2, max_tokens=600,
        )
        return r.choices[0].message.content or ""

    # ── pass 1: structural plan ───────────────────────────────────────────────

    def plan(self, title: str, script: str, duration_sec: int,
             max_scenes: int = 22) -> list[dict]:
        """
        Read script → return ordered list of scenes.
        Each scene has: id, startSec, durationSec, headline, intent,
                        voiceover, keywords, visual_type
        visual_type ∈ {"image", "text_card", "parallax", "stat"}
        """
        prompt = f"""You are cutting a documentary. Think in rhythm and emotion, not just information.

Title: {title}
Duration: {duration_sec}s
Max scenes: {max_scenes}

SCRIPT:
{script[:20000]}

Return a JSON array of scenes. Each scene:
{{
  "id": "s01",
  "startSec": 0,
  "durationSec": 7,
  "headline": "short punchy line (all caps for impact, lowercase for intimacy)",
  "intent": "what this moment does emotionally or narratively",
  "voiceover": "the exact script line(s) playing here",
  "keywords": ["..."],
  "visual_type": "image | text_card | parallax | stat",
  "stat_value": "only when visual_type=stat, e.g. '65%'",
  "stat_color": "only when stat — 'red' | 'white' | 'gold'"
}}

Rules:
- startSec is cumulative (each starts where the last ends)
- durationSec: text_card=4-6, stat=3-5, image=6-12, parallax=8-14
- visual_type = text_card for pure title cards, stats, and quotes
- visual_type = stat for a single number/percentage that hits hard
- visual_type = parallax when there is a KEY SUBJECT that deserves foreground/background separation
- visual_type = image for everything else
- Hook the viewer in the first 2 scenes. End with something that lingers.
- No markdown. Return the JSON array only.
""".strip()

        raw = self._chat(prompt)
        try:
            scenes = _json_from(raw)
            if isinstance(scenes, dict) and "scenes" in scenes:
                scenes = scenes["scenes"]
            assert isinstance(scenes, list)
        except Exception:
            scenes = self._fallback_plan(script, duration_sec, max_scenes)

        return self._normalize(scenes, max_scenes)

    def _fallback_plan(self, script: str, duration_sec: int,
                       max_scenes: int) -> list[dict]:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", script) if b.strip()]
        blocks = blocks[:max_scenes] or [script[:400]]
        per = max(6, duration_sec // len(blocks))
        result = []
        for i, b in enumerate(blocks, 1):
            line = b.splitlines()[0][:100]
            result.append({
                "id": f"s{i:02d}",
                "startSec": (i - 1) * per,
                "durationSec": per,
                "headline": line,
                "intent": "progress narrative",
                "voiceover": b[:400],
                "keywords": re.findall(r"[a-zA-Z]{5,}", b)[:6],
                "visual_type": "image",
            })
        return result

    def _normalize(self, scenes: list, max_scenes: int) -> list[dict]:
        out = []
        cursor = 0
        for i, s in enumerate(scenes[:max_scenes], 1):
            if not isinstance(s, dict):
                continue
            vtype = str(s.get("visual_type", "image"))
            if vtype not in ("image", "text_card", "parallax", "stat"):
                vtype = "image"

            dur_defaults = {"text_card": 5, "stat": 4, "parallax": 10, "image": 8}
            dur = int(s.get("durationSec", dur_defaults[vtype]))
            dur = max(3, min(dur, 16))

            headline = str(s.get("headline", f"Scene {i}"))[:140]
            out.append({
                "id": str(s.get("id", f"s{i:02d}")),
                "startSec": cursor,
                "durationSec": dur,
                "headline": headline,
                "intent": str(s.get("intent", ""))[:200],
                "voiceover": str(s.get("voiceover", ""))[:800],
                "keywords": [str(k)[:40] for k in (s.get("keywords") or [])[:8]],
                "visual_type": vtype,
                "stat_value": str(s.get("stat_value", "")) if vtype == "stat" else "",
                "stat_color": str(s.get("stat_color", "white")) if vtype == "stat" else "white",
            })
            cursor += dur
        return out

    # ── pass 2: visual enrichment ─────────────────────────────────────────────

    def enrich(self, scenes: list[dict], style: str = "documentary") -> list[dict]:
        """
        For each image/parallax scene, generate a Flux image prompt.
        Text cards and stats don't need generation — they render from text.
        """
        to_enrich = [s for s in scenes if s["visual_type"] in ("image", "parallax")]
        if not to_enrich:
            return scenes

        # Batch prompt generation — one LLM call for all scenes
        scene_list = "\n".join(
            f'{s["id"]}: [{s["visual_type"]}] {s["headline"]} | '
            f'voiceover: "{s["voiceover"][:120]}" | keywords: {s["keywords"]}'
            for s in to_enrich
        )

        prompt = f"""You are a cinematographer and visual designer generating prompts for a Flux image model.

Style: {style} — think cinematic stills, documentary photography, editorial design.
Each image will be used as a video frame. It needs to: hold attention for 6-12 seconds,
work at 1920x1080, have a clear subject with negative space for text overlay.

For each scene ID below, write a Flux generation prompt (70-120 words):
- Be specific about lighting, mood, composition, color palette
- If visual_type=image: wide establishing shot or symbolic still
- If visual_type=parallax: the scene will have a SUBJECT cut out from a background.
  Write TWO prompts: bg_prompt (the background environment) and fg_prompt (the isolated subject,
  centered, on a plain white background, full body, perfect for background removal)

Scenes:
{scene_list}

Return JSON array:
[
  {{"id": "s01", "flux_prompt": "...", "bg_prompt": null, "fg_prompt": null}},
  {{"id": "s02", "flux_prompt": null, "bg_prompt": "...", "fg_prompt": "..."}}
]
No markdown. JSON only.
""".strip()

        raw = self._chat(prompt, max_tokens=3000)
        try:
            enrichments = _json_from(raw)
            if not isinstance(enrichments, list):
                enrichments = []
        except Exception:
            enrichments = []

        enrich_map: dict[str, dict] = {e["id"]: e for e in enrichments if isinstance(e, dict)}

        for scene in scenes:
            if scene["visual_type"] not in ("image", "parallax"):
                continue
            e = enrich_map.get(scene["id"], {})
            scene["flux_prompt"] = e.get("flux_prompt") or self._fallback_prompt(scene)
            scene["bg_prompt"] = e.get("bg_prompt") or ""
            scene["fg_prompt"] = e.get("fg_prompt") or ""

        return scenes

    def _fallback_prompt(self, scene: dict) -> str:
        kw = " ".join(scene.get("keywords", [])[:4])
        return (
            f"Documentary cinematic still: {scene['headline']}. "
            f"Context: {scene['intent']}. Keywords: {kw}. "
            f"Dramatic lighting, high contrast, editorial quality, 4K."
        )

    # ── vision QA ─────────────────────────────────────────────────────────────

    def review_frame(self, frame_path: Path) -> dict:
        """
        Look at a rendered frame through a director's eye.
        Returns: score (0-100), issues (list), composition note.
        """
        note = self._see(
            frame_path,
            "You are a post-production director reviewing a documentary frame. "
            "Evaluate: (1) text readability, (2) visual hierarchy, "
            "(3) emotional impact, (4) composition clarity. "
            "Reply in JSON: {score: 0-100, issues: [...], note: '...'}. "
            "Be precise. No markdown."
        )
        try:
            return _json_from(note) if isinstance(_json_from(note), dict) else {"score": 70, "issues": [], "note": note}
        except Exception:
            return {"score": 70, "issues": [], "note": note}

    def review_render(self, video_path: Path,
                      sample_every: int = 6, max_frames: int = 20) -> dict:
        """
        Extract frames from a rendered video, review each, synthesize.
        Returns: overall_score, major_issues, quick_fixes, frame_notes.
        """
        import base64
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory(prefix="piccolo_qa_") as tmp:
            frame_dir = Path(tmp)
            def extract_frames(interval: int) -> list[Path]:
                for old_frame in frame_dir.glob("f_*.jpg"):
                    old_frame.unlink()
                subprocess.run([
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(video_path),
                    "-vf", f"fps=1/{max(interval, 1)}",
                    str(frame_dir / "f_%04d.jpg"),
                ], check=True)
                return sorted(frame_dir.glob("f_*.jpg"))[:max_frames]

            frames = extract_frames(sample_every)
            if not frames:
                frames = extract_frames(1)
            frame_notes = [
                {"frame": f.name, **self.review_frame(f)}
                for f in frames
            ]

        scores = [n.get("score", 70) for n in frame_notes]
        avg = sum(scores) / max(len(scores), 1)

        synthesis_prompt = (
            "Synthesize these frame reviews into a final QA report. "
            "Return JSON: {overall_score: 0-100, major_issues: [...], quick_fixes: [...]}. "
            f"Frame notes: {json.dumps(frame_notes[:8])}"
        )
        raw = self._chat(synthesis_prompt, max_tokens=1200)
        try:
            summary = _json_from(raw)
            if not isinstance(summary, dict):
                raise ValueError("QA synthesis did not return an object")
        except Exception:
            summary = {
                "overall_score": round(avg),
                "major_issues": [],
                "quick_fixes": [],
            }

        return {"frame_notes": frame_notes, "summary": summary}
