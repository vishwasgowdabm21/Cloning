#!/usr/bin/env python3
"""
Prepare the Epstein Remotion project for a new narration pass.

This script stages a fresh script and audio file into the project, regenerates
word-level timestamps, refreshes the edit map, syncs research images into the
project asset folders, and drafts landscape image prompts for NVIDIA Flux.
"""

from __future__ import annotations

import argparse
import concurrent.futures as futures
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

from asset_quality import evaluate_asset
from editorial_asset_planner import plan_editorial_assets, save_plan_artifacts
from optimize_render_assets import optimize_referenced_assets


ROOT = Path(__file__).resolve().parent.parent
PROJECT_DIR = ROOT / "epstein-video"
SCRIPT_DIR = PROJECT_DIR / "input"
SRC_AUDIO_DIR = PROJECT_DIR / "src" / "assets" / "audio"
PUBLIC_AUDIO_DIR = PROJECT_DIR / "public" / "assets" / "audio"
SRC_REDDIT_DIR = PROJECT_DIR / "src" / "assets" / "reddit"
PUBLIC_REDDIT_DIR = PROJECT_DIR / "public" / "assets" / "reddit"
GENERATED_DIR = PROJECT_DIR / "public" / "assets" / "generated"
CONTEXTUAL_DIR = PROJECT_DIR / "public" / "assets" / "contextual"
CONTEXTUAL_MANIFEST_PATH = CONTEXTUAL_DIR / "manifest.json"
VISUAL_PROMPTS_PATH = PROJECT_DIR / "notes" / "visual_prompts.txt"
EDITORIAL_PLAN_PATH = PROJECT_DIR / "notes" / "editorial_asset_plan.json"
EDITORIAL_REQUESTS_PATH = PROJECT_DIR / "notes" / "editorial_asset_requests.json"
EDITORIAL_ILLUSTRATIONS_PATH = PROJECT_DIR / "notes" / "editorial_illustration_prompts.json"
DEFAULT_SCRIPT_PATH = SCRIPT_DIR / "current_script.txt"
TIMESTAMPS_NAME = "timestamps.json"
EDIT_MAP_NAME = "edit_map.json"
AI_DECISIONS_NAME = "ai_director_decisions.json"
RESEARCH_IMAGE_DIR = ROOT / "research-agents" / "output" / "Epstein Deep Scrape" / "images"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

OPENING_CARD_TEXT = "THEY KNEW."
OPENING_CARD_SUBTEXT = "A study in complicity"

THEMED_VISUALS = [
    {
        "match": ("authority", "obedience", "milgram", "experiment"),
        "asset": "milgram_experiment.png",
        "prompt": "A 16:9 charcoal-and-ink documentary tableau of a cold obedience experiment, analog control panels, anonymous subject in hard side light, archival psychology lab mood, grainy film texture, stark shadows, no text",
    },
    {
        "match": ("manhattan", "townhouse", "mansion", "penthouse"),
        "asset": "manhattan_townhouse.png",
        "prompt": "A 16:9 moody architectural illustration of a wealthy Manhattan townhouse at night, windows glowing behind rain and shadow, graphite sketch lines, muted sepia palette, ominous noir atmosphere, no text",
    },
    {
        "match": ("crowd", "party", "elite", "network", "guests", "dinner"),
        "asset": "cocktail_party_crowd.png",
        "prompt": "A 16:9 editorial illustration of elite silhouettes at a luxury party, faces mostly hidden in shadow, candlelit gold highlights, smoky atmosphere, charcoal sketch texture, unsettling documentary mood, no text",
    },
    {
        "match": ("arendt", "philosophy", "banality", "evil"),
        "asset": "banality_of_evil.png",
        "prompt": "A 16:9 philosophical documentary image, lone thinker in profile fading into institutional darkness, graphite and ink wash, high contrast shadows, solemn gallery lighting, no text",
    },
    {
        "match": ("evidence", "document", "files", "logs", "records", "testimony"),
        "asset": "empty_dinner_chair.png",
        "prompt": "A 16:9 evidence-board style scene, redacted documents, folders, and an empty chair under a single overhead light, mixed-media charcoal collage, forensic atmosphere, hard shadows, no text",
    },
]

