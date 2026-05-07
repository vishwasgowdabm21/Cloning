#!/usr/bin/env python3
"""
Turn a documentary script into a concrete sourcing plan.

The planner outputs:
- open-source search requests for the contextual asset broker
- portrait card suggestions for named figures
- quote card suggestions for direct testimony beats
- illustration prompts for narrated situations that benefit from generated art

It prefers NVIDIA NIM reasoning when available, but falls back to deterministic
heuristics so the prep flow still works offline.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_MODEL = os.getenv(
    "NIM_REASONING_MODEL",
    os.getenv("NIM_CHAT_MODEL", "meta/llama-3.3-70b-instruct"),
)
PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_SCRIPT_PATH = PROJECT_DIR / "input" / "current_script.txt"
DEFAULT_TIMESTAMPS_PATH = PROJECT_DIR / "src" / "assets" / "audio" / "timestamps.json"
DEFAULT_PLAN_PATH = PROJECT_DIR / "notes" / "editorial_asset_plan.json"
DEFAULT_REQUESTS_PATH = PROJECT_DIR / "notes" / "editorial_asset_requests.json"
DEFAULT_ILLUSTRATION_PATH = PROJECT_DIR / "notes" / "editorial_illustration_prompts.json"

ALLOWED_PROVIDERS = ["openverse", "loc", "wikimedia", "nasa", "met", "artic", "cma"]
HOUSE_ILLUSTRATION_STYLE = (
    "16:9 restrained documentary illustration, graphite pencil and ink wash, "
    "muted sepia and ash-gray palette, natural paper grain, cinematic shadows, "
    "editorial realism, non-graphic, tasteful, no text"
)

DEFAULT_PROVIDER_ORDER = {
    "background": ["openverse", "loc", "artic", "cma", "wikimedia", "met"],
    "portrait": ["wikimedia", "loc", "openverse", "artic", "cma"],
    "document": ["loc", "wikimedia", "openverse", "met", "artic"],
    "concept": ["artic", "cma", "openverse", "met", "wikimedia"],
}

FALLBACK_REQUESTS = [
    {
        "slug": "little_saint_james",
        "query": "Little Saint James U.S. Virgin Islands",
        "kind": "place",
        "role": "background",
        "providers": ["openverse", "wikimedia", "loc"],
        "match": ["little saint james", "caribbean", "island", "open water"],
        "max_uses": 3,
        "notes": "Use only when the narration is about the island, water, or isolation.",
    },
    {
        "slug": "fbi_headquarters",
        "query": "J. Edgar Hoover Building FBI headquarters",
        "kind": "institution",
        "role": "background",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["fbi", "federal bureau", "bureau"],
        "max_uses": 2,
        "notes": "Prefer a real FBI building or office exterior over random police imagery.",
    },
    {
        "slug": "martin_seligman",
        "query": "Martin Seligman",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["martin seligman", "seligman"],
        "max_uses": 1,
        "notes": "Portrait or lecture image for a referenced scientist.",
    },
]

FALLBACK_PROFILE_CARDS = [
    {
        "slug": "martin_seligman",
        "name": "Martin Seligman",
        "detail": "Psychologist",
        "years": "1942-",
        "label": "Research Context",
        "match_phrases": ["martin seligman", "seligman"],
    },
    {
        "slug": "donald_dutton",
        "name": "Donald Dutton",
        "detail": "Psychology Researcher",
        "label": "Research Context",
        "match_phrases": ["donald dutton", "dutton"],
    },
    {
        "slug": "susan_painter",
        "name": "Susan Painter",
        "detail": "Research Co-Author",
        "label": "Research Context",
        "match_phrases": ["susan painter", "painter"],
    },
]

FALLBACK_QUOTE_CARDS = [
    {
        "quote": "One of the best days of my life.",
        "source": "Maria Farmer",
        "context": "Reacting to the public release of her 1996 FBI complaint in December 2025.",
        "label": "Direct Quote",
        "match_phrases": ["one of the best days of my life", "maria farmer"],
    },
    {
        "quote": "I stopped fighting back. I realized very early on, he was going to do what he was going to do.",
        "source": "Shantay Davies",
        "context": "Victim testimony used here to explain survival responses under coercion.",
        "label": "Victim Testimony",
        "match_phrases": ["i stopped fighting back", "shantay davies"],
    },
]

FALLBACK_ILLUSTRATIONS = [
    {
        "slug": "caribbean_escape_night",
        "asset": "editorial/caribbean_escape_night.png",
        "headline": "She tried the water.",
        "subtext": "A restrained, non-graphic opening illustration for attempted escape.",
        "kicker": "Narrated Reconstruction",
        "match_phrases": ["15-year-old girl in the caribbean", "caribbean at night"],
        "prompt": (
            f"{HOUSE_ILLUSTRATION_STYLE}. Calm Caribbean shoreline at dusk, distant lone teenage silhouette near the water, "
            "moonlit sea, respectful distance, isolation and uncertainty, documentary reconstruction, no facial detail, no text."
        ),
    },
    {
        "slug": "fbi_hangup",
        "asset": "editorial/fbi_hangup.png",
        "headline": "The call ended. The machine kept going.",
        "subtext": "Use a stylized bureaucratic image instead of another unrelated screenshot.",
        "kicker": "Institutional Failure",
        "match_phrases": ["the fbi hung up on her", "hung up on her"],
        "prompt": (
            f"{HOUSE_ILLUSTRATION_STYLE}. A lonely desk phone and anonymous federal office corridor, "
            "fluorescent light, paperwork, institutional indifference, cold shadows, no text."
        ),
    },
]

ENTITY_LOOKUPS = {
    "martin seligman": ("person", "portrait"),
    "donald dutton": ("person", "portrait"),
    "susan painter": ("person", "portrait"),
    "maria farmer": ("person", "portrait"),
    "shantay davies": ("person", "portrait"),
    "sarah ransom": ("person", "portrait"),
    "leslie wexner": ("person", "portrait"),
    "ghislaine maxwell": ("person", "portrait"),
    "jeffrey epstein": ("person", "portrait"),
    "bill clinton": ("person", "portrait"),
    "donald trump": ("person", "portrait"),
    "fbi": ("institution", "background"),
    "little saint james": ("place", "background"),
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    matches = re.findall(r"\{[\s\S]*\}", text)
    for candidate in sorted(matches, key=len, reverse=True):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("Planner response was not valid JSON.")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:80] or "asset_request"


def _trim_list(values: Any, limit: int = 8) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values[:limit]:
        text = " ".join(str(value).strip().split())
        if not text:
            continue
        lowered = text.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        cleaned.append(text)
    return cleaned


def _compact_story_outline(timestamps: dict[str, Any] | None, script_text: str) -> str:
    segments = []
    if isinstance(timestamps, dict):
        segments = timestamps.get("segments", [])
    if not isinstance(segments, list) or not segments:
        lines = [line.strip() for line in script_text.splitlines() if line.strip()]
        return "\n".join(f"- {line}" for line in lines[:18])

    outline: list[str] = []
    buffer_text: list[str] = []
    bucket_start: float | None = None
    bucket_end: float | None = None

    for segment in segments:
        text = " ".join(str(segment.get("text", "")).split())
        if not text:
            continue
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", start))
        if bucket_start is None:
            bucket_start = start
        if bucket_end is None:
            bucket_end = end
        if end - bucket_start > 18.0 or len(" ".join(buffer_text)) > 240:
            outline.append(f"- {bucket_start:06.2f}-{bucket_end:06.2f}: {' '.join(buffer_text)}")
            buffer_text = [text]
            bucket_start = start
            bucket_end = end
        else:
            buffer_text.append(text)
            bucket_end = end

    if buffer_text and bucket_start is not None and bucket_end is not None:
        outline.append(f"- {bucket_start:06.2f}-{bucket_end:06.2f}: {' '.join(buffer_text)}")
    return "\n".join(outline[:28])


def _default_providers_for(role: str) -> list[str]:
    return list(DEFAULT_PROVIDER_ORDER.get(role, DEFAULT_PROVIDER_ORDER["background"]))


def _normalize_request(item: dict[str, Any]) -> dict[str, Any] | None:
    query = " ".join(str(item.get("query", "")).split())
    if not query:
        return None
    kind = str(item.get("kind") or "concept").strip().lower()
    role = str(item.get("role") or "background").strip().lower()
    slug = _slug(str(item.get("slug") or query))
    providers = [provider for provider in _trim_list(item.get("providers"), limit=6) if provider in ALLOWED_PROVIDERS]
    if not providers:
        providers = _default_providers_for(role)
    else:
        for provider in _default_providers_for(role):
            if provider not in providers:
                providers.append(provider)
            if len(providers) >= 4:
                break
    match = _trim_list(item.get("match") or item.get("match_phrases"), limit=10)
    notes = " ".join(str(item.get("notes") or item.get("visual_objective") or "").split())
    avoid = _trim_list(item.get("avoid"), limit=8)
    try:
        max_uses = int(item.get("max_uses", 1))
    except Exception:
        max_uses = 1
    max_uses = min(max(max_uses, 1), 4)

    return {
        "slug": slug,
        "query": query,
        "kind": kind,
        "role": role,
        "providers": providers,
        "match": match,
        "max_uses": max_uses,
        "notes": notes,
        "avoid": avoid,
    }


def _normalize_profile_card(item: dict[str, Any]) -> dict[str, Any] | None:
    name = " ".join(str(item.get("name", "")).split())
    if not name:
        return None
    slug = _slug(str(item.get("slug") or name))
    match_phrases = _trim_list(item.get("match_phrases") or item.get("match"), limit=8)
    if not match_phrases:
        match_phrases = [name.lower()]
    detail = " ".join(str(item.get("detail") or "").split())
    raw_label = " ".join(str(item.get("label") or "").split())
    if not raw_label or raw_label.lower() == "referenced figure":
        lowered_detail = detail.lower()
        if any(token in lowered_detail for token in ("psychologist", "research", "scientist", "co-author")):
            raw_label = "Research Context"
        else:
            raw_label = "Contextual Figure"
    return {
        "slug": slug,
        "name": name,
        "detail": detail,
        "years": " ".join(str(item.get("years") or "").split()),
        "label": raw_label,
        "match_phrases": match_phrases,
    }


def _normalize_quote_card(item: dict[str, Any]) -> dict[str, Any] | None:
    quote = " ".join(str(item.get("quote", "")).split())
    source = " ".join(str(item.get("source", "")).split())
    if not quote or not source:
        return None
    match_phrases = _trim_list(item.get("match_phrases") or item.get("match"), limit=8)
    if not match_phrases:
        match_phrases = [quote[:90]]
    return {
        "quote": quote,
        "source": source,
        "context": " ".join(str(item.get("context") or "").split()),
        "label": " ".join(str(item.get("label") or "Quoted Material").split()),
        "match_phrases": match_phrases,
    }


def _normalize_illustration(item: dict[str, Any]) -> dict[str, Any] | None:
    headline = " ".join(str(item.get("headline", "")).split())
    if not headline:
        return None
    slug = _slug(str(item.get("slug") or headline))
    asset = " ".join(str(item.get("asset") or "").split()) or f"editorial/{slug}.png"
    match_phrases = _trim_list(item.get("match_phrases") or item.get("match"), limit=8)
    prompt = " ".join(str(item.get("prompt") or "").split())
    if not prompt:
        scene_desc = " ".join(
            part for part in [headline, str(item.get("subtext") or ""), str(item.get("kicker") or "")] if part
        )
        prompt = f"{HOUSE_ILLUSTRATION_STYLE}. {scene_desc}. No text."
    elif HOUSE_ILLUSTRATION_STYLE.lower() not in prompt.lower():
        prompt = f"{HOUSE_ILLUSTRATION_STYLE}. {prompt} No text."
    if any(token in prompt.lower() for token in ["sexual assault", "abuser", "abuse", "victim", "underage"]):
        prompt = (
            f"{prompt.rstrip('. ')}. Use symbolic silhouettes and environmental storytelling only, "
            "with no physical contact and no explicit violence."
        )
    return {
        "slug": slug,
        "asset": asset,
        "headline": headline,
        "subtext": " ".join(str(item.get("subtext") or "").split()),
        "kicker": " ".join(str(item.get("kicker") or "Narrated Reconstruction").split()),
        "match_phrases": match_phrases,
        "prompt": prompt,
    }


def _dedupe_items(items: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        marker = str(item.get(key) or "").lower()
        if not marker or marker in seen:
            continue
        seen.add(marker)
        cleaned.append(item)
    return cleaned


def _script_contains_any(script_text: str, phrases: list[str]) -> bool:
    lowered = script_text.lower()
    return any(phrase.lower() in lowered for phrase in phrases if phrase)


def _heuristic_plan(script_text: str, timestamps: dict[str, Any] | None) -> dict[str, Any]:
    lowered = script_text.lower()
    requests = list(FALLBACK_REQUESTS)
    profile_cards = list(FALLBACK_PROFILE_CARDS)
    quote_cards = list(FALLBACK_QUOTE_CARDS)
    illustrations = list(FALLBACK_ILLUSTRATIONS)

    for entity, (kind, role) in ENTITY_LOOKUPS.items():
        if entity not in lowered:
            continue
        if any(item["slug"] == _slug(entity) for item in requests):
            continue
        query = entity.title() if entity != "fbi" else "J. Edgar Hoover Building FBI headquarters"
        requests.append(
            {
                "slug": _slug(entity),
                "query": query,
                "kind": kind,
                "role": role,
                "providers": _default_providers_for(role),
                "match": [entity],
                "max_uses": 1 if role == "portrait" else 2,
                "notes": "Auto-added from a named entity in the script.",
            }
        )

    if "dinner part" in lowered or "whispered at dinner parties" in lowered:
        illustrations.append(
            {
                "slug": "dinner_party_whispers",
                "asset": "editorial/dinner_party_whispers.png",
                "headline": "The room protects itself.",
                "subtext": "Abstract social tableaux work better than unrelated coverage when the narration is about collective complicity.",
                "kicker": "Social Context",
                "match_phrases": ["dinner parties", "whispered at dinner parties"],
                "prompt": (
                    f"{HOUSE_ILLUSTRATION_STYLE}. Affluent dinner party silhouettes, candlelight, whispered conversation, "
                    "faces obscured by shadow, complicity, tasteful noir mood, no text."
                ),
            }
        )

    if "scientist" in lowered or "psychologist" in lowered:
        requests.append(
            {
                "slug": "learned_helplessness_experiment",
                "query": "learned helplessness experiment psychology",
                "kind": "concept",
                "role": "document",
                "providers": ["loc", "wikimedia", "openverse", "met"],
                "match": ["learned helplessness", "psychologist", "scientist"],
                "max_uses": 2,
                "notes": "Use real research imagery or documents when discussing the science.",
            }
        )

    return {
        "source": "heuristic",
        "requests": requests,
        "profile_cards": profile_cards,
        "quote_cards": quote_cards,
        "illustrated_moments": illustrations,
        "editorial_notes": [
            "Prefer direct portraits and buildings when named entities are spoken aloud.",
            "Use generated illustration only when the narration describes a situation with no strong open-source visual equivalent.",
        ],
        "story_outline": _compact_story_outline(timestamps, script_text),
    }


def _llm_plan(script_text: str, timestamps: dict[str, Any] | None) -> dict[str, Any]:
    if OpenAI is None:
        raise RuntimeError("openai package is not installed")
    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing")

    client = OpenAI(
        base_url=os.getenv("NVIDIA_NIM_BASE_URL", DEFAULT_BASE_URL),
        api_key=api_key,
    )
    outline = _compact_story_outline(timestamps, script_text)
    prompt = f"""
