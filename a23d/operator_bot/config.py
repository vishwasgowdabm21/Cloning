from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _parse_ids(value: str) -> List[int]:
    items: List[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        items.append(int(part))
    return items


@dataclass
class Settings:
    telegram_bot_token: str
    admin_user_ids: List[int]
    state_db_path: Path
    nvidia_api_key: str
    nvidia_nim_base_url: str
    nim_chat_model: str
    nvidia_image_endpoint: str
    nvidia_video_endpoint: str
    nvidia_image_model: str
    nvidia_video_model: str
    comfyui_image_url: str
    comfyui_video_url: str
    comfyui_api_key: str
    generation_backend: str
    max_parallel_jobs: int
    image_workflow_template: Path
    video_workflow_template: Path
    edit_workflow_template: Path
    op_commands: Dict[str, str]


def load_settings() -> Settings:
    _load_env_file(Path(".env"))
    op_commands = {
        "status": os.getenv("OP_CMD_STATUS", "").strip(),
        "update": os.getenv("OP_CMD_UPDATE", "").strip(),
        "restart_image": os.getenv("OP_CMD_RESTART_IMAGE", "").strip(),
        "restart_video": os.getenv("OP_CMD_RESTART_VIDEO", "").strip(),
        "pull_workflows": os.getenv("OP_CMD_PULL_WORKFLOWS", "").strip(),
    }
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        admin_user_ids=_parse_ids(os.getenv("ADMIN_USER_IDS", "")),
        state_db_path=Path(os.getenv("STATE_DB_PATH", "state/operator.db")),
        nvidia_api_key=os.getenv("NVIDIA_API_KEY", "").strip(),
        nvidia_nim_base_url=os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/"),
        nim_chat_model=os.getenv("NIM_CHAT_MODEL", "meta/llama-3.3-70b-instruct").strip(),
        nvidia_image_endpoint=os.getenv("NVIDIA_IMAGE_ENDPOINT", "").strip(),
        nvidia_video_endpoint=os.getenv("NVIDIA_VIDEO_ENDPOINT", "").strip(),
        nvidia_image_model=os.getenv("NVIDIA_IMAGE_MODEL", "briaai/bria-2.3").strip(),
        nvidia_video_model=os.getenv("NVIDIA_VIDEO_MODEL", "nvidia/cosmos-predict1-7b").strip(),
        comfyui_image_url=os.getenv("COMFYUI_IMAGE_URL", "").rstrip("/"),
        comfyui_video_url=os.getenv("COMFYUI_VIDEO_URL", "").rstrip("/"),
        comfyui_api_key=os.getenv("COMFYUI_API_KEY", "").strip(),
        generation_backend=os.getenv("GENERATION_BACKEND", "auto").strip().lower(),
        max_parallel_jobs=max(1, int(os.getenv("MAX_PARALLEL_JOBS", "4"))),
        image_workflow_template=Path(os.getenv("IMAGE_WORKFLOW_TEMPLATE", "workflows/image_workflow.json")),
        video_workflow_template=Path(os.getenv("VIDEO_WORKFLOW_TEMPLATE", "workflows/video_workflow.json")),
        edit_workflow_template=Path(os.getenv("EDIT_WORKFLOW_TEMPLATE", "workflows/edit_workflow.json")),
        op_commands=op_commands,
    )