TEXT_CARD_PATTERNS = [
    (re.compile(r"\bwrong question\b", re.IGNORECASE), "THE WRONG QUESTION", "It assumes staying was a choice."),
    (re.compile(r"\bstaying was a choice\b", re.IGNORECASE), "NOT A CHOICE", "Captivity changes the brain."),
    (re.compile(r"\blearned helplessness\b", re.IGNORECASE), "LEARNED HELPLESSNESS", "The door is open, but they do not see it."),
    (re.compile(r"\bthe fbi hung up\b", re.IGNORECASE), "THE FBI HUNG UP.", "She told them everything."),
    (re.compile(r"\b(two hundred|200)\b", re.IGNORECASE), "200 PEOPLE", "The circle around him"),
    (re.compile(r"\b(sixty[- ]?five|65)\b", re.IGNORECASE), "65%", "Obedience under pressure"),
    (re.compile(r"\b(twenty[- ]?five|25)\b", re.IGNORECASE), "25 PEOPLE", "The internet kept receipts"),
    (re.compile(r"\b(they knew)\b", re.IGNORECASE), "THEY KNEW.", "Not ignorance. Permission."),
]

PROFILE_CARD_PATTERNS = [
    {
        "match": "martin seligman",
        "slug": "martin_seligman",
        "name": "Martin Seligman",
        "detail": "Psychologist",
        "years": "1942-",
        "label": "Research Context",
    },
    {
        "match": "donald dutton",
        "slug": "donald_dutton",
        "name": "Donald Dutton",
        "detail": "Psychology Researcher",
        "label": "Research Context",
    },
    {
        "match": "susan painter",
        "slug": "susan_painter",
        "name": "Susan Painter",
        "detail": "Research Co-Author",
        "label": "Research Context",
    },
]

QUOTE_CARD_PATTERNS = [
    {
        "pattern": re.compile(r"One of the best days of my life", re.IGNORECASE),
        "quote": "One of the best days of my life.",
        "source": "Maria Farmer",
        "context": "Reacting to the public release of her 1996 FBI complaint in December 2025.",
        "label": "Direct Quote",
    },
    {
        "pattern": re.compile(r"I stopped fighting back", re.IGNORECASE),
        "quote": "I stopped fighting back. I realized very early on, he was going to do what he was going to do.",
        "source": "Shantay Davies",
        "context": "Victim account used here to explain tonic immobility and survival responses.",
        "label": "Victim Testimony",
    },
    {
        "pattern": re.compile(r"jekyll and hyde behavior", re.IGNORECASE),
        "quote": "Jekyll and Hyde behavior.",
        "source": "Sarah Ransom",
        "context": "Describing the alternating cruelty and care that reinforced the trauma bond.",
        "label": "Trial Testimony",
    },
]

ILLUSTRATED_MOMENTS = [
    {
        "match": ["15-year-old girl in the caribbean", "caribbean at night"],
        "asset": "editorial/caribbean_escape_night.png",
        "headline": "She tried the water.",
        "subtext": "A restrained, non-graphic opening illustration for attempted escape.",
        "kicker": "Narrated Reconstruction",
    },
    {
        "match": ["dinner parties", "whispered at dinner parties"],
        "asset": "editorial/dinner_party_whispers.png",
        "headline": "The question survives because the room protects itself.",
        "subtext": "Use an abstract social tableau when the narration is about complicity, not one specific event.",
        "kicker": "Social Context",
    },
    {
        "match": ["the fbi hung up on her", "hung up on her"],
        "asset": "editorial/fbi_hangup.png",
        "headline": "The call ended. The machine kept going.",
        "subtext": "A stylized bureaucratic scene is stronger here than another unrelated screenshot.",
        "kicker": "Institutional Failure",
    },
]


def _copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


def _read_script(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _script_from_timestamps(result: dict) -> str:
    segments = result.get("segments", [])
    if not isinstance(segments, list):
        return ""
    lines = [
        re.sub(r"\s+", " ", str(segment.get("text", "")).strip())
        for segment in segments
        if str(segment.get("text", "")).strip()
    ]
    return "\n\n".join(lines).strip()


def _load_whisper():
    try:
        import whisper_timestamped as whisper  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "whisper_timestamped is required. Run this script with ../.venv/bin/python."
        ) from exc
    return whisper


