"""Smart home via Home Assistant REST API (Q16 punkt 8).

Aktiveres når HA_URL og HA_TOKEN er sat i miljøet. Læsning er grøn, styring er gul.
Home Assistant tilbyder også en officiel MCP-server; dette modul kan senere skiftes til MCP
uden at ændre Jarvis' kerne.
"""
from __future__ import annotations

import httpx

from ..config import Config
from .registry import Tool, ToolRegistry


def enabled() -> bool:
    return bool(Config.secret("HA_URL") and Config.secret("HA_TOKEN"))


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=Config.secret("HA_URL") or "", timeout=15,
                             headers={"Authorization": f"Bearer {Config.secret('HA_TOKEN')}"})


def register(reg: ToolRegistry) -> None:
    if not enabled():
        return

    async def states(a):
        async with _client() as c:
            r = await c.get("/api/states")
            r.raise_for_status()
            flt = (a.get("filter") or "").lower()
            return [{"id": s["entity_id"], "state": s["state"],
                     "name": s.get("attributes", {}).get("friendly_name")}
                    for s in r.json() if flt in s["entity_id"].lower()][:50]

    async def call(a):
        domain, service = a["service"].split(".", 1)
        async with _client() as c:
            r = await c.post(f"/api/services/{domain}/{service}", json={"entity_id": a["entity_id"], **a.get("data", {})})
            r.raise_for_status()
            return {"ok": True}

    reg.register(Tool("home_states", "List smart home-enheder og deres tilstand", "smart_home_read", states,
                      integration="home_assistant", params={"filter": "str?"}))
    reg.register(Tool("home_control", "Styr en smart home-enhed, fx light.turn_on", "smart_home_control", call,
                      integration="home_assistant", params={"service": "str", "entity_id": "str", "data": "dict?"}))
