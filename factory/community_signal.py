from __future__ import annotations

import argparse
import json
import os
import re
import time
from collections import Counter
from datetime import datetime
from html import unescape
from typing import Any, Optional
from xml.etree import ElementTree

import requests


REDDIT_HEADERS = {
    "User-Agent": "clawbot-factory/1.0 (+https://finfun.club)",
}

DEFAULT_SUBREDDITS = [
    "remotion",
    "motiondesign",
    "FigmaDesign",
    "videoediting",
    "editors",
    "n8n",
]

CURATED_REPOS = [
    "remotion-dev/remotion",
    "reactvideoeditor/remotion-templates",
    "designcombo/react-video-editor",
    "reactvideoeditor/free-react-video-editor",
    "apple/ml-keyframer",
    "devforth/scriptimate",
    "HaikuTeam/animator",
    "mariohamann/figma-export-assets",
    "n8n-io/n8n",
    "BintzGavin/helios",
]

GITHUB_REPO_PATTERN = re.compile(r"github\.com/([\w.-]+/[\w.-]+)")
KEYWORD_BUCKETS = {
    "render queue": ["queue", "batch", "render server", "render queue", "job"],
    "workflow UI": ["workflow", "n8n", "graph", "orchestr", "automation"],
    "subtitles": ["subtitle", "caption", "transcript"],
    "templates": ["template", "starter", "boilerplate"],
    "cloud render": ["cloud run", "lambda", "serverless", "gpu", "cloud"],
    "motion design": ["motion", "animation", "kinetic", "timeline", "easing"],
    "figma handoff": ["figma", "plugin", "design system", "handoff"],
    "asset curation": ["vision", "image selection", "asset", "shot", "b-roll", "caption"],
}


def _reddit_top_posts(subreddit: str, limit: int = 4) -> list[dict[str, Any]]:
    try:
        posts = _reddit_top_posts_json(subreddit, limit=limit)
    except Exception:
        posts = []
    if posts:
        return posts
    return _reddit_top_posts_rss(subreddit, limit=limit)


