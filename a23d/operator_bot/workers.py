from __future__ import annotations

import json
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from .config import Settings


@dataclass
class SubmissionResult:
    status: str
    remote_job_id: Optional[str]
    outputs: List[Any]
    raw: Dict[str, Any]


class TemplateRenderer:
    def __init__(self, template_path: Path):
        self.template_path = template_path

    def render(self, values: Dict[str, Any]) -> Dict[str, Any]:
        raw = self.template_path.read_text()
        for key, value in values.items():
            raw = raw.replace(f"{{{{{key}}}}}", str(value))
        return json.loads(raw)


class WorkerClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.image_template = TemplateRenderer(settings.image_workflow_template)
        self.video_template = TemplateRenderer(settings.video_workflow_template)
        self.edit_template = TemplateRenderer(settings.edit_workflow_template)
        self.executor = ThreadPoolExecutor(max_workers=settings.max_parallel_jobs)

    def submit_image(self, prompt: str, params: Dict[str, Any]) -> SubmissionResult:
        backend = self._choose_backend("image")
        if backend == "nvidia":
            return self._submit_nvidia_image(prompt, params)
        return self._submit(
            base_url=self.settings.comfyui_image_url,
            template=self.image_template,
            prompt=prompt,
            params=params,
        )

    def submit_video(self, prompt: str, params: Dict[str, Any]) -> SubmissionResult:
        backend = self._choose_backend("video")
        if backend == "nvidia":
            return self._submit_nvidia_video(prompt, params)
        return self._submit(
            base_url=self.settings.comfyui_video_url or self.settings.comfyui_image_url,
            template=self.video_template,
            prompt=prompt,
            params=params,
        )

    def submit_edit(self, prompt: str, params: Dict[str, Any]) -> SubmissionResult:
        backend = self._choose_backend("image")
        if backend == "nvidia":
            return SubmissionResult(
                status="error",
                remote_job_id=None,
                outputs=[],
                raw={"error": "NVIDIA edit mode is not configured yet. Use image generation or a ComfyUI worker for edit flows."},
            )
        return self._submit(
            base_url=self.settings.comfyui_image_url,
            template=self.edit_template,
            prompt=prompt,
            params=params,
        )

    def submit_image_burst(self, prompt: str, params: Dict[str, Any]) -> List[SubmissionResult]:
        count = max(1, int(params.get("variations", 1)))
        if count == 1:
            return [self.submit_image(prompt, params)]
        futures = []
        for _ in range(count):
            variant = dict(params)
            variant["seed"] = random.randint(1, 2**31 - 1)
            futures.append(self.executor.submit(self.submit_image, prompt, variant))
        results: List[SubmissionResult] = []
        for future in as_completed(futures):
            results.append(future.result())
        return results

    def _choose_backend(self, media_kind: str) -> str:
        if self.settings.generation_backend in {"nvidia", "comfy", "dry-run"}:
            return self.settings.generation_backend
        if media_kind == "image" and self.settings.nvidia_image_endpoint and self.settings.nvidia_api_key:
            return "nvidia"
        if media_kind == "video" and self.settings.nvidia_video_endpoint and self.settings.nvidia_api_key:
            return "nvidia"
        if media_kind == "image" and self.settings.comfyui_image_url:
            return "comfy"
        if media_kind == "video" and (self.settings.comfyui_video_url or self.settings.comfyui_image_url):
            return "comfy"
        return "dry-run"

    def _submit_nvidia_image(self, prompt: str, params: Dict[str, Any]) -> SubmissionResult:
        if not self.settings.nvidia_image_endpoint or not self.settings.nvidia_api_key:
            return SubmissionResult("dry_run", None, [], {"error": "NVIDIA image endpoint is not configured."})
        payload = {
            "prompt": prompt,
        }
        return self._post_json_endpoint(self.settings.nvidia_image_endpoint, payload, expects_binary=False)

    def _submit_nvidia_video(self, prompt: str, params: Dict[str, Any]) -> SubmissionResult:
        if not self.settings.nvidia_video_endpoint or not self.settings.nvidia_api_key:
            return SubmissionResult("dry_run", None, [], {"error": "NVIDIA video endpoint is not configured."})
        payload = {
            "model": self.settings.nvidia_video_model,
            "prompt": prompt,
            "seed": params.get("seed") or random.randint(1, 2**31 - 1),
            "duration_seconds": params.get("duration_seconds", 5),
        }
        return self._post_json_endpoint(self.settings.nvidia_video_endpoint, payload, expects_binary=False)

    def _post_json_endpoint(self, endpoint: str, payload: Dict[str, Any], expects_binary: bool) -> SubmissionResult:
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(endpoint, headers=headers, json=payload, timeout=240)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if expects_binary or content_type.startswith(("image/", "video/")):
                return SubmissionResult("completed", None, [], {"content_type": content_type, "size": len(response.content)})
            data = response.json()
            outputs: List[Any] = []
            for key in ("output", "outputs", "artifacts", "data"):
                value = data.get(key)
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, str):
                            outputs.append(item)
                        elif isinstance(item, dict):
                            if "base64" in item:
                                outputs.append(
                                    {
                                        "base64": item["base64"],
                                        "mime_type": item.get("mime_type") or item.get("content_type") or "image/jpeg",
                                    }
                                )
                            else:
                                outputs.extend([v for v in item.values() if isinstance(v, str) and v.startswith(("http://", "https://", "data:"))])
                elif isinstance(value, str):
                    outputs.append(value)
            return SubmissionResult(
                status=data.get("status", "completed"),
                remote_job_id=data.get("id") or data.get("job_id"),
                outputs=outputs,
                raw=data,
            )
        except Exception as exc:
            return SubmissionResult("error", None, [], {"error": str(exc), "payload": payload})

    def _submit(
        self,
        base_url: str,
        template: TemplateRenderer,
        prompt: str,
        params: Dict[str, Any],
    ) -> SubmissionResult:
        payload = self._build_payload(template, prompt, params)
        if not base_url:
            return SubmissionResult(
                status="dry_run",
                remote_job_id=None,
                outputs=[],
                raw={"payload": payload},
            )
        headers = {"Content-Type": "application/json"}
        if self.settings.comfyui_api_key:
            headers["Authorization"] = f"Bearer {self.settings.comfyui_api_key}"

        last_error = None
        for endpoint in ("/prompt", "/generate"):
            try:
                response = requests.post(
                    f"{base_url}{endpoint}",
                    headers=headers,
                    json=payload,
                    timeout=120,
                )
                if response.status_code == 404:
                    continue
                response.raise_for_status()
                data = response.json()
                return SubmissionResult(
                    status="queued",
                    remote_job_id=data.get("prompt_id") or data.get("job_id"),
                    outputs=data.get("outputs", []),
                    raw=data,
                )
            except Exception as exc:
                last_error = str(exc)
        return SubmissionResult(
            status="error",
            remote_job_id=None,
            outputs=[],
            raw={"error": last_error or "Submission failed."},
        )

    def _build_payload(self, template: TemplateRenderer, prompt: str, params: Dict[str, Any]) -> Dict[str, Any]:
        width, height = self._aspect_to_dimensions(params.get("aspect_ratio", "1:1"))
        values = {
            "PROMPT": prompt,
            "NEGATIVE_PROMPT": params.get("negative_prompt", ""),
            "SEED": params.get("seed") or random.randint(1, 2**31 - 1),
            "WIDTH": width,
            "HEIGHT": height,
            "VARIATIONS": params.get("variations", 1),
            "REFERENCE_IMAGE": params.get("reference_image", ""),
            "DURATION_SECONDS": params.get("duration_seconds", 5),
        }
        return template.render(values)

    def _aspect_to_dimensions(self, aspect_ratio: str) -> tuple[int, int]:
        if aspect_ratio == "9:16":
            return 720, 1280
        if aspect_ratio == "16:9":
            return 1280, 720
        if aspect_ratio == "4:5":
            return 1024, 1280
        return 1024, 1024


class OpsRunner:
    def __init__(self, settings: Settings):
        self.settings = settings

    def run(self, action: str) -> str:
        command = self.settings.op_commands.get(action, "").strip()
        if not command:
            return f"No command configured for `{action}`."
        completed = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = (completed.stdout or "") + ("\n" + completed.stderr if completed.stderr else "")
        output = output.strip() or "(no output)"
        prefix = "ok" if completed.returncode == 0 else f"exit {completed.returncode}"
        return f"{prefix}\n{output[:3500]}"
