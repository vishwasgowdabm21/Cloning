#!/usr/bin/env python3
"""
NVIDIA NIM Visual Lab

- Generate images from prompts using NIM visual endpoints (Flux by default).
- Optional batch background removal for scrapbook cutouts.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
from typing import Any

import requests


DEFAULT_FLUX_ENDPOINT = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell"
SCHNELL_ALLOWED_SIZES = [768, 832, 896, 960, 1024, 1088, 1152, 1216, 1280, 1344]


def _auth_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _decode_image_payload(data: Any) -> bytes:
    """
    Best-effort decode of common image response shapes.
    Handles raw base64 strings, OpenAI-style lists, and direct binary fields.
    """
    if isinstance(data, str):
        # Sometimes APIs return pure base64 strings.
        try:
            return base64.b64decode(data)
        except Exception as exc:
            raise ValueError("Unable to decode image from string payload") from exc

    if isinstance(data, dict):
        for key in ("image", "image_base64", "b64_json", "artifacts"):
            if key not in data:
                continue
            value = data[key]
            if isinstance(value, str):
                return base64.b64decode(value)
            if isinstance(value, list) and value:
                first = value[0]
                if isinstance(first, str):
                    return base64.b64decode(first)
                if isinstance(first, dict):
                    for nested in ("base64", "b64_json", "image", "binary"):
                        if nested in first and isinstance(first[nested], str):
                            return base64.b64decode(first[nested])

        # OpenAI-like image response schema
        if "data" in data and isinstance(data["data"], list) and data["data"]:
            first = data["data"][0]
            if isinstance(first, dict):
                for nested in ("b64_json", "image_base64"):
                    if nested in first and isinstance(first[nested], str):
                        return base64.b64decode(first[nested])

    raise ValueError("Could not find a decodable image field in API response")


def _nearest_allowed_size(value: int) -> int:
    return min(SCHNELL_ALLOWED_SIZES, key=lambda allowed: abs(allowed - value))


def _normalized_generation_payload(
    *,
    endpoint: str,
    prompt: str,
    width: int,
    height: int,
    steps: int,
    guidance_scale: float,
    seed: int,
    extra_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "prompt": prompt,
        "width": width,
        "height": height,
        "steps": steps,
        "guidance_scale": guidance_scale,
        "seed": seed,
    }

    endpoint_lower = endpoint.lower()
    if "flux.1-schnell" in endpoint_lower:
        payload = {
            "prompt": prompt,
            "width": _nearest_allowed_size(width),
            "height": _nearest_allowed_size(height),
            "steps": min(max(steps, 1), 4),
            "seed": seed,
        }

    if extra_payload:
        payload.update(extra_payload)
    return payload


def generate_images(
    *,
    api_key: str,
    endpoint: str,
    prompts: list[str],
    output_dir: Path,
    width: int,
    height: int,
    guidance_scale: float,
    steps: int,
    seed_start: int,
    extra_payload: dict[str, Any] | None,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for idx, prompt in enumerate(prompts, start=1):
        payload = _normalized_generation_payload(
            endpoint=endpoint,
            prompt=prompt,
            width=width,
            height=height,
            steps=steps,
            guidance_scale=guidance_scale,
            seed=seed_start + idx,
            extra_payload=extra_payload,
        )

        resp = requests.post(endpoint, headers=_auth_headers(api_key), json=payload, timeout=240)
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Generation failed for prompt #{idx}: HTTP {resp.status_code} - {resp.text[:600]}"
            )

        out_file = output_dir / f"gen_{idx:03d}.png"

        content_type = resp.headers.get("Content-Type", "")
        if content_type.startswith("image/"):
            out_file.write_bytes(resp.content)
        else:
            body = resp.json()
            image_bytes = _decode_image_payload(body)
            out_file.write_bytes(image_bytes)

        meta = {
            "prompt": prompt,
            "endpoint": endpoint,
            "width": width,
            "height": height,
            "steps": steps,
            "guidance_scale": guidance_scale,
        }
        out_file.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        written.append(out_file)

    return written


def batch_remove_backgrounds(
    *,
    input_dir: Path,
    output_dir: Path,
    limit: int,
) -> list[Path]:
    try:
        from rembg import remove  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "rembg with onnxruntime backend is required for cutout mode. "
            "Install with: pip install \"rembg[cpu]\""
        ) from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    candidates = [
        p for p in sorted(input_dir.glob("*")) if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    ]
    candidates = candidates[:limit]

    written: list[Path] = []
    for p in candidates:
        data = p.read_bytes()
        out = remove(data)
        target = output_dir / f"cutout_{p.stem}.png"
        target.write_bytes(out)
        written.append(target)
    return written


def _read_prompts(prompt: str | None, prompts_file: str | None, repeat: int) -> list[str]:
    prompts: list[str] = []
    if prompt:
        prompts.extend([prompt] * max(repeat, 1))
    if prompts_file:
        lines = Path(prompts_file).read_text(encoding="utf-8").splitlines()
        prompts.extend([ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")])
    if not prompts:
        raise ValueError("Provide --prompt and/or --prompts-file")
    return prompts


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="NVIDIA NIM visual generation + cutout lab")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="Generate images from text prompts")
    g.add_argument("--api-key", default=os.getenv("NVIDIA_API_KEY", ""))
    g.add_argument("--endpoint", default=DEFAULT_FLUX_ENDPOINT)
    g.add_argument("--prompt")
    g.add_argument("--prompts-file")
    g.add_argument("--repeat", type=int, default=1)
    g.add_argument("--output-dir", required=True)
    g.add_argument("--width", type=int, default=1920)
    g.add_argument("--height", type=int, default=1080)
    g.add_argument("--guidance-scale", type=float, default=4.0)
    g.add_argument("--steps", type=int, default=28)
    g.add_argument("--seed-start", type=int, default=1000)
    g.add_argument(
        "--extra-json",
        default="",
        help="Optional JSON object merged into request payload",
    )

    c = sub.add_parser("cutout", help="Batch remove image backgrounds")
    c.add_argument("--input-dir", required=True)
    c.add_argument("--output-dir", required=True)
    c.add_argument("--limit", type=int, default=40)

    return p


def main() -> None:
    args = _parser().parse_args()

    if args.cmd == "generate":
        if not args.api_key:
            raise SystemExit("NVIDIA_API_KEY is required")

        extra_payload = json.loads(args.extra_json) if args.extra_json else None
        prompts = _read_prompts(args.prompt, args.prompts_file, args.repeat)
        files = generate_images(
            api_key=args.api_key,
            endpoint=args.endpoint,
            prompts=prompts,
            output_dir=Path(args.output_dir).expanduser(),
            width=args.width,
            height=args.height,
            guidance_scale=args.guidance_scale,
            steps=args.steps,
            seed_start=args.seed_start,
            extra_payload=extra_payload,
        )
        print(json.dumps({"generated": [str(f) for f in files]}, indent=2))
        return

    if args.cmd == "cutout":
        files = batch_remove_backgrounds(
            input_dir=Path(args.input_dir).expanduser(),
            output_dir=Path(args.output_dir).expanduser(),
            limit=max(args.limit, 1),
        )
        print(json.dumps({"cutouts": [str(f) for f in files]}, indent=2))
        return


if __name__ == "__main__":
    main()
