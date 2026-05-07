from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path
from typing import Any, Optional

from google.cloud import storage


def parse_gs_url(url: str) -> tuple[str, str]:
    if not url.startswith("gs://"):
        raise ValueError(f"Not a gs:// URL: {url}")
    bucket, _, path = url[5:].partition("/")
    if not bucket or not path:
        raise ValueError(f"Invalid gs:// URL: {url}")
    return bucket, path


class FactoryArtifactStore:
    def __init__(self, *, project_id: str, bucket_name: str) -> None:
        self.project_id = project_id
        self.bucket_name = bucket_name
        self.client = storage.Client(project=project_id)
        self.bucket = self.client.bucket(bucket_name)

    def _normalize_path(self, path: str) -> str:
        if path.startswith("gs://"):
            bucket, blob_path = parse_gs_url(path)
            if bucket != self.bucket_name:
                raise ValueError(f"Expected bucket {self.bucket_name}, got {bucket}")
            return blob_path
        return path.lstrip("/")

    def blob(self, path: str) -> storage.Blob:
        return self.bucket.blob(self._normalize_path(path))

    def exists(self, path: str) -> bool:
        return self.blob(path).exists()

    def gs_url(self, path: str) -> str:
        return f"gs://{self.bucket_name}/{self._normalize_path(path)}"

    def write_json(self, path: str, payload: Any) -> str:
        blob_path = self._normalize_path(path)
        self.bucket.blob(blob_path).upload_from_string(
            json.dumps(payload, indent=2, ensure_ascii=False),
            content_type="application/json",
        )
        return self.gs_url(blob_path)

    def write_text(self, path: str, text: str, content_type: str = "text/plain; charset=utf-8") -> str:
        blob_path = self._normalize_path(path)
        self.bucket.blob(blob_path).upload_from_string(text, content_type=content_type)
        return self.gs_url(blob_path)

    def upload_file(self, source: str | os.PathLike[str], target_path: str, content_type: Optional[str] = None) -> str:
        blob_path = self._normalize_path(target_path)
        guessed_type, _ = mimetypes.guess_type(str(source))
        self.bucket.blob(blob_path).upload_from_filename(
            str(source),
            content_type=content_type or guessed_type or "application/octet-stream",
        )
        return self.gs_url(blob_path)

    def upload_tree(
        self,
        source_dir: str | os.PathLike[str],
        target_prefix: str,
        *,
        include_suffixes: Optional[set[str]] = None,
    ) -> list[str]:
        root = Path(source_dir)
        prefix = self._normalize_path(target_prefix).rstrip("/")
        uploaded: list[str] = []
        if not root.exists():
            return uploaded

        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if include_suffixes and path.suffix.lower() not in include_suffixes:
                continue
            rel = path.relative_to(root).as_posix()
            uploaded.append(self.upload_file(path, f"{prefix}/{rel}"))
        return uploaded

    def read_text(self, path: str) -> str:
        return self.blob(path).download_as_text()

    def read_json(self, path: str) -> Any:
        return json.loads(self.read_text(path))

    def download_file(self, source_path: str, target_path: str | os.PathLike[str]) -> Path:
        target = Path(target_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.blob(source_path).download_to_filename(str(target))
        return target

    def list_paths(self, prefix: str, *, limit: Optional[int] = None) -> list[str]:
        normalized = self._normalize_path(prefix).rstrip("/") + "/"
        iterator = self.client.list_blobs(self.bucket_name, prefix=normalized)
        paths: list[str] = []
        for blob in iterator:
            paths.append(blob.name)
            if limit is not None and len(paths) >= limit:
                break
        return paths
