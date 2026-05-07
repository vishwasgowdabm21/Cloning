#!/usr/bin/env python3
"""OpenClaw bridge for the private BoJack API exposed by clawbot-brain."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


DEFAULT_BRAIN_URL = "https://clawbot-brain-vx4u3uka2a-uc.a.run.app"


def brain_url() -> str:
    return os.environ.get("CLAWBOT_BRAIN_URL", DEFAULT_BRAIN_URL).rstrip("/")


def fetch_identity_token(audience: str) -> str:
    env_token = os.environ.get("CLAWBOT_BRAIN_TOKEN", "").strip()
    if env_token:
        return env_token

    metadata_url = (
        "http://metadata.google.internal/computeMetadata/v1/instance/"
        "service-accounts/default/identity"
    )
    params = urllib.parse.urlencode({"audience": audience, "format": "full"})
    req = urllib.request.Request(
        f"{metadata_url}?{params}",
        headers={"Metadata-Flavor": "Google"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return response.read().decode("utf-8").strip()
    except Exception:
        return ""


def request_json(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{brain_url()}{path}"
    token = fetch_identity_token(brain_url())
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore").strip()
        if exc.code in {401, 403}:
            raise RuntimeError(
                "Brain API rejected the request. "
                "Run this inside Cloud Run/OpenClaw with metadata access, "
                "or set CLAWBOT_BRAIN_TOKEN to a valid identity token.\n"
                f"URL: {url}\n"
                f"Response: {detail or exc.reason}"
            ) from exc
        raise RuntimeError(f"Brain API error {exc.code}: {detail or exc.reason}") from exc
    return json.loads(raw) if raw else {}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OpenClaw bridge to clawbot-brain BoJack runtime")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health", help="Check BoJack runtime health")

    lookup = sub.add_parser("lookup", help="Find the best BoJack episode/time matches for a query")
    lookup.add_argument("--query", required=True)
    lookup.add_argument("--top-k", type=int, default=6)
    lookup.add_argument("--episode-limit", type=int, default=5)

    match = sub.add_parser("match", help="Match a script block or full script against BoJack episodes")
    match.add_argument("--script-text")
    match.add_argument("--script-path")
    match.add_argument("--top-k-per-block", type=int, default=4)
    match.add_argument("--episode-limit", type=int, default=5)
    match.add_argument("--max-blocks", type=int, default=10)

    frames = sub.add_parser("frames", help="Retrieve exact BoJack frames for a query")
    frames.add_argument("--query", required=True)
    frames.add_argument("--matches", type=int, default=3)
    frames.add_argument("--frames-per-match", type=int, default=4)
    frames.add_argument("--output-dir")

    clip = sub.add_parser("clip", help="Extract an exact BoJack clip")
    clip.add_argument("--episode-id", required=True)
    clip.add_argument("--start-sec", type=float, required=True)
    clip.add_argument("--end-sec", type=float, required=True)
    clip.add_argument("--output-path")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.cmd == "health":
        payload = request_json("GET", "/api/bojack/health")
    elif args.cmd == "lookup":
        payload = request_json(
            "POST",
            "/api/bojack/lookup",
            {
                "query": args.query,
                "top_k": args.top_k,
                "episode_limit": args.episode_limit,
            },
        )
    elif args.cmd == "match":
        script_text = args.script_text
        if not script_text and args.script_path:
            with open(args.script_path, "r", encoding="utf-8") as handle:
                script_text = handle.read()
        if not script_text:
            raise SystemExit("Provide --script-text or --script-path")
        payload = request_json(
            "POST",
            "/api/bojack/match-script",
            {
                "script_text": script_text,
                "top_k_per_block": args.top_k_per_block,
                "episode_limit": args.episode_limit,
                "max_blocks": args.max_blocks,
            },
        )
    elif args.cmd == "frames":
        body = {
            "query": args.query,
            "matches": args.matches,
            "frames_per_match": args.frames_per_match,
        }
        if args.output_dir:
            body["output_dir"] = args.output_dir
        payload = request_json("POST", "/api/bojack/retrieve-frames", body)
    elif args.cmd == "clip":
        body = {
            "episode_id": args.episode_id,
            "start_sec": args.start_sec,
            "end_sec": args.end_sec,
        }
        if args.output_path:
            body["output_path"] = args.output_path
        payload = request_json("POST", "/api/bojack/extract-clip", body)
    else:
        raise SystemExit(f"Unknown command: {args.cmd}")

    json.dump(payload, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
