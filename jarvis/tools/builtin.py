"""Indbyggede værktøjer: hukommelse, tid, status."""
from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from .registry import Tool, ToolRegistry

if TYPE_CHECKING:
    from ..memory.store import MemoryStore


def register_builtin(reg: ToolRegistry, memory: "MemoryStore") -> None:
    async def remember(a):
        e = memory.remember(a["text"], a.get("section", "Historical Memory"), a.get("tags"))
        return {"id": e.id, "section": e.section}

    async def search(a):
        return [{"id": e.id, "section": e.section, "text": e.text} for _, e in memory.search(a["query"], 8)]

    async def forget(a):
        return {"forgotten": memory.forget(a["id"])}

    async def now(_a):
        return dt.datetime.now().strftime("%A %d. %B %Y kl. %H:%M")

    reg.register(Tool("memory_remember", "Gem en vigtig oplysning i hukommelsen", "memory_write", remember,
                      params={"text": "str", "section": "str?", "tags": "list?"}))
    reg.register(Tool("memory_search", "Søg i hukommelsen", "memory_read", search, params={"query": "str"}))
    reg.register(Tool("memory_forget", "Glem et punkt i hukommelsen", "memory_forget", forget, params={"id": "str"}))
    reg.register(Tool("current_time", "Aktuel dato og tid", "status", now))