def _reddit_top_posts_json(subreddit: str, limit: int = 4) -> list[dict[str, Any]]:
    response = requests.get(
        f"https://www.reddit.com/r/{subreddit}/top/.json",
        params={"t": "week", "limit": limit},
        headers=REDDIT_HEADERS,
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    posts: list[dict[str, Any]] = []
    for child in payload.get("data", {}).get("children", []):
        data = child.get("data", {})
        title = data.get("title", "").strip()
        body = data.get("selftext", "").strip()
        permalink = data.get("permalink", "")
        external_url = data.get("url", "")
        text = " ".join(part for part in [title, body, external_url] if part)
        repo_hits = sorted(set(GITHUB_REPO_PATTERN.findall(text)))
        posts.append(
            {
                "id": f"reddit-{subreddit}-{data.get('id', '')}",
                "source": "reddit",
                "subreddit": subreddit,
                "title": title,
                "summary": (body[:280] + "…") if len(body) > 280 else body,
                "url": f"https://www.reddit.com{permalink}" if permalink else external_url,
                "score": int(data.get("score", 0)),
                "comments": int(data.get("num_comments", 0)),
                "created_utc": int(data.get("created_utc", 0)),
                "repo_hits": repo_hits,
                "tags": _infer_tags(text),
            }
        )
    return posts


def _reddit_top_posts_rss(subreddit: str, limit: int = 4) -> list[dict[str, Any]]:
    response = requests.get(
        f"https://www.reddit.com/r/{subreddit}/top.rss",
        params={"t": "week"},
        headers=REDDIT_HEADERS,
        timeout=20,
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    posts: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns)[:limit]:
        title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        url = ""
        for link in entry.findall("atom:link", ns):
            href = link.attrib.get("href", "")
            if href:
                url = href
                break
        updated = entry.findtext("atom:updated", default="", namespaces=ns)
        summary = (entry.findtext("atom:content", default="", namespaces=ns) or "").strip()
        created_utc = 0
        if updated:
            try:
                created_utc = int(datetime.fromisoformat(updated.replace("Z", "+00:00")).timestamp())
            except ValueError:
                created_utc = int(time.time())
        text = " ".join(part for part in [title, summary, url] if part)
        posts.append(
            {
                "id": f"reddit-{subreddit}-rss-{len(posts)}",
                "source": "reddit",
                "subreddit": subreddit,
                "title": title,
                "summary": summary[:280] + "…" if len(summary) > 280 else summary,
                "url": url,
                "score": 0,
                "comments": 0,
                "created_utc": created_utc,
                "repo_hits": sorted(set(GITHUB_REPO_PATTERN.findall(text))),
                "tags": _infer_tags(text),
            }
        )
    return posts


def _github_repo(slug: str) -> dict[str, Any]:
    headers = {"Accept": "application/vnd.github+json", **REDDIT_HEADERS}
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        response = requests.get(
            f"https://api.github.com/repos/{slug}",
            headers=headers,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        return {
            "id": f"repo-{slug.replace('/', '-')}",
            "slug": slug,
            "name": data.get("full_name", slug),
            "description": data.get("description", ""),
            "stars": int(data.get("stargazers_count", 0)),
            "forks": int(data.get("forks_count", 0)),
            "language": data.get("language") or "n/a",
            "updated_at": data.get("pushed_at", ""),
            "topics": data.get("topics", []),
            "url": data.get("html_url", f"https://github.com/{slug}"),
        }
    except Exception:
        page = requests.get(
            f"https://github.com/{slug}",
            headers=REDDIT_HEADERS,
            timeout=20,
        )
        page.raise_for_status()
        html = page.text

        def _meta(name: str) -> str:
            match = re.search(
                rf'<meta[^>]+(?:name|property)="{re.escape(name)}"[^>]+content="([^"]*)"',
                html,
                re.IGNORECASE,
            )
            return unescape(match.group(1)).strip() if match else ""

        def _count(pattern: str) -> int:
            match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
            if not match:
                return 0
            raw = unescape(match.group(1)).replace(",", "").strip()
            multiplier = 1
            if raw.lower().endswith("k"):
                multiplier = 1_000
                raw = raw[:-1]
            elif raw.lower().endswith("m"):
                multiplier = 1_000_000
                raw = raw[:-1]
            try:
                return int(float(raw) * multiplier)
            except ValueError:
                return 0

        return {
            "id": f"repo-{slug.replace('/', '-')}",
            "slug": slug,
            "name": _meta("og:title") or slug,
            "description": _meta("og:description") or _meta("description"),
            "stars": _count(rf'href="/{re.escape(slug)}/stargazers"[^>]*>\s*<span[^>]*>\s*([0-9.,kKmM]+)\s*</span>'),
            "forks": _count(rf'href="/{re.escape(slug)}/forks"[^>]*>\s*<span[^>]*>\s*([0-9.,kKmM]+)\s*</span>'),
            "language": "n/a",
            "updated_at": "",
            "topics": [],
            "url": f"https://github.com/{slug}",
        }


def _infer_tags(text: str) -> list[str]:
    lower = text.lower()
    matches = [label for label, patterns in KEYWORD_BUCKETS.items() if any(pattern in lower for pattern in patterns)]
    return matches or ["general"]


def _recommendations(posts: list[dict[str, Any]], repos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    topic_counts = Counter(tag for post in posts for tag in post.get("tags", []))
    repo_names = {repo["slug"] for repo in repos}
    recommendations = [
        {
            "id": "rec-run-graph",
            "title": "Promote runs and steps to first-class objects",
            "reason": "Community threads cluster around queues, job status, and batch orchestration rather than one-shot render commands.",
            "action": "Track every run as a graph with step status, timestamps, and artifacts. Surface that graph directly in the UI.",
            "evidence": f"{topic_counts.get('render queue', 0)} queue-heavy signals across Reddit scans.",
        },
        {
            "id": "rec-cloud-render",
            "title": "Keep render workers separate from the control plane",
            "reason": "Remotion operators favor a server/render-worker split; the renderer should stay stateless and parameterized.",
            "action": "Use the dashboard as a control plane and Cloud Run Jobs as workers. Pass render parameters as env/config, not hardcoded project values.",
            "evidence": "Matches the Cloud Run Job path plus Remotion server-render patterns.",
        },
        {
            "id": "rec-visual-workflow",
            "title": "Make the workflow visible like n8n, not hidden in logs",
            "reason": "Workflow UI keeps showing up in both automation and creator tooling conversations because it reduces orchestration anxiety.",
            "action": "Expose agent stages, live execution state, and outputs in a graph view instead of only cards and logs.",
            "evidence": f"{topic_counts.get('workflow UI', 0)} workflow-oriented signals; curated repo set includes {', '.join(sorted(repo_names))}.",
        },
        {
            "id": "rec-dual-render-lane",
            "title": "Treat Helios as an experimental lane, not the only lane",
            "reason": "Helios-style browser-native motion is compelling, but Remotion remains the stable production backbone for parameterized compositions.",
            "action": "Keep a stable Remotion lane for deterministic renders and a Helios lane for high-motion experiments.",
            "evidence": "Supported by the live repo split: Remotion projects plus the Helios V2 prototype.",
        },
        {
            "id": "rec-design-handoff",
            "title": "Turn design references into code-ready motion tokens",
            "reason": "Figma and motion-design communities converge on reusable type scales, spacing systems, and motion presets rather than ad hoc one-off scenes.",
            "action": "Store scene-level style hints such as font family, caption treatment, texture, and motion preset alongside the edit manifest so the renderer can stay expressive and consistent.",
            "evidence": f"{topic_counts.get('figma handoff', 0)} design-handoff signals and {topic_counts.get('motion design', 0)} motion-design signals across scans.",
        },
        {
            "id": "rec-vision-curation",
            "title": "Score images on editorial usefulness, not just download success",
            "reason": "Open-source editor communities repeatedly separate asset ingestion from asset curation; the useful layer is ranking, not scraping.",
            "action": "Attach structured vision metadata to every downloaded image and rank assets per scene using tags, clutter, text density, and documentary value.",
            "evidence": f"{topic_counts.get('asset curation', 0)} asset-curation signals plus the repo's existing NIM vision layer.",
        },
    ]
    return recommendations


def scan_community_signal(
    subreddits: Optional[list[str]] = None,
    repos: Optional[list[str]] = None,
    per_subreddit: int = 4,
) -> dict[str, Any]:
    chosen_subreddits = subreddits or DEFAULT_SUBREDDITS
    discovered_posts: list[dict[str, Any]] = []
    discovered_repos = set(repos or CURATED_REPOS)

    for subreddit in chosen_subreddits:
        try:
            posts = _reddit_top_posts(subreddit, limit=per_subreddit)
        except Exception as exc:
            discovered_posts.append(
                {
                    "id": f"reddit-{subreddit}-error",
                    "source": "reddit",
                    "subreddit": subreddit,
                    "title": f"Could not scan r/{subreddit}",
                    "summary": str(exc),
                    "url": f"https://www.reddit.com/r/{subreddit}/",
                    "score": 0,
                    "comments": 0,
                    "created_utc": int(time.time()),
                    "repo_hits": [],
                    "tags": ["scan-error"],
                }
            )
            continue

        discovered_posts.extend(posts)
        for post in posts:
            discovered_repos.update(post.get("repo_hits", []))

    repo_payloads: list[dict[str, Any]] = []
    for slug in sorted(discovered_repos):
        try:
            repo_payloads.append(_github_repo(slug))
        except Exception as exc:
            repo_payloads.append(
                {
                    "id": f"repo-{slug.replace('/', '-')}",
                    "slug": slug,
                    "name": slug,
                    "description": f"Repo metadata unavailable: {exc}",
                    "stars": 0,
                    "forks": 0,
                    "language": "n/a",
                    "updated_at": "",
                    "topics": [],
                    "url": f"https://github.com/{slug}",
                }
            )

    discovered_posts.sort(key=lambda item: (item.get("score", 0), item.get("comments", 0)), reverse=True)
    repo_payloads.sort(key=lambda item: item.get("stars", 0), reverse=True)

    recommendations = _recommendations(discovered_posts, repo_payloads)
    summary = {
        "subreddits_scanned": chosen_subreddits,
        "signals_found": len(discovered_posts),
        "repos_studied": len(repo_payloads),
        "top_tags": Counter(tag for post in discovered_posts for tag in post.get("tags", [])).most_common(6),
    }
    return {
        "summary": summary,
        "signals": discovered_posts,
        "repos": repo_payloads,
        "recommendations": recommendations,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scan Reddit and GitHub for creator-tooling community signals.")
    parser.add_argument("--subreddit", action="append", default=[], help="Subreddit to scan. Repeatable.")
    parser.add_argument("--repo", action="append", default=[], help="GitHub repo slug to include. Repeatable.")
    parser.add_argument("--per-subreddit", type=int, default=4, help="How many posts to fetch per subreddit.")
    parser.add_argument("--output", default="", help="Optional JSON output path.")
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    payload = scan_community_signal(
        subreddits=args.subreddit or None,
        repos=args.repo or None,
        per_subreddit=max(args.per_subreddit, 1),
    )

    if args.output:
        out_path = Path(args.output).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    from pathlib import Path

    main()
