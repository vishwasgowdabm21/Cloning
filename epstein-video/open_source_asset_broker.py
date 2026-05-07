#!/usr/bin/env python3
"""
Fetch contextual stills from multiple free/public APIs and score them for use in
documentary edits.
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures as futures
import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from asset_quality import evaluate_asset

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


PROJECT_DIR = Path(__file__).resolve().parent
CONTEXTUAL_DIR = PROJECT_DIR / "public" / "assets" / "contextual"
DEFAULT_MANIFEST_PATH = CONTEXTUAL_DIR / "manifest.json"
DEFAULT_REGISTRY_PATH = PROJECT_DIR.parent / "factory" / "asset_registry.json"
USER_AGENT = "ClawBot/1.0 (documentary image broker)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
DEFAULT_BASE_URL = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
DEFAULT_VISION_MODEL = os.getenv("NVIDIA_NIM_VISION_MODEL", "meta/llama-3.2-90b-vision-instruct")

PROVIDER_PRIORITY = {
    "openverse": 36.0,
    "loc": 32.0,
    "wikimedia": 28.0,
    "nasa": 24.0,
    "met": 22.0,
    "artic": 27.0,
    "cma": 25.0,
}

BAD_TITLE_TOKENS = {
    "pdf",
    "page",
    "poster",
    "logo",
    "icon",
    "seal",
    "stamp",
    "cover",
    "meme",
    "screenshot",
    "comic",
    "drawing",
    "gif",
    "svg",
}

DEFAULT_REQUESTS: list[dict[str, Any]] = [
    {
        "slug": "little_saint_james",
        "query": "Little Saint James U.S. Virgin Islands",
        "kind": "place",
        "role": "background",
        "max_uses": 3,
        "providers": ["openverse", "wikimedia", "loc", "cma"],
        "match": ["island", "caribbean", "open water", "shore", "swim"],
    },
    {
        "slug": "elite_dinner_party",
        "query": "dinner party candlelight",
        "kind": "social-scene",
        "role": "background",
        "max_uses": 2,
        "providers": ["openverse", "loc", "artic", "cma", "wikimedia"],
        "match": ["dinner parties", "dinner party", "guests", "party", "elite"],
    },
    {
        "slug": "jeffrey_epstein",
        "query": "Jeffrey Epstein",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["epstein"],
    },
    {
        "slug": "ghislaine_maxwell",
        "query": "Ghislaine Maxwell",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["maxwell", "ghislaine"],
    },
    {
        "slug": "fbi_headquarters",
        "query": "J. Edgar Hoover Building",
        "kind": "institution",
        "role": "background",
        "max_uses": 2,
        "providers": ["wikimedia", "loc", "openverse", "cma"],
        "match": ["fbi", "federal bureau", "bureau", "new york police department", "police department"],
    },
    {
        "slug": "martin_seligman",
        "query": "Martin Seligman",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["seligman"],
    },
    {
        "slug": "donald_dutton",
        "query": "Donald Dutton psychologist",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["donald dutton", "dutton"],
    },
    {
        "slug": "susan_painter",
        "query": "Susan Painter researcher psychology",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["susan painter", "painter"],
    },
    {
        "slug": "learned_helplessness",
        "query": "learned helplessness experiment",
        "kind": "concept",
        "role": "document",
        "max_uses": 2,
        "providers": ["loc", "wikimedia", "openverse", "artic", "cma", "met"],
        "match": ["learned helplessness", "inescapable trauma", "escape fails", "dogs", "cage", "shocks"],
    },
    {
        "slug": "maria_farmer_context",
        "query": "artist telephone distress",
        "kind": "mood-scene",
        "role": "background",
        "providers": ["openverse", "loc", "artic", "cma", "wikimedia"],
        "match": ["maria farmer", "called the fbi", "hang up the phone", "hung up on her"],
    },
    {
        "slug": "leslie_wexner",
        "query": "Leslie Wexner",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["wexner"],
    },
    {
        "slug": "bill_clinton",
        "query": "Bill Clinton",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["clinton"],
    },
    {
        "slug": "donald_trump",
        "query": "Donald Trump official portrait",
        "kind": "person",
        "role": "portrait",
        "providers": ["wikimedia", "loc", "openverse"],
        "match": ["trump"],
    },
    {
        "slug": "palm_beach_estate",
        "query": "Palm Beach estate exterior",
        "kind": "place",
        "role": "background",
        "providers": ["openverse", "loc", "wikimedia", "cma"],
        "match": ["palm beach", "property in ohio", "mansion", "townhouse", "estate"],
    },
]


def _fetch_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _download_file(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as output:
            shutil.copyfileobj(response, output)


def _guess_extension(url: str, fallback: str = ".jpg") -> str:
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix in IMAGE_EXTS:
        return suffix
    if suffix in {".tif", ".tiff"}:
        return ".jpg"
    return fallback


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.replace("```json", "").replace("```", "").strip()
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
    return {"notes": raw[:400]}


def _mime_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "image/jpeg"


def _vision_client():
    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key or OpenAI is None:
        return None
    return OpenAI(base_url=DEFAULT_BASE_URL, api_key=api_key)


def _vision_score_adjustment(review: dict[str, Any]) -> float:
    score = 0.0
    match_strength = str(review.get("match_strength") or "").lower()
    score += {
        "strong": 28.0,
        "partial": 10.0,
        "weak": -24.0,
        "wrong": -120.0,
    }.get(match_strength, 0.0)
    if review.get("usable") is False:
        score -= 120.0

    try:
        documentary_fit = float(review.get("documentary_fit", 0))
    except Exception:
        documentary_fit = 0.0
    if documentary_fit:
        score += max(min((documentary_fit - 55.0) * 0.45, 16.0), -18.0)

    for key, penalties in {
        "text_heavy": {"medium": -6.0, "high": -16.0},
        "poster_scan_risk": {"medium": -8.0, "high": -18.0},
        "low_trust_risk": {"medium": -8.0, "high": -18.0},
        "generic_stock_risk": {"medium": -5.0, "high": -10.0},
    }.items():
        value = str(review.get(key) or "").lower()
        score += penalties.get(value, 0.0)
    return round(score, 2)


def _vision_review_candidate(
    client: Any,
    request_def: dict[str, Any],
    candidate: dict[str, Any],
    image_path: Path,
) -> dict[str, Any]:
    if client is None:
        return {}

    with image_path.open("rb") as handle:
        encoded = base64.b64encode(handle.read()).decode("utf-8")

    prompt = (
        "You are selecting one still image for a documentary edit. "
        f"Search query: {request_def.get('query')}. "
        f"Role: {request_def.get('role', 'background')}. "
        f"Kind: {request_def.get('kind', 'concept')}. "
        f"Script trigger phrases: {', '.join(request_def.get('match', [])[:6]) or 'none'}. "
        f"Editorial objective: {request_def.get('notes') or 'Find the most directly relevant, credible image.'} "
        f"Avoid: {', '.join(request_def.get('avoid', [])[:6]) or 'none'}. "
        f"Candidate title: {candidate.get('title') or 'unknown'}. "
        "Return JSON only with keys usable, subject, match_strength, documentary_fit, "
        "text_heavy, poster_scan_risk, low_trust_risk, generic_stock_risk, notes. "
        "match_strength must be strong, partial, weak, or wrong. "
        "documentary_fit must be 0-100. "
        "The risk fields must be low, medium, or high."
    )

    response = client.chat.completions.create(
        model=DEFAULT_VISION_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{_mime_for(image_path)};base64,{encoded}"},
                    },
                ],
            }
        ],
        max_tokens=450,
        temperature=0.1,
        timeout=90,
    )
    review = _extract_json_object(response.choices[0].message.content or "")
    review["score_adjustment"] = _vision_score_adjustment(review)
    return review


def _search_openverse(query: str, page_size: int) -> list[dict[str, Any]]:
    url = (
        "https://api.openverse.org/v1/images?"
        + urllib.parse.urlencode({"q": query, "page_size": page_size})
    )
    payload = _fetch_json(url)
    results = []
    for item in payload.get("results", []):
        results.append(
            {
                "provider": "openverse",
                "title": item.get("title") or query,
                "url": item.get("url"),
                "landing_url": item.get("foreign_landing_url") or item.get("detail_url"),
                "license": item.get("license"),
                "attribution": item.get("attribution"),
                "width": item.get("width"),
                "height": item.get("height"),
                "mature": bool(item.get("mature")),
                "filetype": item.get("filetype"),
                "tags": [tag.get("name") for tag in item.get("tags", []) if isinstance(tag, dict)],
            }
        )
    return [item for item in results if item.get("url")]


def _search_loc(query: str, page_size: int) -> list[dict[str, Any]]:
    url = (
        "https://www.loc.gov/pictures/search/?"
        + urllib.parse.urlencode({"fo": "json", "sp": 1, "q": query})
    )
    payload = _fetch_json(url)
    results = []
    for item in payload.get("results", [])[:page_size]:
        image = item.get("image") or {}
        image_url = image.get("full")
        if not image_url or "notdigitized" in image_url:
            continue
        results.append(
            {
                "provider": "loc",
                "title": item.get("title") or query,
                "url": image_url,
                "landing_url": (item.get("links") or {}).get("item"),
                "license": "public-domain-or-archive",
                "attribution": item.get("creator"),
                "width": None,
                "height": None,
                "mature": False,
                "filetype": Path(urllib.parse.urlparse(image_url).path).suffix.lstrip("."),
                "tags": item.get("subjects", []),
            }
        )
    return results


def _search_wikimedia(query: str, page_size: int) -> list[dict[str, Any]]:
    url = (
        "https://commons.wikimedia.org/w/api.php?"
        + urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrnamespace": 6,
                "gsrsearch": query,
                "prop": "imageinfo",
                "iiprop": "url",
                "iiurlwidth": 1800,
                "format": "json",
            }
        )
    )
    payload = _fetch_json(url)
    pages = list((payload.get("query") or {}).get("pages", {}).values())
    pages.sort(key=lambda page: page.get("index", 9999))
    results: list[dict[str, Any]] = []
    for item in pages[:page_size]:
        image_info = (item.get("imageinfo") or [{}])[0]
        image_url = image_info.get("url") or image_info.get("thumburl")
        if not image_url:
            continue
        results.append(
            {
                "provider": "wikimedia",
                "title": item.get("title") or query,
                "url": image_url,
                "landing_url": image_info.get("descriptionurl"),
                "license": "wikimedia-commons",
                "attribution": item.get("title"),
                "width": image_info.get("width") or image_info.get("thumbwidth"),
                "height": image_info.get("height") or image_info.get("thumbheight"),
                "mature": False,
                "filetype": Path(urllib.parse.urlparse(image_url).path).suffix.lstrip("."),
                "tags": [],
            }
        )
    return results


def _search_nasa(query: str, page_size: int) -> list[dict[str, Any]]:
    url = (
        "https://images-api.nasa.gov/search?"
        + urllib.parse.urlencode({"q": query, "media_type": "image"})
    )
    payload = _fetch_json(url)
    results = []
    for item in (payload.get("collection") or {}).get("items", [])[:page_size]:
        data = (item.get("data") or [{}])[0]
        links = item.get("links") or []
        image_link = next(
            (link for link in links if link.get("render") == "image" and link.get("width", 0) >= 1200),
            None,
        )
        if not image_link:
            image_link = next((link for link in links if link.get("render") == "image"), None)
        if not image_link:
            continue
        results.append(
            {
                "provider": "nasa",
                "title": data.get("title") or query,
                "url": image_link.get("href"),
                "landing_url": item.get("href"),
                "license": "nasa-media",
                "attribution": data.get("photographer") or data.get("center"),
                "width": image_link.get("width"),
                "height": image_link.get("height"),
                "mature": False,
                "filetype": Path(urllib.parse.urlparse(image_link.get("href", "")).path).suffix.lstrip("."),
                "tags": data.get("keywords", []),
            }
        )
    return results


def _search_met(query: str, page_size: int) -> list[dict[str, Any]]:
    search_url = (
        "https://collectionapi.metmuseum.org/public/collection/v1/search?"
        + urllib.parse.urlencode({"hasImages": "true", "q": query})
    )
    search_payload = _fetch_json(search_url)
    object_ids = (search_payload.get("objectIDs") or [])[:page_size]
    results: list[dict[str, Any]] = []
    for object_id in object_ids:
        detail_url = f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}"
        detail = _fetch_json(detail_url)
        image_url = detail.get("primaryImage") or detail.get("primaryImageSmall")
        if not image_url:
            continue
        title = detail.get("title") or query
        attribution = detail.get("artistDisplayName") or detail.get("culture") or "The Met"
        results.append(
            {
                "provider": "met",
                "title": title,
                "url": image_url,
                "landing_url": detail.get("objectURL"),
                "license": "met-open-access",
                "attribution": attribution,
                "width": None,
                "height": None,
                "mature": False,
                "filetype": Path(urllib.parse.urlparse(image_url).path).suffix.lstrip("."),
                "tags": [detail.get("objectName"), detail.get("culture"), detail.get("period")],
            }
        )
    return results


def _search_artic(query: str, page_size: int) -> list[dict[str, Any]]:
    url = (
        "https://api.artic.edu/api/v1/artworks/search?"
        + urllib.parse.urlencode(
            {
                "q": query,
                "limit": page_size,
                "fields": "id,title,image_id,thumbnail,artist_title,date_display,api_link",
            }
        )
    )
    payload = _fetch_json(url)
    results: list[dict[str, Any]] = []
    for item in payload.get("data", []):
        image_id = item.get("image_id")
        if not image_id:
            continue
        image_url = f"https://www.artic.edu/iiif/2/{image_id}/full/1686,/0/default.jpg"
        thumbnail = item.get("thumbnail") or {}
        tags: list[str] = []
        if isinstance(thumbnail, dict):
            alt_text = thumbnail.get("alt_text")
            if alt_text:
                tags.append(str(alt_text))
        if item.get("artist_title"):
            tags.append(str(item.get("artist_title")))
        if item.get("date_display"):
            tags.append(str(item.get("date_display")))
        results.append(
            {
                "provider": "artic",
                "title": item.get("title") or query,
                "url": image_url,
                "landing_url": f"https://www.artic.edu/artworks/{item.get('id')}",
                "license": "artic-open-access",
                "attribution": item.get("artist_title") or "Art Institute of Chicago",
                "width": 1686,
                "height": None,
                "mature": False,
                "filetype": "jpg",
                "tags": tags,
            }
        )
    return results


def _search_cma(query: str, page_size: int) -> list[dict[str, Any]]:
    url = (
        "https://openaccess-api.clevelandart.org/api/artworks/?"
        + urllib.parse.urlencode({"q": query, "has_image": 1, "limit": page_size})
    )
    payload = _fetch_json(url)
    results: list[dict[str, Any]] = []
    for item in payload.get("data", []):
        images = item.get("images") or {}
        web_image = images.get("web") or {}
        image_url = web_image.get("url")
        if not image_url:
            continue
        tags = [
            value
            for value in [
                item.get("culture"),
                item.get("type"),
                item.get("department"),
                item.get("title"),
            ]
            if value
        ]
        results.append(
            {
                "provider": "cma",
                "title": item.get("title") or query,
                "url": image_url,
                "landing_url": item.get("url") or f"https://www.clevelandart.org/art/{item.get('id')}",
                "license": "cma-open-access",
                "attribution": item.get("creators", [{}])[0].get("description")
                if isinstance(item.get("creators"), list) and item.get("creators")
                else "Cleveland Museum of Art",
                "width": web_image.get("width"),
                "height": web_image.get("height"),
                "mature": False,
                "filetype": Path(urllib.parse.urlparse(image_url).path).suffix.lstrip(".") or "jpg",
                "tags": tags,
            }
        )
    return results


SEARCHERS = {
    "openverse": _search_openverse,
    "loc": _search_loc,
    "wikimedia": _search_wikimedia,
    "nasa": _search_nasa,
    "met": _search_met,
    "artic": _search_artic,
    "cma": _search_cma,
}


def _keyword_hits(request_def: dict[str, Any], candidate: dict[str, Any]) -> float:
    haystack_parts = [
        str(candidate.get("title") or ""),
        " ".join(str(tag) for tag in candidate.get("tags", []) if tag),
        str(candidate.get("landing_url") or ""),
    ]
    haystack = " ".join(haystack_parts).lower()
    query_tokens = [token for token in request_def.get("query", "").lower().replace(",", " ").split() if len(token) > 2]
    match_tokens = [token.lower() for token in request_def.get("match", [])]
    score = 0.0
    for token in query_tokens[:6] + match_tokens:
        if token and token in haystack:
            score += 4.0 if " " in token else 1.5
    return score


def _normalize_text(value: str | None) -> str:
    return " ".join((value or "").lower().split())


def _load_registry(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return [item for item in payload if isinstance(item, dict)]


def _registry_duplicate_penalty(candidate: dict[str, Any], registry: list[dict[str, Any]]) -> float:
    if not registry:
        return 0.0
    candidate_urls = {
        _normalize_text(str(candidate.get("url") or "")),
        _normalize_text(str(candidate.get("landing_url") or "")),
    }
    candidate_title = _normalize_text(str(candidate.get("title") or ""))
    candidate_query = _normalize_text(str(candidate.get("query") or ""))
    penalty = 0.0
    for entry in registry:
        entry_urls = {
            _normalize_text(str(entry.get("source_url") or "")),
            _normalize_text(str(entry.get("landing_url") or "")),
        }
        if candidate_urls & entry_urls and any(candidate_urls):
            penalty += 28.0
            continue
        if candidate_title and candidate_title == _normalize_text(str(entry.get("title") or "")):
            penalty += 10.0
        if candidate_query and candidate_query == _normalize_text(str(entry.get("query") or "")):
            penalty += 4.0
    return penalty


def _bad_title_penalty(request_def: dict[str, Any], candidate: dict[str, Any]) -> float:
    role = request_def.get("role", "background")
    if role == "document":
        blocked = BAD_TITLE_TOKENS - {"drawing"}
    else:
        blocked = BAD_TITLE_TOKENS
    title = str(candidate.get("title") or "").lower()
    penalty = 0.0
    for token in blocked:
        if token in title:
            penalty += 8.0
    return penalty


def _shape_bonus(request_def: dict[str, Any], candidate: dict[str, Any]) -> float:
    width = candidate.get("width") or 0
    height = candidate.get("height") or 0
    if not width or not height:
        return 0.0
    bonus = 0.0
    role = request_def.get("role", "background")
    short_edge = min(width, height)
    long_edge = max(width, height)
    bonus += min(short_edge / 250.0, 8.0)
    bonus += min(long_edge / 500.0, 8.0)
    if role == "background":
        ratio = width / height if height else 0
        bonus += max(0.0, 8.0 - abs(ratio - 1.7777) * 10.0)
    return bonus


def _pre_score(request_def: dict[str, Any], candidate: dict[str, Any]) -> float:
    provider = str(candidate.get("provider") or "")
    score = PROVIDER_PRIORITY.get(provider, 0.0)
    provider_order = request_def.get("providers", [])
    if provider in provider_order:
        score += max(0.0, 16.0 - (provider_order.index(provider) * 4.0))
    score += _keyword_hits(request_def, candidate)
    score += _shape_bonus(request_def, candidate)
    score -= _bad_title_penalty(request_def, candidate)
    if candidate.get("mature"):
        score -= 999.0
    return score


def _relevant_requests(requests: list[dict[str, Any]], script_text: str) -> list[dict[str, Any]]:
    lowered = script_text.lower()
    picked = []
    for request_def in requests:
        tokens = request_def.get("match", [])
        if not tokens or any(token.lower() in lowered for token in tokens):
            picked.append(request_def)
    return picked or requests


def _dedupe_requests(requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for request in requests:
        slug = str(request.get("slug") or request.get("query") or "").strip().lower()
        if not slug:
            continue
        existing = merged.get(slug)
        if existing is None:
            merged[slug] = dict(request)
            continue
        merged[slug] = {
            **existing,
            **request,
            "providers": list(
                dict.fromkeys(
                    [*existing.get("providers", []), *request.get("providers", [])]
                )
            ),
            "match": list(
                dict.fromkeys(
                    [*existing.get("match", []), *request.get("match", [])]
                )
            ),
        }
    return list(merged.values())


def _choose_candidate(
    request_def: dict[str, Any],
    page_size: int,
    registry: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    role = request_def.get("role", "background")
    registry = registry or []
    vision_client = _vision_client()
    candidates: list[dict[str, Any]] = []
    provider_list = [provider for provider in request_def.get("providers", []) if provider in SEARCHERS]
    with futures.ThreadPoolExecutor(max_workers=max(1, min(len(provider_list), 3))) as executor:
        future_map = {
            executor.submit(SEARCHERS[provider], request_def["query"], page_size): provider
            for provider in provider_list
        }
        for future in futures.as_completed(future_map):
            provider = future_map[future]
            try:
                provider_results = future.result()
            except Exception as exc:
                print(f"[broker] Provider {provider} failed for {request_def['slug']}: {exc}")
                continue
            for result in provider_results:
                result["query"] = request_def.get("query")
                result["pre_score"] = round(_pre_score(request_def, result), 2)
                result["duplicate_penalty"] = round(_registry_duplicate_penalty(result, registry), 2)
                result["pre_score"] = round(result["pre_score"] - result["duplicate_penalty"], 2)
                candidates.append(result)

    candidates.sort(key=lambda item: item.get("pre_score", 0.0), reverse=True)
    if not candidates:
        return None

    best: dict[str, Any] | None = None
    tmpdir = Path(tempfile.mkdtemp(prefix="epstein_broker_"))
    provider_429s: dict[str, int] = {}
    for index, candidate in enumerate(candidates[:8], start=1):
        provider = str(candidate.get("provider") or "")
        if provider_429s.get(provider, 0) >= 2:
            continue
        extension = _guess_extension(candidate.get("url") or "")
        temp_path = tmpdir / f"{request_def['slug']}_{index}{extension}"
        try:
            _download_file(candidate["url"], temp_path)
            quality = evaluate_asset(temp_path, role=role)
        except Exception as exc:
            if "429" in str(exc):
                provider_429s[provider] = provider_429s.get(provider, 0) + 1
            print(f"[broker] Download/eval failed for {request_def['slug']} candidate {index}: {exc}")
            continue

        final_score = float(candidate.get("pre_score", 0.0))
        if quality["status"] == "ok":
            final_score += 40.0
        elif quality["status"] == "warn":
            final_score += 12.0
        else:
            final_score -= 120.0

        vision_review: dict[str, Any] = {}
        if vision_client is not None and quality["status"] != "failed" and index <= 4:
            try:
                vision_review = _vision_review_candidate(vision_client, request_def, candidate, temp_path)
                final_score += float(vision_review.get("score_adjustment", 0.0))
            except Exception as exc:
                vision_review = {"notes": f"vision review failed: {exc}"}

        candidate_record = {
            **candidate,
            "quality": quality,
            "final_score": round(final_score, 2),
            "downloaded_path": str(temp_path),
            "vision_review": vision_review,
            "selection_reason": {
                "pre_score": candidate.get("pre_score"),
                "duplicate_penalty": candidate.get("duplicate_penalty"),
                "quality_status": quality.get("status"),
                "vision_score_adjustment": vision_review.get("score_adjustment", 0.0),
            },
        }
        if best is None or candidate_record["final_score"] > best["final_score"]:
            best = candidate_record
        if quality["status"] == "ok" and str(vision_review.get("match_strength") or "strong").lower() != "wrong":
            return candidate_record

    return best


def _save_asset(
    request_def: dict[str, Any],
    selected: dict[str, Any],
    output_dir: Path,
    registry_path: Path,
) -> dict[str, Any]:
    temp_path = Path(selected["downloaded_path"])
    extension = _guess_extension(selected.get("url") or "", fallback=temp_path.suffix or ".jpg")
    destination = output_dir / f"{request_def['slug']}{extension}"
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(temp_path, destination)
    try:
        temp_path.unlink()
    except FileNotFoundError:
        pass

    record = {
        "slug": request_def["slug"],
        "query": request_def["query"],
        "kind": request_def.get("kind"),
        "role": request_def.get("role"),
        "match": request_def.get("match", []),
        "max_uses": request_def.get("max_uses", 1),
        "notes": request_def.get("notes", ""),
        "avoid": request_def.get("avoid", []),
        "provider": selected.get("provider"),
        "title": selected.get("title"),
        "source_url": selected.get("url"),
        "landing_url": selected.get("landing_url"),
        "license": selected.get("license"),
        "attribution": selected.get("attribution"),
        "file_name": destination.name,
        "pre_score": selected.get("pre_score"),
        "final_score": selected.get("final_score"),
        "quality": selected.get("quality"),
        "vision_review": selected.get("vision_review", {}),
        "selection_reason": selected.get("selection_reason", {}),
    }
    destination.with_suffix(destination.suffix + ".json").write_text(
        json.dumps(record, indent=2),
        encoding="utf-8",
    )

    registry = _load_registry(registry_path)
    sha256 = hashlib.sha256(destination.read_bytes()).hexdigest()
    registry.append(
        {
            "project": PROJECT_DIR.name,
            "slug": request_def["slug"],
            "query": request_def.get("query"),
            "kind": request_def.get("kind"),
            "role": request_def.get("role"),
            "title": selected.get("title"),
            "subject": (selected.get("vision_review") or {}).get("subject"),
            "provider": selected.get("provider"),
            "source_url": selected.get("url"),
            "landing_url": selected.get("landing_url"),
            "file_name": destination.name,
            "sha256": sha256,
        }
    )
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch contextual open-source stills for the Epstein edit.")
    parser.add_argument("--script-path", default=str(PROJECT_DIR / "input" / "current_script.txt"))
    parser.add_argument("--output-dir", default=str(CONTEXTUAL_DIR))
    parser.add_argument("--output-manifest", default=str(DEFAULT_MANIFEST_PATH))
    parser.add_argument("--page-size", type=int, default=8)
    parser.add_argument("--requests-file", help="Optional JSON file containing additional request definitions.")
    parser.add_argument("--slugs", help="Optional comma-separated request slugs to fetch.")
    parser.add_argument(
        "--only-requests-file",
        action="store_true",
        help="Use only the JSON requests file instead of the built-in defaults.",
    )
    parser.add_argument("--registry-path", default=str(DEFAULT_REGISTRY_PATH))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    script_path = Path(args.script_path).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_manifest = Path(args.output_manifest).expanduser().resolve()
    registry_path = Path(args.registry_path).expanduser().resolve()
    registry = _load_registry(registry_path)

    script_text = script_path.read_text(encoding="utf-8") if script_path.exists() else ""
    request_defs = [] if args.only_requests_file else list(DEFAULT_REQUESTS)
    if args.requests_file:
        requests_path = Path(args.requests_file).expanduser().resolve()
        payload = json.loads(requests_path.read_text(encoding="utf-8"))
        if not isinstance(payload, list):
            raise SystemExit("--requests-file must contain a JSON array of request objects.")
        request_defs.extend([item for item in payload if isinstance(item, dict)])
    request_defs = _dedupe_requests(request_defs)
    active_requests = _relevant_requests(request_defs, script_text)
    if args.slugs:
        wanted = {slug.strip().lower() for slug in args.slugs.split(",") if slug.strip()}
        active_requests = [
            request_def
            for request_def in active_requests
            if str(request_def.get("slug") or "").strip().lower() in wanted
        ]
    print(f"[broker] Active requests: {len(active_requests)}")

    chosen_assets: list[dict[str, Any]] = []
    for request_def in active_requests:
        selected = _choose_candidate(request_def, page_size=max(args.page_size, 1), registry=registry)
        if not selected:
            print(f"[broker] No usable asset found for {request_def['slug']}")
            continue
        saved = _save_asset(request_def, selected, output_dir, registry_path)
        registry = _load_registry(registry_path)
        chosen_assets.append(saved)
        print(
            f"[broker] {request_def['slug']}: {saved['provider']} -> {saved['file_name']} "
            f"({saved['quality']['status']}, score {saved['final_score']})"
        )

    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    output_manifest.write_text(json.dumps(chosen_assets, indent=2), encoding="utf-8")
    print(f"[broker] Wrote manifest to {output_manifest}")
    return 0 if chosen_assets else 1


if __name__ == "__main__":
    raise SystemExit(main())
