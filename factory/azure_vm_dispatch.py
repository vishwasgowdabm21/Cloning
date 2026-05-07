#!/usr/bin/env python3
"""
Run shell commands on an Azure VM through `az vm run-command invoke`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Dispatch a shell command to an Azure VM.")
    parser.add_argument("--resource-group", required=True)
    parser.add_argument("--vm-name", required=True)
    parser.add_argument("--script", help="Inline shell script to execute on the VM.")
    parser.add_argument("--script-file", help="Path to a local shell script file to execute on the VM.")
    parser.add_argument("--json", action="store_true", help="Print raw JSON response.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.script and not args.script_file:
        raise SystemExit("Provide either --script or --script-file.")

    if args.script and args.script_file:
        raise SystemExit("Use either --script or --script-file, not both.")

    script = args.script
    if args.script_file:
        script = Path(args.script_file).expanduser().resolve().read_text(encoding="utf-8")

    command = [
        "az",
        "vm",
        "run-command",
        "invoke",
        "--resource-group",
        args.resource_group,
        "--name",
        args.vm_name,
        "--command-id",
        "RunShellScript",
        "--scripts",
        script or "",
        "-o",
        "json",
    ]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    payload = json.loads(result.stdout)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for item in payload.get("value", []):
            message = item.get("message", "").strip()
            if message:
                print(message)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
