"""Philips Hue direkte via Hue Bridge på det lokale netværk (uden Home Assistant).

Parring: brugeren trykker på den runde knap på broen, og Jarvis henter et
lokalt brugernavn (gemmes i data/hue.json, som aldrig kommer på GitHub).
Lys er lav risiko og kan altid ændres tilbage, så tænd/sluk/farve er "grøn".
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from pathlib import Path
from typing import Any

import httpx

from .registry import Tool, ToolRegistry

DISCOVERY_URL = "https://discovery.meethue.com/"

# Danske (og engelske) farvenavne -> RGB
COLORS: dict[str, tuple[int, int, int]] = {
    "rød": (255, 0, 0), "red": (255, 0, 0), "orange": (255, 120, 0), "gul": (255, 210, 0),
    "yellow": (255, 210, 0), "grøn": (0, 255, 0), "green": (0, 255, 0), "turkis": (0, 220, 200),
    "cyan": (0, 255, 255), "blå": (0, 60, 255), "blue": (0, 60, 255), "lilla": (140, 0, 255),
    "purple": (140, 0, 255), "violet": (140, 0, 255), "pink": (255, 60, 170), "lyserød": (255, 120, 180),
    "magenta": (255, 0, 255),
}
# Hvide toner -> farvetemperatur i mired (153 = kold, 500 = meget varm)
WHITES: dict[str, int] = {
    "hvid": 300, "white": 300, "neutral": 300, "varm": 420, "varm hvid": 420, "warm": 420,
    "hyggelig": 454, "kold": 200, "kold hvid": 200, "cool": 200, "dagslys": 180, "daylight": 180,
}
ALL_WORDS = {"alle", "alt", "all", "hele huset", "huset", "overalt", "everything"}


def rgb_to_xy(r: int, g: int, b: int) -> list[float]:
    def lin(c: float) -> float:
        c /= 255
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r_, g_, b_ = lin(r), lin(g), lin(b)
    x = r_ * 0.664511 + g_ * 0.154324 + b_ * 0.162028
    y = r_ * 0.283881 + g_ * 0.668433 + b_ * 0.047685
    z = r_ * 0.000088 + g_ * 0.072310 + b_ * 0.986039
    s = x + y + z
    return [0.3227, 0.329] if s == 0 else [round(x / s, 4), round(y / s, 4)]


def color_state(color: str) -> dict[str, Any]:
    c = color.strip().lower()
    if c in WHITES:
        return {"ct": WHITES[c]}
    if c in COLORS:
        return {"xy": rgb_to_xy(*COLORS[c])}
    if c.startswith("#") and len(c) == 7:
        try:
            return {"xy": rgb_to_xy(int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))}
        except ValueError:
            pass
    raise ValueError(f"Ukendt farve: {color}. Kendte: {', '.join(sorted(set(COLORS) | set(WHITES)))}")


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("-", " ").split())


def _match(name: str, items: dict[str, dict]) -> str | None:
    """Find id for et navn: præcis match først, ellers delvist match."""
    n = _norm(name)
    for i, v in items.items():
        if _norm(v.get("name", "")) == n:
            return i
    for i, v in items.items():
        vn = _norm(v.get("name", ""))
        if vn and (n in vn or vn in n):
            return i
    return None


class HueBridge:
    def __init__(self, data_dir: Path, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.file = Path(data_dir) / "hue.json"
        self.transport = transport
        cfg = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        self.ip: str | None = cfg.get("ip")
        self.username: str | None = cfg.get("username")

    # ---------- forbindelse ----------
    @property
    def paired(self) -> bool:
        return bool(self.ip and self.username)

    def _client(self, base: str, timeout: float = 6) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=base, timeout=timeout, transport=self.transport)

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({"ip": self.ip, "username": self.username}), encoding="utf-8")

    def forget(self) -> None:
        self.ip = self.username = None
        if self.file.exists():
            self.file.unlink()

    async def _is_bridge(self, ip: str, timeout: float = 1.2) -> bool:
        try:
            async with self._client(f"http://{ip}", timeout) as c:
                r = await c.get("/api/config")
                return r.status_code == 200 and "bridgeid" in r.json()
        except Exception:
            return False

    async def discover(self) -> list[str]:
        """Find broer: først Philips' egen opslagstjeneste, ellers en scanning af det lokale netværk."""
        found: list[str] = []
        try:
            async with httpx.AsyncClient(timeout=6, transport=self.transport) as c:
                r = await c.get(DISCOVERY_URL)
                found = [b["internalipaddress"] for b in r.json() if b.get("internalipaddress")]
        except Exception:
            found = []
        if found:
            return found
        net = _local_subnet()
        if not net:
            return []
        hosts = [str(h) for h in net.hosts()]
        sem = asyncio.Semaphore(64)

        async def probe(h: str) -> str | None:
            async with sem:
                return h if await self._is_bridge(h, 0.8) else None

        return [h for h in await asyncio.gather(*(probe(h) for h in hosts)) if h]

    async def pair(self, ip: str | None = None) -> dict[str, Any]:
        """Ét parringsforsøg. Returnerer {'ok': True} eller {'ok': False, 'reason': ...}."""
        ips = [ip] if ip else ([self.ip] if self.ip else await self.discover())
        if not ips:
            return {"ok": False, "reason": "no_bridge",
                    "message": "Jeg kunne ikke finde en Hue Bridge på netværket."}
        last = {"ok": False, "reason": "button", "message": "Tryk på den runde knap på Hue Bridge og prøv igen."}
        for addr in ips:
            try:
                async with self._client(f"http://{addr}") as c:
                    r = await c.post("/api", json={"devicetype": "jarvis#pc"})
                    data = r.json()
            except Exception:
                last = {"ok": False, "reason": "unreachable", "message": f"Kunne ikke nå broen på {addr}."}
                continue
            item = data[0] if isinstance(data, list) and data else {}
            if "success" in item:
                self.ip, self.username = addr, item["success"]["username"]
                self.save()
                return {"ok": True, "ip": addr}
            if item.get("error", {}).get("type") != 101:
                last = {"ok": False, "reason": "error", "message": item.get("error", {}).get("description", "Ukendt fejl")}
        return last

    # ---------- API ----------
    async def _get(self, path: str) -> dict:
        if not self.paired:
            raise RuntimeError("Hue er ikke forbundet. Gå til System og klik 'Forbind Hue'.")
        async with self._client(f"http://{self.ip}") as c:
            r = await c.get(f"/api/{self.username}/{path}")
            r.raise_for_status()
            data = r.json()
        if isinstance(data, list) and data and "error" in data[0]:
            raise RuntimeError(data[0]["error"].get("description", "Hue-fejl"))
        return data

    async def _put(self, path: str, body: dict) -> list:
        if not self.paired:
            raise RuntimeError("Hue er ikke forbundet. Gå til System og klik 'Forbind Hue'.")
        async with self._client(f"http://{self.ip}") as c:
            r = await c.put(f"/api/{self.username}/{path}", json=body)
            r.raise_for_status()
            data = r.json()
        errs = [d["error"].get("description") for d in data if isinstance(d, dict) and "error" in d]
        if errs and len(errs) == len(data):
            raise RuntimeError("; ".join(e for e in errs if e))
        return data

    async def overview(self) -> dict[str, Any]:
        lights, groups, scenes = await asyncio.gather(self._get("lights"), self._get("groups"), self._get("scenes"))
        rooms = []
        for g in groups.values():
            if g.get("type") not in ("Room", "Zone"):
                continue
            rooms.append({"name": g["name"], "type": "rum" if g["type"] == "Room" else "zone",
                          "on": g.get("state", {}).get("any_on", False),
                          "lights": [lights[i]["name"] for i in g.get("lights", []) if i in lights]})
        return {
            "rooms": rooms,
            "lights": [{"name": l["name"], "on": l["state"].get("on"), "reachable": l["state"].get("reachable", True),
                        "brightness": round(l["state"].get("bri", 0) / 254 * 100)} for l in lights.values()],
            "scenes": sorted({s["name"] for s in scenes.values()}),
        }

    async def set(self, target: str, on: bool | None = None, brightness: int | None = None,
                  color: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if brightness is not None:
            b = max(0, min(100, int(brightness)))
            if b == 0:
                body["on"] = False
            else:
                body["bri"] = max(1, round(b / 100 * 254))
                body["on"] = True
        if color:
            body.update(color_state(color))
            body.setdefault("on", True)
        if on is not None and "on" not in body:
            body["on"] = bool(on)
        if not body:
            raise ValueError("Angiv mindst én af: on, brightness, color")
        t = (target or "alle").strip()
        if _norm(t) in ALL_WORDS:
            await self._put("groups/0/action", body)
            return {"ok": True, "target": "alle lys", "set": body}
        groups = {i: g for i, g in (await self._get("groups")).items() if g.get("type") in ("Room", "Zone")}
        gid = _match(t, groups)
        if gid:
            await self._put(f"groups/{gid}/action", body)
            return {"ok": True, "target": groups[gid]["name"], "set": body}
        lights = await self._get("lights")
        lid = _match(t, lights)
        if lid:
            await self._put(f"lights/{lid}/state", body)
            return {"ok": True, "target": lights[lid]["name"], "set": body}
        return {"ok": False, "error": f"Fandt ingen rum eller lampe der hedder '{target}'.",
                "rooms": [g["name"] for g in groups.values()], "lights": [l["name"] for l in lights.values()]}

    async def scene(self, scene: str, room: str | None = None) -> dict[str, Any]:
        scenes, groups = await asyncio.gather(self._get("scenes"), self._get("groups"))
        rooms = {i: g for i, g in groups.items() if g.get("type") in ("Room", "Zone")}
        gid = _match(room, rooms) if room else None
        cands = {i: s for i, s in scenes.items() if not gid or s.get("group") == gid}
        sid = _match(scene, cands)
        if not sid:
            return {"ok": False, "error": f"Fandt ingen scene der hedder '{scene}'.",
                    "scenes": sorted({s['name'] for s in cands.values()})}
        group = scenes[sid].get("group") or "0"
        await self._put(f"groups/{group}/action", {"scene": sid})
        return {"ok": True, "scene": scenes[sid]["name"], "room": rooms.get(group, {}).get("name", "alle")}


def _local_subnet() -> ipaddress.IPv4Network | None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 80))  # sender intet; finder bare den lokale adresse
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        return None
    net = ipaddress.ip_network(f"{ip}/24", strict=False)
    return net if net.is_private else None


def _bool(v: Any) -> bool | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "1", "on", "ja", "tænd", "yes")


def register(reg: ToolRegistry, hue: HueBridge) -> None:
    async def status(a):
        return await hue.overview()

    async def light(a):
        bri = a.get("brightness")
        return await hue.set(a.get("target") or "alle", _bool(a.get("on")),
                             int(bri) if bri not in (None, "") else None, a.get("color") or None)

    async def scene(a):
        return await hue.scene(a["scene"], a.get("room") or None)

    reg.register(Tool("hue_status", "Vis Philips Hue: rum, lamper (tændt/slukket) og scener", "smart_home_read",
                      status, integration="hue"))
    reg.register(Tool("hue_light",
                      "Styr Philips Hue-lys. target = rum, lampe eller 'alle'. on = true/false, "
                      "brightness = 0-100, color = fx rød, blå, grøn, varm hvid, kold hvid eller #RRGGBB",
                      "lights", light, integration="hue",
                      params={"target": "str", "on": "bool?", "brightness": "int?", "color": "str?"}))
    reg.register(Tool("hue_scene", "Aktivér en Philips Hue-scene, evt. i et bestemt rum", "lights", scene,
                      integration="hue", params={"scene": "str", "room": "str?"}))
