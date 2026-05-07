"""
Shared storage utilities — thread-safe result store for agents.
All agents write their results here; the Analyst reads from here.
"""
from __future__ import annotations

import os
import json
import threading
from datetime import datetime


class ResultStore:
    """Thread-safe store for agent results with disk persistence."""

    def __init__(self, output_dir: str, topic: str):
        self.topic = topic
        self.base_dir = os.path.join(output_dir, self._sanitize(topic))
        os.makedirs(self.base_dir, exist_ok=True)
        self._lock = threading.Lock()
        self._results: dict[str, list] = {}

    @staticmethod
    def _sanitize(name: str) -> str:
        safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in name)
        return safe.strip()[:100]

    def add(self, agent_name: str, item: dict):
        """Add a single result item from an agent."""
        with self._lock:
            if agent_name not in self._results:
                self._results[agent_name] = []
            item["_timestamp"] = datetime.now().isoformat()
            item["_agent"] = agent_name
            self._results[agent_name].append(item)

    def add_many(self, agent_name: str, items: list[dict]):
        """Add multiple results from an agent."""
        for item in items:
            self.add(agent_name, item)

    def get(self, agent_name: str) -> list[dict]:
        """Get all results for a specific agent."""
        with self._lock:
            return list(self._results.get(agent_name, []))

    def get_all(self) -> dict[str, list]:
        """Get all results from all agents."""
        with self._lock:
            return {k: list(v) for k, v in self._results.items()}

    def get_all_flat(self) -> list[dict]:
        """Get all results as a flat list."""
        with self._lock:
            flat = []
            for items in self._results.values():
                flat.extend(items)
            return flat

    def agent_dir(self, agent_name: str) -> str:
        """Get the output directory for a specific agent."""
        d = os.path.join(self.base_dir, agent_name)
        os.makedirs(d, exist_ok=True)
        return d

    def save_to_disk(self):
        """Persist all results to disk as JSON files per agent."""
        with self._lock:
            for agent_name, items in self._results.items():
                agent_dir = os.path.join(self.base_dir, agent_name)
                os.makedirs(agent_dir, exist_ok=True)
                filepath = os.path.join(agent_dir, "results.json")
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(items, f, indent=2, ensure_ascii=False, default=str)

            # Also save a combined manifest
            manifest = {
                "topic": self.topic,
                "saved_at": datetime.now().isoformat(),
                "agents": {
                    name: len(items)
                    for name, items in self._results.items()
                },
                "total_items": sum(len(v) for v in self._results.values()),
            }
            with open(os.path.join(self.base_dir, "manifest.json"), "w") as f:
                json.dump(manifest, f, indent=2)

    def summary(self) -> str:
        """Get a text summary of stored results."""
        with self._lock:
            lines = [f"Research Topic: {self.topic}", ""]
            for agent_name, items in self._results.items():
                lines.append(f"  {agent_name}: {len(items)} items")
            lines.append(f"\n  Total: {sum(len(v) for v in self._results.values())} items")
            return "\n".join(lines)
