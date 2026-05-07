#!/usr/bin/env python3
"""
Generate planned illustrated moments with NVIDIA Flux and save them using
stable filenames that the edit map can reference directly.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import urllib.request
from pathlib import Path
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_PLAN_PATH = PROJECT_DIR / "notes" / "editorial_illustration_prompts.json"
DEFAULT_OUTPUT_DIR = PROJECT_DIR / "public" / "assets" / "generated"
DEFAULT_ENDPOINT = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell"
SCHNELL_ALLOWED_SIZES = [768, 832, 896, 960, 1024, 1088, 1152, 1216, 1280, 1344]


def _decode_image_payload(data: Any) -> bytes:
    if isinstance(data, str):
        return base64.b64decode(data)
    if isinstance(data, dict):
        for key in ("image", "image_base64", "b64_json", "artifacts"):
            value = data.get(key)
            if isinstance(value, str):
                return base64.b64decode(value)
            if isinstance(value, list) and value:
                first = value[0]
                if isinstance(first, str):
                    return base64.b64decode(first)
                if isinstance(first, dict):
                    for nested in ("base64", "b64_json", "image", "binary"):
                        encoded = first.get(nested)
                        if isinstance(encoded, str):
                            return base64.b64decode(encoded)
        if isinstance(data.get("data"), list) and data["data"]:
            first = data["data"][0]
            if isinstance(first, dict):
                for nested in ("b64_json", "image_base64"):
                    encoded = first.get(nested)
                    if isinstance(encoded, str):
                        return base64.b64decode(encoded)
    raise ValueError("Could not decode image payload from API response.")


def _nearest_allowed_size(value: int) -> int:
    return min(SCHNELL_ALLOWED_SIZES, key=lambda allowed: abs(allowed - value))


def _generate_image(
    *,
    api_key: str,
    endpoint: str,
    prompt: str,
    width: int,
    height: int,
    steps: int,
    guidance_scale: float,
    seed: int,
) -> bytes:
    payload = json.dumps(
        {
            "prompt": prompt,
            "width": _nearest_allowed_size(width),
            "height": _nearest_allowed_size(height),
            "steps": min(max(steps, 1), 4),
            "seed": seed,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=240) as response:
        body = response.read()
        content_type = response.headers.get("Content-Type", "")
    if content_type.startswith("image/"):
        return body
    return _decode_image_payload(json.loads(body.decode("utf-8")))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate planned editorial illustrations with NVIDIA Flux.")
    parser.add_argument("--plan-path", default=str(DEFAULT_PLAN_PATH))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--endpoint", default=os.getenv("NVIDIA_FLUX_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--width", type=int, default=1344)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--guidance-scale", type=float, default=4.0)
    parser.add_argument("--seed-start", type=int, default=1600)
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on how many illustrations to generate.")
    parser.add_argument("--force", action="store_true", help="Regenerate even if the asset already exists.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise SystemExit("NVIDIA_API_KEY is required")

    plan_path = Path(args.plan_path).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    payload = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise SystemExit("Illustration plan must be a JSON array.")

    items = [item for item in payload if isinstance(item, dict)]
    if args.limit > 0:
        items = items[: args.limit]

    written: list[str] = []
    for index, item in enumerate(items, start=1):
        asset_rel = " ".join(str(item.get("asset") or "").split())
        prompt = " ".join(str(item.get("prompt") or "").split())
        if not asset_rel or not prompt:
            continue
        target = output_dir / asset_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not args.force:
            written.append(str(target))
            continue

        image_bytes = _generate_image(
            api_key=api_key,
            endpoint=args.endpoint,
            prompt=prompt,
            width=max(args.width, 640),
            height=max(args.height, 360),
            steps=max(args.steps, 1),
            guidance_scale=max(args.guidance_scale, 1.0),
            seed=args.seed_start + index,
        )
        target.write_bytes(image_bytes)
        target.with_suffix(target.suffix + ".json").write_text(
            json.dumps(
                {
                    "asset": asset_rel,
                    "prompt": prompt,
                    "headline": item.get("headline"),
                    "subtext": item.get("subtext"),
                    "kicker": item.get("kicker"),
                    "endpoint": args.endpoint,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        written.append(str(target))

    print(json.dumps({"generated": written}, indent=2))
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
