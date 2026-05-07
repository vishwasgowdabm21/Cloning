#!/usr/bin/env python3
"""
Pre-bake render-friendly stills for the Epstein Remotion project.

This avoids asking headless Chrome to decode giant source images and apply
full-screen blur filters on every frame.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFile, ImageFilter, ImageOps


ImageFile.LOAD_TRUNCATED_IMAGES = True

try:
    RESAMPLE = Image.Resampling.LANCZOS
except AttributeError:  # Pillow < 9.1
    RESAMPLE = Image.LANCZOS


PROJECT_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = PROJECT_DIR / "public"
EDIT_MAP_PATH = PROJECT_DIR / "src" / "assets" / "audio" / "edit_map.json"
MANIFEST_PATH = PROJECT_DIR / "src" / "assets" / "render_optimized_manifest.json"
REPORT_PATH = PROJECT_DIR / "out" / "render_asset_optimization_report.json"

SOURCE_DIRS = {
    "Image": PUBLIC_DIR / "assets" / "generated",
    "ContextImage": PUBLIC_DIR / "assets" / "contextual",
    "RedditDocument": PUBLIC_DIR / "assets" / "reddit",
}
CATEGORY_NAMES = {
    "Image": "generated",
    "ContextImage": "contextual",
    "RedditDocument": "reddit",
}

MAIN_OUTPUT_ROOT = PUBLIC_DIR / "assets" / "render" / "main"
BACKGROUND_OUTPUT_ROOT = PUBLIC_DIR / "assets" / "render" / "bg"
MAIN_MAX_SIZE = (1920, 1920)
BACKGROUND_SIZE = (1600, 900)
BACKGROUND_BLUR_RADIUS = 8
BACKGROUND_BRIGHTNESS = 0.58


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cue_key(cue_type: str, src: str) -> str:
    return f"{cue_type}:{src}"


def _flatten_to_rgb(image: Image.Image) -> Image.Image:
    if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
        base = Image.new("RGB", image.size, (0, 0, 0))
        alpha = image.getchannel("A") if "A" in image.getbands() else None
        base.paste(image.convert("RGBA"), mask=alpha)
        return base
    return image.convert("RGB")


def _resize_main(image: Image.Image) -> Image.Image:
    working = image.copy()
    working.thumbnail(MAIN_MAX_SIZE, RESAMPLE)
    return working


def _cover_resize(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    target_ratio = size[0] / size[1]
    image_ratio = image.width / image.height

    if image_ratio > target_ratio:
        crop_width = int(image.height * target_ratio)
        left = max((image.width - crop_width) // 2, 0)
        crop_box = (left, 0, left + crop_width, image.height)
    else:
        crop_height = int(image.width / target_ratio)
        top = max((image.height - crop_height) // 2, 0)
        crop_box = (0, top, image.width, top + crop_height)

    cropped = image.crop(crop_box)
    return cropped.resize(size, RESAMPLE)


def _save_main_image(source: Image.Image, output_path: Path) -> int:
    optimized = _resize_main(source)
    optimized = _flatten_to_rgb(optimized)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    optimized.save(
        output_path,
        format="JPEG",
        quality=84,
        optimize=True,
        progressive=True,
    )
    return output_path.stat().st_size


def _save_background_image(source: Image.Image, output_path: Path) -> int:
    background = _cover_resize(source, BACKGROUND_SIZE)
    background = _flatten_to_rgb(background)
    background = background.filter(ImageFilter.GaussianBlur(radius=BACKGROUND_BLUR_RADIUS))
    background = ImageEnhance.Brightness(background).enhance(BACKGROUND_BRIGHTNESS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    background.save(
        output_path,
        format="JPEG",
        quality=76,
        optimize=True,
        progressive=True,
    )
    return output_path.stat().st_size


def optimize_referenced_assets(
    edit_map_path: Path = EDIT_MAP_PATH,
    manifest_path: Path = MANIFEST_PATH,
    report_path: Path = REPORT_PATH,
) -> tuple[Path, Path]:
    edit_map = _load_json(edit_map_path)
    manifest: dict[str, dict[str, Any]] = {}
    report_items: list[dict[str, Any]] = []

    seen: set[str] = set()
    for cue in edit_map:
        cue_type = str(cue.get("type", ""))
        src = str(cue.get("props", {}).get("src", ""))
        if cue_type not in SOURCE_DIRS or not src:
            continue

        key = _cue_key(cue_type, src)
        if key in seen:
            continue
        seen.add(key)

        source_path = SOURCE_DIRS[cue_type] / src
        if not source_path.exists():
            report_items.append(
                {"key": key, "status": "missing", "source": str(source_path)}
            )
            continue

        category = CATEGORY_NAMES[cue_type]
        stem = Path(src).stem
        main_rel = Path("assets") / "render" / "main" / category / f"{stem}.jpg"
        bg_rel = Path("assets") / "render" / "bg" / category / f"{stem}.jpg"
        main_path = PUBLIC_DIR / main_rel
        bg_path = PUBLIC_DIR / bg_rel

        try:
            with Image.open(source_path) as opened:
                normalized = ImageOps.exif_transpose(opened)
                width, height = normalized.size
                source_bytes = source_path.stat().st_size
                main_bytes = _save_main_image(normalized, main_path)
                bg_bytes = _save_background_image(normalized, bg_path)
        except Exception as exc:  # pragma: no cover - defensive cleanup
            report_items.append(
                {"key": key, "status": "failed", "source": str(source_path), "error": str(exc)}
            )
            continue

        manifest[key] = {
            "focus": main_rel.as_posix(),
            "background": bg_rel.as_posix(),
            "width": width,
            "height": height,
            "sourceBytes": source_bytes,
            "optimizedBytes": main_bytes,
            "backgroundBytes": bg_bytes,
        }
        report_items.append(
            {
                "key": key,
                "status": "ok",
                "source": str(source_path),
                "width": width,
                "height": height,
                "sourceBytes": source_bytes,
                "optimizedBytes": main_bytes,
                "backgroundBytes": bg_bytes,
            }
        )

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    report = {
        "status": "ok",
        "optimizedCount": len(manifest),
        "items": report_items,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return manifest_path, report_path


def main() -> None:
    optimize_referenced_assets()


if __name__ == "__main__":
    main()