def transcribe_audio(audio_path: Path) -> dict:
    whisper = _load_whisper()
    print(f"[prepare] Loading audio for transcription: {audio_path}")
    audio = whisper.load_audio(str(audio_path))
    print("[prepare] Loading Whisper model (tiny) ...")
    model = whisper.load_model("tiny", device="cpu")
    print("[prepare] Transcribing with faster word timestamps ...")
    return whisper.transcribe(
        model,
        audio,
        beam_size=1,
        best_of=1,
        compute_word_confidence=False,
        refine_whisper_precision=0.0,
        use_backend_timestamps=True,
        trust_whisper_timestamps=True,
        temperature=(0.0,),
    )


def save_timestamps(result: dict) -> Path:
    SRC_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    src_path = SRC_AUDIO_DIR / TIMESTAMPS_NAME
    public_path = PUBLIC_AUDIO_DIR / TIMESTAMPS_NAME
    payload = json.dumps(result, indent=2)
    src_path.write_text(payload, encoding="utf-8")
    public_path.write_text(payload, encoding="utf-8")
    return src_path


def write_script_text(script_text: str) -> Path:
    SCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_SCRIPT_PATH.write_text(script_text.strip() + "\n", encoding="utf-8")
    return DEFAULT_SCRIPT_PATH


def sync_inputs(audio_path: Path) -> None:
    _copy(audio_path, SRC_AUDIO_DIR / "voiceover.mp3")
    _copy(audio_path, PUBLIC_AUDIO_DIR / "voiceover.mp3")


def _clear_staged_images(path: Path) -> None:
    if not path.exists():
        return
    for item in path.iterdir():
        if item.is_file() and item.suffix.lower() in IMAGE_EXTS:
            item.unlink()


def sync_research_images(limit: int) -> list[str]:
    SRC_REDDIT_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_REDDIT_DIR.mkdir(parents=True, exist_ok=True)
    _clear_staged_images(SRC_REDDIT_DIR)
    _clear_staged_images(PUBLIC_REDDIT_DIR)

    if not RESEARCH_IMAGE_DIR.exists():
        print(f"[prepare] Research image folder not found: {RESEARCH_IMAGE_DIR}")
        return []

    candidates = [
        image_path
        for image_path in sorted(RESEARCH_IMAGE_DIR.iterdir())
        if image_path.is_file() and image_path.suffix.lower() in IMAGE_EXTS
    ]

    accepted_paths: list[Path] = []
    with futures.ThreadPoolExecutor(max_workers=min(8, max(len(candidates), 1))) as executor:
        future_map = {
            executor.submit(evaluate_asset, image_path, "document"): image_path
            for image_path in candidates
        }
        verdicts: dict[Path, dict[str, Any]] = {}
        for future in futures.as_completed(future_map):
            image_path = future_map[future]
            try:
                verdicts[image_path] = future.result()
            except Exception:
                continue

    for image_path in candidates:
        verdict = verdicts.get(image_path)
        if not verdict or verdict["status"] == "failed":
            continue
        accepted_paths.append(image_path)
        if len(accepted_paths) >= limit:
            break

    copied: list[str] = []
    for image_path in accepted_paths:
        _copy(image_path, SRC_REDDIT_DIR / image_path.name)
        _copy(image_path, PUBLIC_REDDIT_DIR / image_path.name)
        copied.append(image_path.name)

    return copied


def _make_prompt_seed(script_text: str) -> list[str]:
    lowered = script_text.lower()
    prompts: list[str] = []
    for visual in THEMED_VISUALS:
        if any(token in lowered for token in visual["match"]):
            prompts.append(visual["prompt"])

    if not prompts:
        prompts.append(
            "A 16:9 cinematic documentary illustration in charcoal and ink, wealthy interiors dissolving into courtroom shadows, subtle redaction motifs, film grain, chiaroscuro lighting, solemn investigative mood, no text"
        )

    return prompts


def write_visual_prompts(script_text: str) -> Path:
    VISUAL_PROMPTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    prompts = _make_prompt_seed(script_text)
    VISUAL_PROMPTS_PATH.write_text("\n".join(prompts) + "\n", encoding="utf-8")
    return VISUAL_PROMPTS_PATH


def refresh_contextual_assets(script_path: Path, requests_path: Path) -> int:
    cmd = [
        sys.executable,
        str(PROJECT_DIR / "open_source_asset_broker.py"),
        "--script-path",
        str(script_path),
    ]
    if requests_path.exists():
        cmd.extend(["--requests-file", str(requests_path), "--only-requests-file"])

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_DIR),
        text=True,
        capture_output=True,
        check=False,
    )
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode != 0 and result.stderr.strip():
        print(result.stderr.strip())
    return result.returncode