You are an editorial image producer for a documentary video system.

Your job is to decide what visuals the sourcer should fetch or generate.
Do not be vague. Think like an aggressive documentary editor:
- if a named person appears, prefer a real portrait request
- if an institution appears, prefer a real building or official context image
- if a narrated situation has no trustworthy direct image, use a generated illustration
- do not suggest random generic mood images if a specific contextual image exists
- avoid exploitative or graphic imagery
- do not suggest copyrighted newsroom screenshots as the default

Allowed open-source providers: {", ".join(ALLOWED_PROVIDERS)}.
When you choose providers, pick from that exact set.

Return JSON only with this schema:
{{
  "requests": [
    {{
      "slug": "short_slug",
      "query": "search query",
      "kind": "person|place|institution|concept|social-scene|document|mood-scene",
      "role": "portrait|background|document|concept",
      "providers": ["wikimedia", "loc"],
      "match_phrases": ["script phrase", "nearby phrase"],
      "max_uses": 1,
      "notes": "why this belongs"
    }}
  ],
  "profile_cards": [
    {{
      "slug": "martin_seligman",
      "name": "Martin Seligman",
      "detail": "Psychologist",
      "years": "1942-",
      "label": "Referenced Figure",
      "match_phrases": ["martin seligman", "seligman"]
    }}
  ],
  "quote_cards": [
    {{
      "quote": "Exact quote to feature",
      "source": "Speaker",
      "context": "Who said it and why it matters",
      "label": "Victim Testimony|Direct Quote|Archived Statement",
      "match_phrases": ["a phrase from the script"]
    }}
  ],
  "illustrated_moments": [
    {{
      "slug": "fbi_hangup",
      "headline": "Short editorial headline",
      "subtext": "Why this scene should be illustrated",
      "kicker": "Narrated Reconstruction|Institutional Failure|Social Context",
      "match_phrases": ["script phrase"],
      "prompt": "A clean 16:9 prompt in one sentence"
    }}
  ],
  "editorial_notes": ["short note", "short note"]
}}

