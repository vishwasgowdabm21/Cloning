#!/usr/bin/env python3
"""
Render a preview in parallel frame shards and stitch them back together.
"""

from __future__ import annotations

import argparse
import concurrent.futures as futures
import subprocess
import tempfile
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
ENTRY = "src/index.ts"
COMPOSITION = "EpsteinPsychologyVideo"
DEFAULT_OUTPUT = PROJECT_DIR / "out" / "preview_1min_fast.mp4"


def _run_chunk(command: list[str], log_path: Path) -> None:
    result = subprocess.run(command, cwd=PROJECT_DIR, capture_output=True, text=True)
    log_path.write_text(result.stdout + "\n" + result.stderr, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"Chunk render failed: {log_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render a preview in parallel chunks and concatenate the result.")
    parser.add_argument("--start-frame", type=int, default=0)
    parser.add_argument("--end-frame", type=int, default=1799)
    parser.add_argument("--chunk-size", type=int, default=450)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--chunk-concurrency", type=int, default=1)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    frame_ranges: list[tuple[int, int]] = []
    current = max(args.start_frame, 0)
    end_frame = max(args.end_frame, current)
    chunk_size = max(args.chunk_size, 30)
    while current <= end_frame:
        chunk_end = min(current + chunk_size - 1, end_frame)
        frame_ranges.append((current, chunk_end))
        current = chunk_end + 1

    chunk_dir = output_path.parent / "preview_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    for item in chunk_dir.iterdir():
        if item.is_file():
            item.unlink()

    chunk_outputs: list[Path] = []
    with futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        future_map = {}
        for index, (start, end) in enumerate(frame_ranges, start=1):
            chunk_output = chunk_dir / f"chunk_{index:02d}_{start}_{end}.mp4"
            chunk_log = chunk_dir / f"chunk_{index:02d}.log"
            command = [
                "npx",
                "remotion",
                "render",
                ENTRY,
                COMPOSITION,
                str(chunk_output),
                f"--frames={start}-{end}",
                f"--concurrency={max(args.chunk_concurrency, 1)}",
            ]
            future = executor.submit(_run_chunk, command, chunk_log)
            future_map[future] = chunk_output
            chunk_outputs.append(chunk_output)

        for future in futures.as_completed(future_map):
            future.result()

    concat_file = chunk_dir / "concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{chunk_output.name}'" for chunk_output in chunk_outputs) + "\n",
        encoding="utf-8",
    )

    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-c",
            "copy",
            str(output_path),
        ],
        check=True,
        cwd=chunk_dir,
    )
    print(f"[fast-preview] Wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
