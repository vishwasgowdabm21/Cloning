"""
Base class for all research agents.
Defines the interface and shared lifecycle methods.
"""

import asyncio
from abc import ABC, abstractmethod
from utils.logger import agent_log
from utils.storage import ResultStore


class BaseAgent(ABC):
    """Abstract base class for research agents."""

    name: str = "base"

    def __init__(self, config: dict, store: ResultStore):
        self.config = config
        self.store = store
        self.topic = config.get("topic", "")
        self._running = False

    @abstractmethod
    async def run(self) -> int:
        """
        Execute the agent's research task.
        Returns: number of items collected.
        """
        ...

    async def start(self) -> int:
        """Lifecycle wrapper around run()."""
        agent_log(self.name, f"Starting — topic: '{self.topic}'", "start")
        self._running = True
        try:
            count = await self.run()
            agent_log(self.name, f"Finished — collected {count} items", "done")
            return count
        except Exception as e:
            agent_log(self.name, f"Failed: {e}", "error")
            import traceback
            traceback.print_exc()
            return 0
        finally:
            self._running = False

    def save(self, item: dict):
        """Convenience method to add a result to the store."""
        self.store.add(self.name, item)

    def save_many(self, items: list[dict]):
        """Convenience method to add multiple results."""
        self.store.add_many(self.name, items)
