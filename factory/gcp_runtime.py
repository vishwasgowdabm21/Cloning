from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any, Optional

import requests
from google.auth import default
from google.auth.transport.requests import Request
from google.cloud import storage


class GCPFactoryRuntime:
    def __init__(self) -> None:
        self.project_id = os.getenv("FACTORY_GCP_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT") or "cogent-genre-488914-u2"
        self.region = os.getenv("FACTORY_GCP_REGION", "us-central1")
        self.render_job = os.getenv("FACTORY_RENDER_JOB", "iran-render-job")
        self.render_bucket = os.getenv("FACTORY_RENDER_BUCKET", f"{self.project_id}-renders")
        self.dashboard_service = os.getenv("FACTORY_DASHBOARD_SERVICE", "claw-dashboard")
        self.brain_service = os.getenv("FACTORY_BRAIN_SERVICE", "clawbot-brain")
        configured_jobs = os.getenv(
            "FACTORY_JOB_NAMES",
            "factory-community-job,factory-creator-intel-job,factory-writer-job,factory-edit-job,iran-render-job",
        )
        self.factory_jobs = [item.strip() for item in configured_jobs.split(",") if item.strip()]

    @staticmethod
    def _condition_state(conditions: list[dict[str, Any]]) -> str:
        if not conditions:
            return "ready"
        if any(item.get("state") == "CONDITION_FAILED" for item in conditions):
            return "failed"
        if all(item.get("state") == "CONDITION_SUCCEEDED" for item in conditions):
            return "ready"
        return "running"

    def _token(self) -> str:
        credentials, _ = default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        credentials.refresh(Request())
        return credentials.token

    def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        headers = kwargs.pop("headers", {})
        response = requests.request(
            method,
            url,
            headers={"Authorization": f"Bearer {self._token()}", **headers},
            timeout=25,
            **kwargs,
        )
        response.raise_for_status()
        if not response.content:
            return {}
        return response.json()

    def _service_url(self, service_name: str) -> str:
        return f"https://run.googleapis.com/v2/projects/{self.project_id}/locations/{self.region}/services/{service_name}"

    def _job_url(self, job_name: str) -> str:
        return f"https://run.googleapis.com/v2/projects/{self.project_id}/locations/{self.region}/jobs/{job_name}"

    def get_service(self, service_name: str) -> dict[str, Any]:
        try:
            payload = self._request("GET", self._service_url(service_name))
            return {
                "name": service_name,
                "uri": payload.get("uri", ""),
                "latest_ready_revision": payload.get("latestReadyRevision", ""),
                "observed_generation": payload.get("observedGeneration", ""),
                "conditions": payload.get("conditions", []),
                "status": self._condition_state(payload.get("conditions", [])),
            }
        except Exception as exc:
            return {"name": service_name, "status": "error", "error": str(exc)}

    def get_job(self, job_name: Optional[str] = None) -> dict[str, Any]:
        chosen = job_name or self.render_job
        try:
            payload = self._request("GET", self._job_url(chosen))
            return {
                "name": chosen,
                "latest_created_execution": payload.get("latestCreatedExecution", {}).get("name", ""),
                "generation": payload.get("generation", ""),
                "conditions": payload.get("conditions", []),
                "template": payload.get("template", {}),
                "status": self._condition_state(payload.get("conditions", [])),
            }
        except Exception as exc:
            return {"name": chosen, "status": "error", "error": str(exc)}

    def list_jobs(self) -> list[dict[str, Any]]:
        return [self.get_job(name) for name in self.factory_jobs]

    def list_job_executions(self, job_name: Optional[str] = None, limit: int = 6) -> list[dict[str, Any]]:
        chosen = job_name or self.render_job
        try:
            payload = self._request("GET", f"{self._job_url(chosen)}/executions", params={"pageSize": limit})
        except Exception as exc:
            return [{"id": "execution-error", "status": "error", "title": str(exc)}]

        executions = []
        for item in payload.get("executions", []):
            name = item.get("name", "").split("/")[-1]
            conditions = item.get("conditions", [])
            status = "running"
            for condition in conditions:
                if condition.get("type") != "Completed":
                    continue
                if condition.get("state") == "CONDITION_SUCCEEDED":
                    status = "success"
                elif condition.get("state") == "CONDITION_FAILED":
                    status = "failed"
                else:
                    status = "running"
            executions.append(
                {
                    "id": name,
                    "title": name,
                    "status": status,
                    "started_at": item.get("startTime", ""),
                    "completed_at": item.get("completionTime", ""),
                    "log_uri": item.get("logUri", ""),
                }
            )
        return executions

    def list_recent_executions(self, limit_per_job: int = 3, limit_total: int = 16) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        for job_name in self.factory_jobs:
            for execution in self.list_job_executions(job_name, limit=limit_per_job):
                merged.append({**execution, "job_name": job_name})
        merged.sort(key=lambda item: item.get("started_at", "") or item.get("completed_at", ""), reverse=True)
        return merged[:limit_total]

    def execute_job(
        self,
        job_name: Optional[str] = None,
        *,
        args: Optional[list[str]] = None,
        env: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        chosen = job_name or self.render_job
        body: dict[str, Any] = {}
        if args or env:
            container_override: dict[str, Any] = {}
            if args:
                container_override["args"] = args
            if env:
                container_override["env"] = [{"name": key, "value": value} for key, value in env.items()]
            body["overrides"] = {"containerOverrides": [container_override]}

        payload = self._request("POST", f"{self._job_url(chosen)}:run", json=body)
        metadata = payload.get("metadata", {})
        return {
            "job": chosen,
            "operation": payload.get("name", "").split("/")[-1],
            "target": metadata.get("target", ""),
            "verb": metadata.get("verb", ""),
            "metadata": payload,
        }

    def execute_render_job(
        self,
        *,
        title: str,
        channel: str = "default",
        duration: int = 60,
        audio_url: str = "",
        bg_url: str = "",
        fg_url: str = "",
        fps: int = 30,
        output_file: str = "",
    ) -> dict[str, Any]:
        safe_title = (title or "ClawBot Render").strip() or "ClawBot Render"
        safe_audio = audio_url.strip() or "https://upload.wikimedia.org/wikipedia/commons/4/4e/A_major_scale.ogg"
        safe_bg = bg_url.strip() or "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"
        safe_fg = fg_url.strip() or safe_bg
        safe_duration = max(5, min(int(duration or 60), 3600))
        safe_fps = max(12, min(int(fps or 30), 60))

        if output_file.strip():
            chosen_output = output_file.strip()
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", safe_title.lower()).strip("-") or "clawbot-render"
            chosen_output = f"{slug}.mp4"

        env = {
            "RENDER_TITLE": safe_title,
            "RENDER_CHANNEL": channel.strip() or "default",
            "RENDER_AUDIO_URL": safe_audio,
            "RENDER_BACKGROUND_URL": safe_bg,
            "RENDER_FOREGROUND_URL": safe_fg,
            "RENDER_DURATION_SEC": str(safe_duration),
            "RENDER_FPS": str(safe_fps),
            "RENDER_OUTPUT_FILE": chosen_output,
        }
        payload = self.execute_job(self.render_job, env=env)
        return {
            **payload,
            "render": {
                "title": safe_title,
                "channel": env["RENDER_CHANNEL"],
                "duration": safe_duration,
                "fps": safe_fps,
                "output_file": chosen_output,
                "audio_url": safe_audio,
                "bg_url": safe_bg,
                "fg_url": safe_fg,
            },
        }

    def list_outputs(self, limit: int = 12) -> list[dict[str, Any]]:
        media_suffixes = {".mp4", ".mov", ".webm", ".m4v"}
        try:
            client = storage.Client(project=self.project_id)
            blobs = []
            for blob in client.list_blobs(self.render_bucket):
                if Path(blob.name).suffix.lower() not in media_suffixes:
                    continue
                blobs.append(blob)
            blobs.sort(key=lambda blob: blob.updated.timestamp() if blob.updated else 0, reverse=True)
        except Exception as exc:
            return [{"id": "output-error", "name": "Could not load render artifacts", "url": "", "updated_at": "", "size": 0, "status": str(exc)}]

        outputs = []
        for blob in blobs[:limit]:
            outputs.append(
                {
                    "id": blob.name,
                    "name": blob.name,
                    "url": f"https://storage.googleapis.com/{self.render_bucket}/{blob.name}",
                    "gs_url": f"gs://{self.render_bucket}/{blob.name}",
                    "updated_at": blob.updated.isoformat() if blob.updated else "",
                    "size": int(blob.size or 0),
                }
            )
        return outputs

    def list_factory_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        try:
            client = storage.Client(project=self.project_id)
            blobs = list(client.list_blobs(self.render_bucket, prefix="factory_runs/"))
        except Exception as exc:
            return [{"id": "run-error", "status": "error", "title": str(exc), "stages": []}]

        runs: dict[str, dict[str, Any]] = {}
        for blob in blobs:
            parts = Path(blob.name).parts
            if len(parts) < 3:
                continue
            run_id = parts[1]
            run = runs.setdefault(
                run_id,
                {
                    "id": run_id,
                    "title": run_id,
                    "topic": "",
                    "updated_at": blob.updated.isoformat() if blob.updated else "",
                    "created_at": "",
                    "stages": [],
                    "_stage_map": {},
                },
            )
            updated_at = blob.updated.isoformat() if blob.updated else ""
            if updated_at > run.get("updated_at", ""):
                run["updated_at"] = updated_at

            if blob.name.endswith("/run.json"):
                payload = json.loads(blob.download_as_text() or "{}")
                run["title"] = payload.get("topic") or payload.get("title") or run_id
                run["topic"] = payload.get("topic", run["title"])
                run["created_at"] = payload.get("created_at", run.get("created_at", ""))
                run["angle"] = payload.get("angle", "")
                run["creator_url"] = payload.get("creator_url", "")
                continue

            if "/stages/" in blob.name and blob.name.endswith("/report.json"):
                payload = json.loads(blob.download_as_text() or "{}")
                stage_name = payload.get("stage") or parts[3]
                run["_stage_map"][stage_name] = payload

        stage_order = ["community_scan", "creator_intel", "writer_room", "edit_plan", "render_job"]
        finalized: list[dict[str, Any]] = []
        for run in runs.values():
            stages = list(run.pop("_stage_map").values())
            stages.sort(key=lambda item: stage_order.index(item.get("stage")) if item.get("stage") in stage_order else 99)
            run["stages"] = stages
            failures = [stage for stage in stages if stage.get("status") == "failed"]
            successes = [stage for stage in stages if stage.get("status") == "success"]
            if failures:
                run["status"] = "failed"
            elif stages and len(successes) == len(stages):
                run["status"] = "success"
            elif stages:
                run["status"] = "running"
            else:
                run["status"] = "idle"
            run["stage_count"] = len(stages)
            finalized.append(run)

        finalized.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
        return finalized[:limit]

    def snapshot(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "region": self.region,
            "services": [
                self.get_service(self.dashboard_service),
                self.get_service(self.brain_service),
            ],
            "jobs": self.list_jobs(),
            "render_job": self.get_job(self.render_job),
            "executions": self.list_job_executions(self.render_job),
            "recent_executions": self.list_recent_executions(),
            "outputs": self.list_outputs(),
            "factory_runs": self.list_factory_runs(),
        }
