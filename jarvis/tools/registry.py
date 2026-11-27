"""Værktøjsregister (Q14/Q16). Alle værktøjer kaldes gennem sikkerhedslaget."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

Handler = Callable[[dict[str, Any]], Awaitable[Any]]


@dataclass
class Tool:
    name: str
    description: str
    category: str              # bruges af policy-motoren til risikovurdering
    handler: Handler
    integration: str = "core"
    params: dict[str, str] = field(default_factory=dict)
    reversible: bool = True


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self.tainted = False
        self.no_auto = False  # sand når Mads har bedt om "kun forslag" i denne tur  # sand når indhold udefra er læst i den aktuelle tur (se assistant.run_tool)

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def describe(self) -> str:
        return "\n".join(
            f"- {t.name}({', '.join(f'{k}: {v}' for k, v in t.params.items())}): {t.description}"
            for t in self._tools.values())
