#!/usr/bin/env python3
"""
Shared image quality inspection helpers for the Epstein video pipeline.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageStat


ROLE_PROFILES: dict[str, dict[str, Any]] = {
    "background": {
        "min_width": 1280,
        "min_height": 720,
        "min_edge": 700,
        "min_file_size_bytes": 90_000,
        "min_edge_variance": 180.0,
        "min_gray_variance": 200.0,
        "landscape_required": True,
    },
    "portrait": {
        "min_width": 720,
        "min_height": 720,
        "min_edge": 650,
        "min_file_size_bytes": 70_000,
        "min_edge_variance": 110.0,
        "min_gray_variance": 120.0,
        "landscape_required": False,
    },
    "document": {
        "min_width": 900,
        "min_height": 540,
        "min_edge": 520,
        "min_file_size_bytes": 50_000,
        "min_edge_variance": 55.0,
        "min_gray_variance": 60.0,
        "landscape_required": False,
    },
    "concept": {
        "min_width": 900,
        "min_height": 900,
        "min_edge": 640,
        "min_file_size_bytes": 60_000,
        "min_edge_variance": 70.0,
        "min_gray_variance": 80.0,
        "landscape_required": False,
    },
}


def inspect_image(path: Path) -> dict[str, Any]:
    path = path.expanduser().resolve()
    file_size = path.stat().st_size

    with Image.open(path) as image:
        width, height = image.size
        grayscale = image.convert("L")
        edge_map = grayscale.filter(ImageFilter.FIND_EDGES)
        gray_stats = ImageStat.Stat(grayscale)
        edge_stats = ImageStat.Stat(edge_map)

    aspect_ratio = round(width / height, 4) if height else 0.0

    return {
        "path": str(path),
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio,
        "file_size_bytes": file_size,
        "mean_luma": round(float(gray_stats.mean[0]), 2),
        "gray_variance": round(float(gray_stats.var[0]), 2),
        "edge_mean": round(float(edge_stats.mean[0]), 2),
        "edge_variance": round(float(edge_stats.var[0]), 2),
    }


def evaluate_asset(path: Path, role: str = "background") -> dict[str, Any]:
    profile = ROLE_PROFILES.get(role, ROLE_PROFILES["background"])
    metrics = inspect_image(path)

    failures: list[str] = []
    warnings: list[str] = []

    width = metrics["width"]
    height = metrics["height"]
    min_edge = min(width, height)
    aspect_ratio = float(metrics["aspect_ratio"])

    if width < profile["min_width"]:
        failures.append(f"width {width}px is below {profile['min_width']}px")
    if height < profile["min_height"]:
        failures.append(f"height {height}px is below {profile['min_height']}px")
    if min_edge < profile["min_edge"]:
        failures.append(f"short edge {min_edge}px is below {profile['min_edge']}px")
    if metrics["file_size_bytes"] < profile["min_file_size_bytes"]:
        warnings.append(
            f"file size {metrics['file_size_bytes']} bytes is below {profile['min_file_size_bytes']}"
        )
    if metrics["edge_variance"] < profile["min_edge_variance"]:
        failures.append(
            f"edge variance {metrics['edge_variance']} is below {profile['min_edge_variance']}"
        )
    if metrics["gray_variance"] < profile["min_gray_variance"]:
        warnings.append(
            f"gray variance {metrics['gray_variance']} is below {profile['min_gray_variance']}"
        )
    if profile["landscape_required"] and width < height:
        failures.append(f"asset is portrait-oriented ({width}x{height}) for a landscape role")
    if aspect_ratio > 3.2 or aspect_ratio < 0.35:
        failures.append(f"aspect ratio {aspect_ratio} is too extreme")
    elif aspect_ratio > 2.5 or aspect_ratio < 0.6:
        warnings.append(f"aspect ratio {aspect_ratio} is unusual")

    status = "ok"
    if failures:
        status = "failed"
    elif warnings:
        status = "warn"

    return {
        "status": status,
        "role": role,
        "metrics": metrics,
        "failures": failures,
        "warnings": warnings,
    }
