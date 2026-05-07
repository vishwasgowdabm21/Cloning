"""
Asset Selector — Vision Score → Ranked Asset List
Reads vision analysis results from the store, filters by quality thresholds,
scores and ranks images by documentary relevance, and writes an approved manifest.

This is the missing connective tissue between vision_agent (which analyzes)
and the renderer (which needs a list of approved images in order).
"""

from __future__ import annotations

import os
import json
from pathlib import Path
from typing import Optional
from utils.logger import agent_log
from agents.base_agent import BaseAgent


# Minimum thresholds — images below these are rejected
MIN_DOCUMENTARY_SCORE = 5       # out of 10 (or 0-1 depending on model response)
MAX_CLUTTER_LEVEL = "high"      # reject if clutter == "high"
REQUIRE_USABLE = True           # reject if vision agent marked usable=False
MIN_EVIDENCE_VALUES = {"medium", "high"}  # reject "low" evidence value unless we have nothing else

CLUTTER_RANK = {"low": 3, "medium": 2, "high": 1, "unknown": 1}
EVIDENCE_RANK = {"high": 3, "medium": 2, "low": 1, "unknown": 1}
HUMAN_PRESENCE_BONUS = 0.5      # slight preference for images with people


class AssetSelector(BaseAgent):
    """
    Reads vision analysis from the result store, scores and ranks assets,
    writes an approved manifest to the project assets dir.
    """
    name = "asset_selector"

    def __init__(self, config: dict, store, project_assets_dir: Optional[str] = None):
        super().__init__(config, store)
        self.min_doc_score = config.get("min_documentary_score", MIN_DOCUMENTARY_SCORE)
        self.max_assets = config.get("max_selected_assets", 30)
        self.project_assets_dir = Path(project_assets_dir) if project_assets_dir else None
        self.fallback_to_best = config.get("fallback_to_best", True)  # if strict filtering yields < 5, relax

    async def run(self) -> int:
        vision_results = self.store.get("vision")
        if not vision_results:
            agent_log(self.name, "No vision analysis results found. Run vision_agent first.", "warning")
            return 0

        agent_log(self.name, f"Scoring {len(vision_results)} analyzed images", "analyze")

        scored = []
        rejected = []

        for item in vision_results:
            structured = item.get("structured", {})
            if not structured and item.get("analysis"):
                # Try to pull structured fields directly from top level
                structured = {
                    "documentary_score": item.get("documentary_score"),
                    "evidence_value": item.get("evidence_value", "unknown"),
                    "clutter": item.get("clutter", "unknown"),
                    "human_presence": item.get("human_presence", "unknown"),
                    "usable": item.get("usable"),
                    "caption": item.get("caption", ""),
                    "tags": item.get("tags", []),
                    "best_use": item.get("best_use", "background"),
                    "mood": item.get("mood", "unknown"),
                }

            score = self._compute_score(structured)
            passed = self._passes_filter(structured)

            entry = {
                **item,
                "selection_score": score,
                "approved": passed,
                "rejection_reason": None if passed else self._rejection_reason(structured),
            }

            if passed:
                scored.append(entry)
            else:
                rejected.append(entry)

        # Fallback: if strict filtering leaves fewer than 5 assets, take best of rejected
        if len(scored) < 5 and self.fallback_to_best and rejected:
            agent_log(self.name, f"Only {len(scored)} passed strict filter. Adding best fallbacks.", "warning")
            fallbacks = sorted(rejected, key=lambda x: x["selection_score"], reverse=True)
            for fb in fallbacks[:max(5 - len(scored), 0)]:
                fb["approved"] = True
                fb["rejection_reason"] = None
                fb["fallback"] = True
                scored.append(fb)

        # Sort by score descending
        scored.sort(key=lambda x: x["selection_score"], reverse=True)
        selected = scored[:self.max_assets]

        agent_log(self.name, f"Selected {len(selected)} / {len(vision_results)} images ({len(rejected)} rejected)", "success")

        # Log top selections
        for i, asset in enumerate(selected[:5]):
            s = asset.get("structured", {})
            caption = s.get("caption", asset.get("caption", ""))[:60]
            agent_log(self.name, f"  #{i+1} score={asset['selection_score']:.2f} | {caption}", "info")

        # Save manifest
        self._save_manifest(selected, rejected)

        # Also write to store for downstream use
        # Vision items use "image_path"; frame splicer uses "filepath" — normalise here
        for asset in selected:
            self.save({
                "type": "selected_asset",
                "filepath": asset.get("filepath") or asset.get("image_path"),
                "source_url": asset.get("source_url"),
                "selection_score": asset["selection_score"],
                "caption": asset.get("caption") or asset.get("structured", {}).get("caption", ""),
                "tags": asset.get("tags") or asset.get("structured", {}).get("tags", []),
                "best_use": asset.get("best_use") or asset.get("structured", {}).get("best_use", "background"),
                "approved": True,
            })

        return len(selected)

    def _compute_score(self, structured: dict) -> float:
        """Compute a 0-10 composite quality score."""
        score = 0.0

        # Documentary score (0-10 or 0-1 depending on model)
        doc_score = structured.get("documentary_score")
        if doc_score is not None:
            try:
                ds = float(doc_score)
                score += ds if ds <= 1.0 else ds / 10.0  # normalize to 0-1
                score *= 4  # weight: 40% of total
            except (ValueError, TypeError):
                pass

        # Evidence value (vision agent may return int score or string label)
        ev_raw = structured.get("evidence_value", "unknown")
        ev = str(ev_raw).lower() if not isinstance(ev_raw, (int, float)) else "high" if ev_raw >= 7 else "medium" if ev_raw >= 4 else "low"
        score += EVIDENCE_RANK.get(ev, 1) * (2 / 3)  # weight: ~20%

        # Clutter (lower is better; may be int 1-10 or string label)
        clutter_raw = structured.get("clutter", "unknown")
        clutter = str(clutter_raw).lower() if not isinstance(clutter_raw, (int, float)) else "low" if clutter_raw <= 3 else "medium" if clutter_raw <= 6 else "high"
        score += CLUTTER_RANK.get(clutter, 1) * (2 / 3)  # weight: ~20%

        # Human presence bonus (documentary videos benefit from faces/people)
        hp_raw = structured.get("human_presence", "unknown")
        hp = str(hp_raw).lower()
        if hp in ("yes", "true", "present", "1"):
            score += HUMAN_PRESENCE_BONUS

        # Best use bonus
        best_use = str(structured.get("best_use", "")).lower()
        if "hero" in best_use or "feature" in best_use:
            score += 0.5
        elif "background" in best_use:
            score += 0.2

        return min(score, 10.0)

    def _passes_filter(self, structured: dict) -> bool:
        """Apply hard rejection filters."""
        # Explicit unusable flag
        usable = structured.get("usable")
        if REQUIRE_USABLE and usable is False:
            return False

        # Clutter (vision agent may return int 1-10 or string label)
        clutter_raw = structured.get("clutter", "unknown")
        if isinstance(clutter_raw, (int, float)):
            clutter = "low" if clutter_raw <= 3 else "medium" if clutter_raw <= 6 else "high"
        else:
            clutter = str(clutter_raw).lower()
        if clutter == MAX_CLUTTER_LEVEL:
            return False

        # Documentary score threshold
        doc_score = structured.get("documentary_score")
        if doc_score is not None:
            try:
                ds = float(doc_score)
                normalized = ds if ds <= 1.0 else ds / 10.0
                if normalized < (self.min_doc_score / 10.0):
                    return False
            except (ValueError, TypeError):
                pass

        return True

    def _rejection_reason(self, structured: dict) -> str:
        reasons = []
        if structured.get("usable") is False:
            reasons.append("marked unusable by vision model")
        if structured.get("clutter", "").lower() == MAX_CLUTTER_LEVEL:
            reasons.append("high clutter")
        doc_score = structured.get("documentary_score")
        if doc_score is not None:
            try:
                ds = float(doc_score)
                normalized = ds if ds <= 1.0 else ds / 10.0
                if normalized < (self.min_doc_score / 10.0):
                    reasons.append(f"low documentary score ({doc_score})")
            except (ValueError, TypeError):
                pass
        return "; ".join(reasons) if reasons else "below threshold"

    def _save_manifest(self, selected: list[dict], rejected: list[dict]):
        manifest = {
            "total_analyzed": len(selected) + len(rejected),
            "selected": len(selected),
            "rejected": len(rejected),
            "assets": [
                {
                    "rank": i + 1,
                    "filepath": a.get("filepath") or a.get("image_path"),
                    "source_url": a.get("source_url"),
                    "selection_score": round(a["selection_score"], 3),
                    "approved": a["approved"],
                    "fallback": a.get("fallback", False),
                    "caption": a.get("caption") or a.get("structured", {}).get("caption", ""),
                    "tags": a.get("tags") or a.get("structured", {}).get("tags", []),
                    "best_use": a.get("best_use") or a.get("structured", {}).get("best_use", ""),
                    "evidence_value": a.get("structured", {}).get("evidence_value", ""),
                }
                for i, a in enumerate(selected)
            ],
            "rejected_assets": [
                {
                    "filepath": a.get("filepath"),
                    "rejection_reason": a.get("rejection_reason"),
                    "selection_score": round(a["selection_score"], 3),
                }
                for a in rejected
            ],
        }

        # Save to project dir if available
        if self.project_assets_dir:
            self.project_assets_dir.mkdir(parents=True, exist_ok=True)
            manifest_path = self.project_assets_dir / "assets_manifest.json"
        else:
            # Fallback: save in store output dir
            manifest_path = Path(self.store.output_dir) / "assets_manifest.json"

        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        agent_log(self.name, f"Manifest saved: {manifest_path}", "success")
