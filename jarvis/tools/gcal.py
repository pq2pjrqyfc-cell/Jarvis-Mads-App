"""Google Kalender med skriveadgang (Q16.7): opret, flyt og slet aftaler.

Forbindelsen laves én gang (gratis):
  1. Læg GOOGLE_CLIENT_ID og GOOGLE_CLIENT_SECRET i config/secrets.env (se docs/GUIDE_GOOGLE_KALENDER.md).
  2. Klik "Forbind Google Kalender" under System på PC'en, og godkend i Googles eget vindue.
Jarvis gemmer kun en "refresh token" i data/google_token.json (aldrig din adgangskode).

Læsning er grøn. Oprettelse og flytning er gule (kræver din godkendelse). Sletning er rød (PIN).
"""
from __future__ import annotations

import datetime as dt
import json
import secrets
import time
import urllib.parse
from pathlib import Path

import httpx

from ..config import Config
from .registry import Tool, ToolRegistry

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
SCOPE = "https://www.googleapis.com/auth/calendar.events"


class GoogleCalendar:
    def __init__(self, data_dir: Path) -> None:
        self.file = Path(data_dir) / "google_token.json"
        self._state: str | None = None
        self._access: tuple[str, float] | None = None

    @staticmethod
    def configured() -> bool:
        return bool(Config.secret("GOOGLE_CLIENT_ID") and Config.secret("GOOGLE_CLIENT_SECRET"))

    @property
    def connected(self) -> bool:
        return self.file.exists()

    def auth_url(self, redirect_uri: str) -> str:
        if not self.configured():
            raise RuntimeError("Mangler GOOGLE_CLIENT_ID og GOOGLE_CLIENT_SECRET i config/secrets.env")
        self._state = secrets.token_urlsafe(16)
        return AUTH + "?" + urllib.parse.urlencode({
            "client_id": Config.secret("GOOGLE_CLIENT_ID"), "redirect_uri": redirect_uri, "response_type": "code",
            "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": self._state})

    async def finish(self, code: str, state: str, redirect_uri: str) -> None:
        if not self._state or not secrets.compare_digest(state or "", self._state):
            raise PermissionError("Ugyldig state (prøv at forbinde igen)")
        self._state = None
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(TOKEN, data={"code": code, "client_id": Config.secret("GOOGLE_CLIENT_ID"),
                                          "client_secret": Config.secret("GOOGLE_CLIENT_SECRET"),
                                          "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
        d = r.json()
        if r.status_code != 200 or "refresh_token" not in d:
            raise RuntimeError(f"Google afviste: {d.get('error_description') or d.get('error')}")
        self.file.write_text(json.dumps({"refresh_token": d["refresh_token"]}), encoding="utf-8")
        self._access = (d["access_token"], time.time() + d.get("expires_in", 3000) - 60)

    def forget(self) -> None:
        self.file.unlink(missing_ok=True)
        self._access = None

    async def _token(self) -> str:
        if self._access and self._access[1] > time.time():
            return self._access[0]
        if not self.connected:
            raise RuntimeError("Google Kalender er ikke forbundet. Klik 'Forbind Google Kalender' under System.")
        rt = json.loads(self.file.read_text(encoding="utf-8"))["refresh_token"]
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(TOKEN, data={"refresh_token": rt, "client_id": Config.secret("GOOGLE_CLIENT_ID"),
                                          "client_secret": Config.secret("GOOGLE_CLIENT_SECRET"),
                                          "grant_type": "refresh_token"})
        d = r.json()
        if r.status_code != 200:
            raise RuntimeError(f"Google-adgang udløbet: {d.get('error')}. Forbind igen under System.")
        self._access = (d["access_token"], time.time() + d.get("expires_in", 3000) - 60)
        return self._access[0]

    async def _req(self, method: str, url: str, **kw) -> dict:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.request(method, url, headers={"Authorization": f"Bearer {await self._token()}"}, **kw)
        if r.status_code >= 300:
            raise RuntimeError(f"Google Kalender svarede {r.status_code}: {r.text[:200]}")
        return r.json() if r.content else {}

    @staticmethod
    def _when(s: str) -> dict:
        s = (s or "").strip()
        if len(s) == 10:  # heldagsaftale ÅÅÅÅ-MM-DD
            dt.date.fromisoformat(s)
            return {"date": s}
        t = dt.datetime.fromisoformat(s.replace(" ", "T"))
        if t.tzinfo is None:
            t = t.astimezone()
        return {"dateTime": t.isoformat()}

    async def list(self, days: int = 7) -> list[dict]:
        now = dt.datetime.now(dt.timezone.utc)
        d = await self._req("GET", API, params={"timeMin": now.isoformat(), "timeMax": (now + dt.timedelta(days=days)).isoformat(),
                                                "singleEvents": "true", "orderBy": "startTime", "maxResults": 50})
        return [{"id": e["id"], "title": e.get("summary", ""), "start": e["start"].get("dateTime", e["start"].get("date")),
                 "end": e["end"].get("dateTime", e["end"].get("date")), "location": e.get("location", "")}
                for e in d.get("items", [])]

    async def create(self, title: str, start: str, end: str | None = None, location: str = "", notes: str = "") -> dict:
        st = self._when(start)
        en = self._when(end) if end else (
            {"date": (dt.date.fromisoformat(start[:10]) + dt.timedelta(days=1)).isoformat()} if "date" in st else
            {"dateTime": (dt.datetime.fromisoformat(st["dateTime"]) + dt.timedelta(hours=1)).isoformat()})
        e = await self._req("POST", API, json={"summary": title[:200], "start": st, "end": en,
                                               "location": location[:200], "description": notes[:2000]})
        return {"ok": True, "id": e.get("id"), "title": title, "start": st, "link": e.get("htmlLink")}

    async def move(self, event_id: str, start: str, end: str | None = None) -> dict:
        body = {"start": self._when(start)}
        if end:
            body["end"] = self._when(end)
        else:
            old = await self._req("GET", f"{API}/{urllib.parse.quote(event_id)}")
            if "dateTime" in old.get("start", {}) and "dateTime" in body["start"]:
                dur = dt.datetime.fromisoformat(old["end"]["dateTime"]) - dt.datetime.fromisoformat(old["start"]["dateTime"])
                body["end"] = {"dateTime": (dt.datetime.fromisoformat(body["start"]["dateTime"]) + dur).isoformat()}
        await self._req("PATCH", f"{API}/{urllib.parse.quote(event_id)}", json=body)
        return {"ok": True, "id": event_id, "start": body["start"]}

    async def delete(self, event_id: str) -> dict:
        await self._req("DELETE", f"{API}/{urllib.parse.quote(event_id)}")
        return {"ok": True, "deleted": event_id}


def register(reg: ToolRegistry, g: GoogleCalendar) -> None:
    async def lst(a):
        return await g.list(int(a.get("days") or 7))

    async def create(a):
        return await g.create(a.get("title", ""), a.get("start", ""), a.get("end"), a.get("location", ""), a.get("notes", ""))

    async def move(a):
        return await g.move(a.get("id", ""), a.get("start", ""), a.get("end"))

    async def delete(a):
        return await g.delete(a.get("id", ""))

    reg.register(Tool("gcal_list", "Vis aftaler i Google Kalender (med id, så de kan flyttes)", "calendar_read", lst,
                      integration="google_calendar", params={"days": "int?"}))
    reg.register(Tool("gcal_create", "Opret en aftale i Google Kalender. start/end som 'ÅÅÅÅ-MM-DD TT:MM' eller "
                      "'ÅÅÅÅ-MM-DD' (heldag)", "calendar_change", create, integration="google_calendar",
                      params={"title": "str", "start": "str", "end": "str?", "location": "str?", "notes": "str?"}))
    reg.register(Tool("gcal_move", "Flyt en aftale i Google Kalender (id fra gcal_list)", "calendar_change", move,
                      integration="google_calendar", params={"id": "str", "start": "str", "end": "str?"}))
    reg.register(Tool("gcal_delete", "Slet en aftale i Google Kalender (kræver PIN)", "delete_important", delete,
                      integration="google_calendar", params={"id": "str"}, reversible=False))