def append_editorial_prompts(base_prompt_path: Path, editorial_plan: dict[str, Any]) -> None:
    illustrations = editorial_plan.get("illustrated_moments", [])
    if not isinstance(illustrations, list) or not illustrations:
        return

    existing_lines = [
        line.strip()
        for line in base_prompt_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if base_prompt_path.exists() else []
    existing = set(existing_lines)

    for item in illustrations:
        if not isinstance(item, dict):
            continue
        prompt = " ".join(str(item.get("prompt", "")).split())
        if prompt and prompt not in existing:
            existing_lines.append(prompt)
            existing.add(prompt)

    base_prompt_path.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")


def _segment_text(segment: dict) -> str:
    return re.sub(r"\s+", " ", str(segment.get("text", "")).strip())


def _phrase_list(values: Any) -> list[str]:
    if isinstance(values, str):
        return [values]
    if isinstance(values, tuple):
        values = list(values)
    if not isinstance(values, list):
        return []
    return [str(value).lower() for value in values if str(value).strip()]


def _pick_text_cards(segments: Iterable[dict]) -> list[dict]:
    picked: list[dict] = [
        {
            "timestamp_sec": 0.1,
            "type": "TextCard",
            "props": {"text": OPENING_CARD_TEXT, "subtext": OPENING_CARD_SUBTEXT},
        }
    ]
    used_labels = {OPENING_CARD_TEXT}

    for segment in segments:
        text = _segment_text(segment)
        if not text:
            continue
        for pattern, headline, subtext in TEXT_CARD_PATTERNS:
            if headline in used_labels:
                continue
            if pattern.search(text):
                picked.append(
                    {
                        "timestamp_sec": round(float(segment.get("start", 0.0)), 2),
                        "type": "TextCard",
                        "props": {"text": headline, "subtext": subtext},
                    }
                )
                used_labels.add(headline)
                break

    return picked


def _load_contextual_assets() -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    if CONTEXTUAL_MANIFEST_PATH.exists():
        try:
            raw_payload = _load_json(CONTEXTUAL_MANIFEST_PATH)
            if isinstance(raw_payload, list):
                payload = [item for item in raw_payload if isinstance(item, dict)]
        except Exception as exc:
            print(f"[prepare] Failed to load contextual manifest: {exc}")

    valid = [
        item
        for item in payload
        if isinstance(item, dict) and ((item.get("quality") or {}).get("status") != "failed")
    ]

    recovered: list[dict[str, Any]] = list(valid)
    seen_slugs = {
        str(item.get("slug") or "").strip().lower()
        for item in recovered
        if str(item.get("slug") or "").strip()
    }
    for sidecar in sorted(CONTEXTUAL_DIR.glob("*.json")):
        if sidecar.name == CONTEXTUAL_MANIFEST_PATH.name:
            continue
        try:
            item = _load_json(sidecar)
        except Exception:
            continue
        slug = str(item.get("slug") or "").strip().lower() if isinstance(item, dict) else ""
        if (
            isinstance(item, dict)
            and ((item.get("quality") or {}).get("status") != "failed")
            and slug
            and slug not in seen_slugs
        ):
            recovered.append(item)
            seen_slugs.add(slug)
    if recovered:
        if len(recovered) > len(valid):
            print(
                "[prepare] Recovered "
                f"{len(recovered) - len(valid)} additional contextual assets from sidecar metadata"
            )
        CONTEXTUAL_MANIFEST_PATH.write_text(json.dumps(recovered, indent=2), encoding="utf-8")
    return recovered


def _contextual_asset_map(contextual_assets: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("slug") or ""): item
        for item in contextual_assets
        if str(item.get("slug") or "").strip()
    }


def _recover_portrait_asset(slug: str) -> dict[str, Any] | None:
    candidates = sorted(CONTEXTUAL_DIR.glob(f"{slug}*.json"))
    for sidecar in candidates:
        if sidecar.name == CONTEXTUAL_MANIFEST_PATH.name:
            continue
        try:
            item = _load_json(sidecar)
        except Exception:
            continue
        if not isinstance(item, dict) or str(item.get("role") or "") != "portrait":
            continue
        file_name = str(item.get("file_name") or "").strip()
        if not file_name or not (CONTEXTUAL_DIR / file_name).exists():
            continue
        metrics = (item.get("quality") or {}).get("metrics") or {}
        width = int(metrics.get("width") or 0)
        height = int(metrics.get("height") or 0)
        if width >= 420 and height >= 420:
            return item
    return None


