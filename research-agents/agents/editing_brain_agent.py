"""
Editing Brain Agent — NVIDIA NIM powered planning + render QA.
"""

import os
from pathlib import Path

from agents.base_agent import BaseAgent
from utils.logger import agent_log, agent_panel
from video_studio.nim_editing_brain import (
    DEFAULT_BASE_URL,
    DEFAULT_LLM_MODEL,
    DEFAULT_VISION_MODEL,
    NimEditingBrain,
)


class EditingBrainAgent(BaseAgent):
    name = "editing_brain"

    def __init__(self, config, store):
        super().__init__(config, store)
        self.api_key = os.getenv("NVIDIA_API_KEY", "")
        self.base_url = os.getenv("NVIDIA_NIM_BASE_URL", DEFAULT_BASE_URL)
        self.llm_model = config.get("editing_brain_llm_model", os.getenv("NVIDIA_NIM_MODEL", DEFAULT_LLM_MODEL))
        self.vision_model = config.get(
            "editing_brain_vision_model",
            os.getenv("NVIDIA_NIM_VISION_MODEL", DEFAULT_VISION_MODEL),
        )

    async def run(self):
        if not self.api_key:
            agent_log(self.name, "NVIDIA_API_KEY missing", "error")
            return 0

        script_path = self.config.get("editing_script_path")
        if not script_path:
            agent_log(self.name, "editing_script_path missing in config", "warning")
            return 0

        try:
            brain = NimEditingBrain(
                api_key=self.api_key,
                base_url=self.base_url,
                llm_model=self.llm_model,
                vision_model=self.vision_model,
            )

            public_dir = Path(self.config.get("editing_public_dir", "../mobster-video/public")).expanduser()
            asset_dirs = [
                Path(p).expanduser()
                for p in self.config.get("editing_assets_dirs", [
                    "../mobster-video/public/images",
                    "../mobster-video/public/cutouts",
                ])
            ]
            audio_path = Path(self.config.get("editing_audio_path", "../mobster-video/public/audio/narration.mp3")).expanduser()
            manifest_path = Path(
                self.config.get("editing_manifest_out", "../mobster-video/public/manifests/generated_manifest.json")
            ).expanduser()
            plan_report = Path(
                self.config.get("editing_plan_report_out", os.path.join(self.store.agent_dir(self.name), "plan_report.json"))
            ).expanduser()
            enabled_style_packs = self.config.get(
                "editing_enabled_style_packs",
                ["editorial-documentary", "hybrid-social-explainer", "bold-motion-explainer"],
            )

            plan = brain.plan(
                title=self.config.get("editing_title", self.topic or "Documentary Draft"),
                script_path=Path(script_path).expanduser(),
                public_dir=public_dir,
                asset_dirs=asset_dirs,
                audio_path=audio_path,
                output_manifest=manifest_path,
                output_report=plan_report,
                target_seconds=int(self.config.get("editing_target_seconds", 0)),
                max_scenes=int(self.config.get("editing_max_scenes", 18)),
                annotate_with_vision=bool(self.config.get("editing_asset_vision_annotate", True)),
                annotate_limit=int(self.config.get("editing_asset_vision_limit", 20)),
                enabled_style_packs=[
                    str(pack)
                    for pack in enabled_style_packs
                    if str(pack).strip()
                ],
                default_show_style=str(
                    self.config.get("editing_default_show_style", "editorial-documentary")
                ),
                caption_strategy=str(
                    self.config.get("editing_caption_strategy", "editorial-word-by-word")
                ),
                asset_diversity_threshold=float(
                    self.config.get("editing_asset_diversity_threshold", 0.35)
                ),
            )

            self.save({"type": "manifest", "path": str(manifest_path), "scene_count": plan.get("scene_count", 0)})

            maybe_video = self.config.get("editing_review_video_path")
            if maybe_video:
                review_out = Path(
                    self.config.get("editing_review_report_out", os.path.join(self.store.agent_dir(self.name), "review_report.json"))
                ).expanduser()
                review = brain.review_render(
                    video_path=Path(maybe_video).expanduser(),
                    output_report=review_out,
                    sample_every_sec=int(self.config.get("editing_review_sample_every_sec", 6)),
                    max_frames=int(self.config.get("editing_review_max_frames", 24)),
                    readability_floor=int(
                        self.config.get("editing_review_readability_floor", 70)
                    ),
                    clutter_tolerance=str(
                        self.config.get("editing_review_clutter_tolerance", "medium")
                    ),
                )
                self.save(
                    {
                        "type": "review",
                        "path": str(review_out),
                        "overall_score": review.get("summary", {}).get("overall_score"),
                    }
                )

            agent_panel(
                self.name,
                "Editing Brain Complete",
                f"Manifest: {manifest_path}\nPlan report: {plan_report}",
            )
            return 1
        except Exception as exc:
            agent_log(self.name, f"Failed: {exc}", "error")
            return 0