Story outline:
{outline}

Script:
{script_text[:14000]}
""".strip()

    response = client.chat.completions.create(
        model=DEFAULT_MODEL,
        messages=[
            {
                "role": "system",
                "content": "Return strict JSON only. Be specific, practical, and production-minded.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=2600,
        timeout=120,
    )
    return _extract_json_object(response.choices[0].message.content or "")


def normalize_plan(raw_plan: dict[str, Any], script_text: str, timestamps: dict[str, Any] | None) -> dict[str, Any]:
    normalized_requests = _dedupe_items(
        [item for item in (_normalize_request(entry) for entry in raw_plan.get("requests", [])) if item],
        key="slug",
    )
    normalized_profiles = _dedupe_items(
        [item for item in (_normalize_profile_card(entry) for entry in raw_plan.get("profile_cards", [])) if item],
        key="slug",
    )
    normalized_quotes = _dedupe_items(
        [item for item in (_normalize_quote_card(entry) for entry in raw_plan.get("quote_cards", [])) if item],
        key="quote",
    )
    normalized_illustrations = _dedupe_items(
        [item for item in (_normalize_illustration(entry) for entry in raw_plan.get("illustrated_moments", [])) if item],
        key="asset",
    )

    normalized_request_slugs = {item["slug"] for item in normalized_requests}
    for fallback in FALLBACK_REQUESTS:
        normalized = _normalize_request(fallback)
        if not normalized:
            continue
        if normalized["slug"] in normalized_request_slugs:
            continue
        if _script_contains_any(script_text, normalized.get("match", [])):
            normalized_requests.append(normalized)
            normalized_request_slugs.add(normalized["slug"])

    normalized_illustration_assets = {item["asset"] for item in normalized_illustrations}
    for fallback in FALLBACK_ILLUSTRATIONS:
        normalized = _normalize_illustration(fallback)
        if not normalized:
            continue
        if normalized["asset"] in normalized_illustration_assets:
            continue
        if _script_contains_any(script_text, normalized.get("match_phrases", [])):
            normalized_illustrations.append(normalized)
            normalized_illustration_assets.add(normalized["asset"])

    if not normalized_requests:
        normalized_requests = [item for item in (_normalize_request(entry) for entry in FALLBACK_REQUESTS) if item]
    if not normalized_profiles:
        normalized_profiles = [item for item in (_normalize_profile_card(entry) for entry in FALLBACK_PROFILE_CARDS) if item]
    if not normalized_quotes:
        normalized_quotes = [item for item in (_normalize_quote_card(entry) for entry in FALLBACK_QUOTE_CARDS) if item]
    if not normalized_illustrations:
        normalized_illustrations = [item for item in (_normalize_illustration(entry) for entry in FALLBACK_ILLUSTRATIONS) if item]

    editorial_notes = _trim_list(raw_plan.get("editorial_notes"), limit=8)
    if not editorial_notes:
        editorial_notes = [
            "Direct real-world context beats should win over random atmospheric images.",
            "Generated illustration should fill only the gaps that open-source sourcing cannot cover cleanly.",
        ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": raw_plan.get("source") or "nim",
        "story_outline": raw_plan.get("story_outline") or _compact_story_outline(timestamps, script_text),
        "requests": normalized_requests,
        "profile_cards": normalized_profiles,
        "quote_cards": normalized_quotes,
        "illustrated_moments": normalized_illustrations,
        "editorial_notes": editorial_notes,
        "stats": {
            "request_count": len(normalized_requests),
            "profile_card_count": len(normalized_profiles),
            "quote_card_count": len(normalized_quotes),
            "illustration_count": len(normalized_illustrations),
        },
    }


def plan_editorial_assets(script_text: str, timestamps: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        raw_plan = _llm_plan(script_text, timestamps)
        raw_plan["source"] = "nim"
    except Exception as exc:
        raw_plan = _heuristic_plan(script_text, timestamps)
        raw_plan["planner_error"] = str(exc)
    return normalize_plan(raw_plan, script_text, timestamps)


def save_plan_artifacts(
    plan: dict[str, Any],
    *,
    plan_path: Path = DEFAULT_PLAN_PATH,
    requests_path: Path = DEFAULT_REQUESTS_PATH,
    illustration_path: Path = DEFAULT_ILLUSTRATION_PATH,
) -> dict[str, Path]:
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    requests_path.parent.mkdir(parents=True, exist_ok=True)
    illustration_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    requests_path.write_text(json.dumps(plan.get("requests", []), indent=2), encoding="utf-8")
    illustration_path.write_text(json.dumps(plan.get("illustrated_moments", []), indent=2), encoding="utf-8")
    return {
        "plan": plan_path,
        "requests": requests_path,
        "illustrations": illustration_path,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plan contextual sourcing from the documentary script.")
    parser.add_argument("--script-path", default=str(DEFAULT_SCRIPT_PATH))
    parser.add_argument("--timestamps-path", default=str(DEFAULT_TIMESTAMPS_PATH))
    parser.add_argument("--output-plan", default=str(DEFAULT_PLAN_PATH))
    parser.add_argument("--output-requests", default=str(DEFAULT_REQUESTS_PATH))
    parser.add_argument("--output-illustrations", default=str(DEFAULT_ILLUSTRATION_PATH))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    script_path = Path(args.script_path).expanduser().resolve()
    timestamps_path = Path(args.timestamps_path).expanduser().resolve()
    script_text = script_path.read_text(encoding="utf-8") if script_path.exists() else ""
    timestamps = _load_json(timestamps_path) if timestamps_path.exists() else None
    if not script_text:
        raise SystemExit(f"Script not found or empty: {script_path}")

    plan = plan_editorial_assets(script_text, timestamps)
    outputs = save_plan_artifacts(
        plan,
        plan_path=Path(args.output_plan).expanduser().resolve(),
        requests_path=Path(args.output_requests).expanduser().resolve(),
        illustration_path=Path(args.output_illustrations).expanduser().resolve(),
    )
    print(json.dumps({"plan": plan, "outputs": {key: str(path) for key, path in outputs.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