def _pick_contextual_images(segments: Iterable[dict], contextual_assets: list[dict[str, Any]]) -> list[dict]:
    if not contextual_assets:
        return []

    chosen: list[dict] = []
    used_assets: dict[str, int] = {}

    for segment in segments:
        text = _segment_text(segment).lower()
        if not text:
            continue
        for asset in contextual_assets:
            slug = str(asset.get("slug") or asset.get("file_name") or "")
            if not slug:
                continue
            max_uses = int(asset.get("max_uses", 2 if asset.get("kind") in {"place", "mood-scene", "social-scene"} else 1))
            if used_assets.get(slug, 0) >= max(max_uses, 1):
                continue
            match_tokens = [str(token).lower() for token in asset.get("match", []) if str(token).strip()]
            if not match_tokens:
                continue
            if any(token in text for token in match_tokens):
                chosen.append(
                    {
                        "timestamp_sec": round(float(segment.get("start", 0.0)), 2),
                        "type": "ContextImage",
                        "props": {
                            "src": asset.get("file_name"),
                            "role": asset.get("role", "background"),
                            "provider": asset.get("provider"),
                        },
                    }
                )
                used_assets[slug] = used_assets.get(slug, 0) + 1
                break

    return chosen


def _pick_scene_images(segments: Iterable[dict]) -> list[dict]:
    chosen: list[dict] = []
    used_assets: set[str] = set()

    for segment in segments:
        text = _segment_text(segment).lower()
        if not text:
            continue
        for visual in THEMED_VISUALS:
            asset = visual["asset"]
            if asset in used_assets:
                continue
            asset_path = GENERATED_DIR / asset
            if (
                any(token in text for token in visual["match"])
                and asset_path.exists()
                and evaluate_asset(asset_path, role="concept")["status"] != "failed"
            ):
                chosen.append(
                    {
                        "timestamp_sec": round(float(segment.get("start", 0.0)), 2),
                        "type": "Image",
                        "props": {"src": asset},
                    }
                )
                used_assets.add(asset)
                break

    return chosen


def _pick_profile_cards(
    segments: Iterable[dict],
    contextual_assets: list[dict[str, Any]],
    profile_card_defs: list[dict[str, Any]] | None = None,
) -> list[dict]:
    asset_map = _contextual_asset_map(contextual_assets)
    chosen: list[dict] = []
    used: set[str] = set()
    profile_card_defs = profile_card_defs or PROFILE_CARD_PATTERNS

    for segment in segments:
        text = _segment_text(segment).lower()
        if not text:
            continue
        for profile in profile_card_defs:
            slug = profile["slug"]
            match_phrases = _phrase_list(profile.get("match_phrases"))
            if not match_phrases and profile.get("match"):
                match_phrases = _phrase_list([profile.get("match")])
            if slug in used or not any(phrase in text for phrase in match_phrases):
                continue
            asset = asset_map.get(slug)
            if asset is None:
                asset = _recover_portrait_asset(slug)
            if not asset:
                continue
            chosen.append(
                {
                    "timestamp_sec": round(float(segment.get("start", 0.0)), 2),
                    "type": "PortraitCard",
                    "props": {
                        "src": asset.get("file_name"),
                        "assetType": "contextual",
                        "name": profile["name"],
                        "detail": profile.get("detail"),
                        "years": profile.get("years"),
                        "label": profile.get("label"),
                    },
                }
            )
            used.add(slug)
            break

    return chosen


def _pick_quote_cards(segments: Iterable[dict]) -> list[dict]:
    return _pick_quote_cards_from_defs(segments, QUOTE_CARD_PATTERNS)


