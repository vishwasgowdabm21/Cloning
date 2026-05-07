#!/usr/bin/env python3
"""
Audit cue assets for quality before rendering.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from asset_quality import evaluate_asset


PROJECT_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = PROJECT_DIR / "public"
DEFAULT_EDIT_MAP = PROJECT_DIR / "src" / "assets" / "audio" / "edit_map.json"
DEFAULT_REPORT = PROJECT_DIR / "out" / "asset_audit_report.json"

ASSET_DIRS = {
    "Image": PUBLIC_DIR / "assets" / "generated",
    "ContextImage": PUBLIC_DIR / "assets" / "contextual",
    "RedditDocument": PUBLIC_DIR / "assets" / "reddit",
}

DEFAULT_ROLES = {
    "Image": "concept",
    "ContextImage": "background",
    "RedditDocument": "document",
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit edit-map assets for quality issues.")
    parser.add_argument("--edit-map", default=str(DEFAULT_EDIT_MAP))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--max-timestamp-sec", type=float)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    edit_map_path = Path(args.edit_map).expanduser().resolve()
    report_path = Path(args.report).expanduser().resolve()

    cues = _load_json(edit_map_path)
    if not isinstance(cues, list):
        raise SystemExit(f"Edit map is not a list: {edit_map_path}")

    failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []

    for cue in cues:
        if not isinstance(cue, dict):
            continue
        timestamp_sec = float(cue.get("timestamp_sec", 0.0))
        if args.max_timestamp_sec is not None and timestamp_sec > args.max_timestamp_sec:
            continue

        cue_type = cue.get("type")
        props = cue.get("props") or {}
        src = props.get("src")
        asset_root = ASSET_DIRS.get(str(cue_type))
        if not asset_root or not src:
            continue

        asset_path = asset_root / str(src)
        if not asset_path.exists():
            failures.append(
                {
                    "timestamp_sec": timestamp_sec,
                    "type": cue_type,
                    "src": str(src),
                    "issue": "missing asset",
                    "path": str(asset_path),
                }
            )
            continue

        role = str(props.get("role") or DEFAULT_ROLES.get(str(cue_type), "background"))
        quality = evaluate_asset(asset_path, role=role)
        record = {
            "timestamp_sec": round(timestamp_sec, 2),
            "type": cue_type,
            "src": str(src),
            "role": role,
            "status": quality["status"],
            "metrics": quality["metrics"],
            "failures": quality["failures"],
            "warnings": quality["warnings"],
        }
        checked.append(record)
        if quality["status"] == "failed":
            failures.append(record)
        elif quality["warnings"]:
            warnings.append(record)

    report = {
        "status": "ok" if not failures else "failed",
        "checked_count": len(checked),
        "failures": failures,
        "warnings": warnings,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
