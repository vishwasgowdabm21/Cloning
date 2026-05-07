from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import base64

import requests

from .config import Settings


@dataclass
class Plan:
    action: str
    prompt: str
    params: Dict[str, Any]
    reply: str


class IntentPlanner:
    def __init__(self, settings: Settings):
        self.settings = settings

    def plan(self, text: str, state: Dict[str, Any], recent_messages: List[Dict[str, Any]]) -> Plan:
        if self.settings.nvidia_api_key:
            llm_plan = self._try_llm_plan(text, state, recent_messages)
            if llm_plan:
                return llm_plan
        return self._rule_based_plan(text, state)

    def enhance_prompt(self, plan: Plan, state: Dict[str, Any], recent_messages: List[Dict[str, Any]]) -> str:
        base_prompt = plan.prompt.strip()
        memory = state.get("preferences", [])[-6:]
        last_prompt = state.get("last_prompt", "").strip()
        if not self.settings.nvidia_api_key:
            parts = []
            if last_prompt and any(token in base_prompt.lower() for token in ["same", "as before", "like before"]):
                parts.append(f"Reference prior direction: {last_prompt}.")
            if memory:
                parts.append("Persistent preferences: " + "; ".join(memory))
            parts.append(base_prompt)
            return " ".join(part for part in parts if part).strip()

        payload = {
            "task": plan.action,
            "prompt": base_prompt,
            "state": {
                "preferences": memory,
                "last_prompt": last_prompt,
                "last_kind": state.get("last_kind", ""),
            },
            "recent_messages": recent_messages[-4:],
            "instructions": (
                "Rewrite the generation prompt for clarity and production quality. "
                "Keep it concise. Preserve user intent. Return only the rewritten prompt."
            ),
        }
        try:
            response = requests.post(
                f"{self.settings.nvidia_nim_base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.settings.nim_chat_model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": "You improve media generation prompts. Output only the final prompt."},
                        {"role": "user", "content": json.dumps(payload)},
                    ],
                },
                timeout=30,
            )
            response.raise_for_status()
            candidate = response.json()["choices"][0]["message"]["content"].strip()
            return candidate or base_prompt
        except Exception:
            return base_prompt

    def analyze_reference_face(self, image_bytes: bytes) -> Dict[str, Any]:
        if not self.settings.nvidia_api_key:
            return {"summary": "Reference face locked, but no vision model is configured yet."}
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "model": "meta/llama-3.2-90b-vision-instruct",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Describe the main face or character in this image in compact JSON. "
                                "Keys: gender_presentation, age_range, hair, skin_tone, notable_features, "
                                "face_shape, expression, accessories, and one short summary string."
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                        },
                    ],
                }
            ],
            "temperature": 0.2,
            "max_tokens": 400,
        }
        try:
            response = requests.post(
                f"{self.settings.nvidia_nim_base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=120,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"].strip()
            json_match = re.search(r"\{.*\}", content, re.S)
            if json_match:
                return json.loads(json_match.group(0))
            return {"summary": content}
        except Exception as exc:
            return {"summary": "Reference face locked.", "analysis_error": str(exc)}

    def _try_llm_plan(
        self,
        text: str,
        state: Dict[str, Any],
        recent_messages: List[Dict[str, Any]],
    ) -> Optional[Plan]:
        prompt = {
            "request": text,
            "state": state,
            "recent_messages": recent_messages[-6:],
            "instructions": {
                "actions": [
                    "image_generate",
                    "image_edit",
                    "video_generate",
                    "remember",
                    "ops_status",
                    "ops_update",
                    "ops_restart_image",
                    "ops_restart_video",
                    "ops_pull_workflows",
                    "chat",
                ],
                "return_json": {
                    "action": "one action string",
                    "prompt": "clean generation prompt or remembered text",
                    "params": {
                        "variations": 1,
                        "duration_seconds": 5,
                        "aspect_ratio": "1:1",
                    },
                    "reply": "one short operator reply to the user",
                },
            },
        }
        try:
            response = requests.post(
                f"{self.settings.nvidia_nim_base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.settings.nim_chat_model,
                    "temperature": 0.1,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a Telegram media operator planner. "
                                "Return only valid JSON. Prefer concrete actions. "
                                "If user requests memory, use remember. "
                                "If user asks for install/update/restart/status, use matching ops action."
                            ),
                        },
                        {"role": "user", "content": json.dumps(prompt)},
                    ],
                },
                timeout=30,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            data = json.loads(content)
            return Plan(
                action=data["action"],
                prompt=data.get("prompt", text),
                params=data.get("params", {}),
                reply=data.get("reply", "Working on it."),
            )
        except Exception:
            return None

    def _rule_based_plan(self, text: str, state: Dict[str, Any]) -> Plan:
        lowered = text.lower()
        defaults = state.get("defaults", {})
        params = {
            "variations": self._extract_variations(lowered) or defaults.get("variations", 1),
            "duration_seconds": self._extract_duration(lowered) or defaults.get("duration_seconds", 5),
            "aspect_ratio": self._extract_aspect_ratio(lowered) or defaults.get("aspect_ratio", "1:1"),
        }

        if (
            lowered.startswith("remember")
            or "remember:" in lowered
            or "remember that" in lowered
            or "default to" in lowered
            or "by default" in lowered
        ):
            remembered = text.split(":", 1)[1].strip() if ":" in text else text
            return Plan("remember", remembered, params, "Stored that as chat memory.")

        if any(word in lowered for word in ["status", "health", "uptime", "gpu usage", "show logs"]):
            return Plan("ops_status", text, params, "Checking operator status.")
        if any(word in lowered for word in ["pull workflows", "update workflows"]):
            return Plan("ops_pull_workflows", text, params, "Pulling the latest workflows.")
        if any(word in lowered for word in ["update bot", "upgrade bot", "git pull", "update setup"]):
            return Plan("ops_update", text, params, "Updating the operator.")
        if "restart image" in lowered or "restart the image worker" in lowered:
            return Plan("ops_restart_image", text, params, "Restarting the image worker.")
        if "restart video" in lowered or "restart the video worker" in lowered:
            return Plan("ops_restart_video", text, params, "Restarting the video worker.")

        if any(word in lowered for word in ["animate", "video", "cinematic clip", "turn this into a video"]):
            cleaned = self._clean_prompt(text)
            return Plan("video_generate", cleaned, params, f"Submitting a video job with {params['duration_seconds']}s duration.")

        if any(word in lowered for word in ["edit", "change", "modify", "replace", "make this", "same but"]):
            cleaned = self._clean_prompt(text)
            return Plan("image_edit", cleaned, params, f"Editing the last asset with {params['variations']} variation(s).")

        if any(word in lowered for word in ["make", "generate", "create", "render", "draw", "imagine"]):
            cleaned = self._clean_prompt(text)
            return Plan("image_generate", cleaned, params, f"Generating {params['variations']} image variation(s).")

        return Plan("chat", text, params, "I can generate images, edit the last asset, animate assets into video, remember preferences, or manage workers.")

    def _clean_prompt(self, text: str) -> str:
        cleaned = re.sub(r"\b(make|generate|create|render|draw|imagine)\b", "", text, flags=re.I)
        return " ".join(cleaned.split()).strip() or text.strip()

    def _extract_variations(self, text: str) -> Optional[int]:
        match = re.search(r"\b(\d+)\s+(variation|variations|versions|images)\b", text)
        if match:
            return int(match.group(1))
        burst = re.search(r"\bu?(\d+)\s*images?\b", text)
        return int(burst.group(1)) if burst else None

    def _extract_duration(self, text: str) -> Optional[int]:
        match = re.search(r"\b(\d+)\s*(second|seconds|sec|s)\b", text)
        return int(match.group(1)) if match else None

    def _extract_aspect_ratio(self, text: str) -> Optional[str]:
        match = re.search(r"\b(\d+:\d+)\b", text)
        return match.group(1) if match else None