def _pick_quote_cards_from_defs(
    segments: Iterable[dict],
    quote_card_defs: list[dict[str, Any]] | None = None,
) -> list[dict]:
    chosen: list[dict] = []
    used_sources: set[str] = set()
    quote_card_defs = quote_card_defs or QUOTE_CARD_PATTERNS

    for segment in segments:
        text = _segment_text(segment)
        if not text:
            continue
        lowered = text.lower()
        for quote in quote_card_defs:
            if quote["source"] in used_sources:
                continue
            match_phrases = _phrase_list(quote.get("match_phrases"))
            pattern = quote.get("pattern")
            matched = bool(pattern.search(text)) if pattern is not None else False
            if not matched and match_phrases:
                matched = any(phrase in lowered for phrase in match_phrases)
            if matched:
                chosen.append(
                    {
                        "timestamp_sec": round(float(segment.get("start", 0.0)), 2),
                        "type": "QuoteCard",
                        "props": {
                            "quote": quote["quote"],
                            "source": quote["source"],
                            "context": quote.get("context"),
                            "label": quote.get("label"),
                        },
                    }
                )
                used_sources.add(quote["source"])
                break

    return chosen


def _pick_illustrated_moments(
    segments: Iterable[dict],
    illustration_defs: list[dict[str, Any]] | None = None,
) -> list[dict]:
    chosen: list[dict] = []
    used_assets: set[str] = set()
    illustration_defs = illustration_defs or ILLUSTRATED_MOMENTS

    for segment in segments:
        text = _segment_text(segment).lower()
        if not text:
            continue
        for moment in illustration_defs:
            asset = moment["asset"]
            asset_path = GENERATED_DIR / asset
            if asset in used_assets or not asset_path.exists():
                continue
            match_phrases = _phrase_list(moment.get("match_phrases") or moment.get("match"))
            if any(token in text for token in match_phrases):
                chosen.append(
                    {
                        "timestamp_sec": round(float(segment.get("start", 0.0)), 2),
                        "type": "Image",
                        "props": {
                            "src": asset,
                            "kicker": moment.get("kicker"),
                            "headline": moment.get("headline"),
                            "subtext": moment.get("subtext"),
                        },
                    }
                )
                used_assets.add(asset)
                break

    return chosen


def build_edit_map(
    timestamps: dict,
    reddit_images: list[str],
    script_text: str,
    contextual_assets: list[dict[str, Any]],
    editorial_plan: dict[str, Any] | None = None,
) -> list[dict]:
    segments = timestamps.get("segments", [])
    editorial_plan = editorial_plan or {}
    text_cards = _pick_text_cards(segments)
    contextual_images = _pick_contextual_images(segments, contextual_assets)
    scene_images = _pick_scene_images(segments)
    profile_cards = _pick_profile_cards(
        segments,
        contextual_assets,
        profile_card_defs=editorial_plan.get("profile_cards"),
    )
    quote_cards = _pick_quote_cards_from_defs(
        segments,
        quote_card_defs=editorial_plan.get("quote_cards"),
    )
    illustrated_moments = _pick_illustrated_moments(
        segments,
        illustration_defs=editorial_plan.get("illustrated_moments"),
    )

    authored_cues = (
        list(text_cards)
        + list(contextual_images)
        + list(scene_images)
        + list(profile_cards)
        + list(quote_cards)
        + list(illustrated_moments)
    )
    generated_times = {round(item["timestamp_sec"], 2) for item in authored_cues}
    cues = list(authored_cues)
    authored_times = sorted(generated_times)

    reddit_index = 0
    current_time = 4.0
    total_duration = float(segments[-1]["end"]) if segments else 60.0

    while current_time < total_duration:
        rounded = round(current_time, 2)
        too_close_to_authored = any(abs(rounded - timestamp) < 4.5 for timestamp in authored_times)
        if not too_close_to_authored and rounded not in generated_times and reddit_index < len(reddit_images):
            cues.append(
                {
                    "timestamp_sec": rounded,
                    "type": "RedditDocument",
                    "props": {"src": reddit_images[reddit_index]},
                }
            )
            reddit_index += 1
        current_time += 8.0

    cues.sort(key=lambda cue: cue["timestamp_sec"])
    return cues


def save_edit_map(edit_map: list[dict]) -> Path:
    src_path = SRC_AUDIO_DIR / EDIT_MAP_NAME
    public_path = PUBLIC_AUDIO_DIR / EDIT_MAP_NAME
    payload = json.dumps(edit_map, indent=2)
    src_path.write_text(payload, encoding="utf-8")
    public_path.write_text(payload, encoding="utf-8")
    return src_path


def save_default_ai_decisions() -> Path:
    path = SRC_AUDIO_DIR / AI_DECISIONS_NAME
    payload = {
        "fast_cuts": [],
        "news_tickers": [],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare the Epstein project for a new script/audio pair.")
    parser.add_argument("--script-path", help="Path to the latest narration script")
    parser.add_argument("--audio-path", help="Path to the new voiceover audio file")
    parser.add_argument(
        "--reuse-existing-timestamps",
        action="store_true",
        help="Reuse the existing transcription and only rebuild the edit map and assets.",
    )
    parser.add_argument("--research-image-limit", type=int, default=80, help="How many researched stills to stage into the project")
    parser.add_argument(
        "--skip-contextual-refresh",
        action="store_true",
        help="Do not re-run the open-source contextual broker during prep.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    audio_path = Path(args.audio_path).expanduser().resolve() if args.audio_path else None
    script_path = Path(args.script_path).expanduser().resolve() if args.script_path else None

    if script_path is not None and not script_path.exists():
        raise SystemExit(f"Script not found: {script_path}")
    if audio_path is not None and not audio_path.exists():
        raise SystemExit(f"Audio not found: {audio_path}")

    print("[prepare] Syncing fresh inputs into epstein-video ...")
    if audio_path is not None:
        sync_inputs(audio_path)

    if args.reuse_existing_timestamps:
        timestamps_path = SRC_AUDIO_DIR / TIMESTAMPS_NAME
        if not timestamps_path.exists():
            raise SystemExit(f"Existing timestamps not found: {timestamps_path}")
        timestamps = _load_json(timestamps_path)
    else:
        if audio_path is None:
            raise SystemExit("--audio-path is required unless --reuse-existing-timestamps is set.")
        timestamps = transcribe_audio(audio_path)

    script_text = _read_script(script_path) if script_path is not None else _script_from_timestamps(timestamps)
    saved_script_path = write_script_text(script_text)
    print(f"[prepare] Saved working script to {saved_script_path}")
    timestamps_path = save_timestamps(timestamps)
    print(f"[prepare] Saved timestamps to {timestamps_path}")

    editorial_plan = plan_editorial_assets(script_text, timestamps)
    editorial_outputs = save_plan_artifacts(
        editorial_plan,
        plan_path=EDITORIAL_PLAN_PATH,
        requests_path=EDITORIAL_REQUESTS_PATH,
        illustration_path=EDITORIAL_ILLUSTRATIONS_PATH,
    )
    print(
        "[prepare] Built editorial asset plan "
        f"({editorial_plan.get('source')}, {editorial_plan.get('stats', {}).get('request_count', 0)} requests)"
    )
    print(f"[prepare] Saved editorial plan to {editorial_outputs['plan']}")

    reddit_images = sync_research_images(limit=max(args.research_image_limit, 0))
    print(f"[prepare] Synced {len(reddit_images)} research stills into project assets")

    if not args.skip_contextual_refresh:
        broker_rc = refresh_contextual_assets(saved_script_path, editorial_outputs["requests"])
        if broker_rc != 0:
            print(
                "[prepare] Contextual broker returned a non-zero exit code. "
                "Continuing with whatever contextual assets are already on disk."
            )

    contextual_assets = _load_contextual_assets()
    print(f"[prepare] Loaded {len(contextual_assets)} contextual open-source stills")

    edit_map = build_edit_map(
        timestamps,
        reddit_images,
        script_text,
        contextual_assets,
        editorial_plan=editorial_plan,
    )
    edit_map_path = save_edit_map(edit_map)
    print(f"[prepare] Saved edit map with {len(edit_map)} cues to {edit_map_path}")
    optimized_manifest_path, optimization_report_path = optimize_referenced_assets(edit_map_path=edit_map_path)
    print(f"[prepare] Wrote render-friendly still manifest to {optimized_manifest_path}")
    print(f"[prepare] Wrote render asset report to {optimization_report_path}")

    ai_decisions_path = save_default_ai_decisions()
    print(f"[prepare] Reset stale AI director timings at {ai_decisions_path}")

    prompt_path = write_visual_prompts(script_text)
    append_editorial_prompts(prompt_path, editorial_plan)
    print(f"[prepare] Wrote NVIDIA image prompts to {prompt_path}")
    print("[prepare] Project assets are staged. Next: research refresh, image generation, AI direction, then render.")


if __name__ == "__main__":
    main()
