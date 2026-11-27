"""Påmindelser, morgenbriefing og daglig backup (Q7, Q11, Q12, Q18).

Kører som en let baggrundsløkke i Jarvis-serveren (tjekker hvert 20. sekund).
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import re
import threading
import uuid
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .notify import Notifier, Settings

log = logging.getLogger("jarvis.scheduler")
BACKUP_KEEP = 14
_UNITS = {"sekund": 1, "second": 1, "minut": 60, "minute": 60, "min": 60, "time": 3600, "timer": 3600, "hour": 3600,
          "dag": 86400, "dage": 86400, "day": 86400}
_DAYS = {"i morgen": 1, "imorgen": 1, "tomorrow": 1, "i overmorgen": 2}


def parse_when(when: str, now: dt.datetime | None = None) -> dt.datetime:
    """Forstår fx '2026-11-28 18:00', '18:00', 'kl 7.30', 'i morgen kl 8', 'om 10 minutter', 'in 2 hours'."""
    now = now or dt.datetime.now()
    w = (when or "").strip().lower().replace("kl.", "kl")
    if not w:
        raise ValueError("Angiv et tidspunkt")
    m = re.search(r"(?:om|in)\s+(\d+(?:[.,]\d+)?)\s*([a-zæøå]+)", w)
    if m:
        n = float(m.group(1).replace(",", "."))
        unit = next((v for k, v in _UNITS.items() if m.group(2).startswith(k)), None)
        if unit is None:
            raise ValueError(f"Ukendt tidsenhed: {m.group(2)}")
        return now + dt.timedelta(seconds=n * unit)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return dt.datetime.strptime(w, fmt)
        except ValueError:
            pass
    days = next((v for k, v in _DAYS.items() if k in w), 0)
    m = re.search(r"(\d{1,2})(?:[:.](\d{2}))?", w)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if not (0 <= h < 24 and 0 <= mi < 60):
            raise ValueError("Ugyldigt klokkeslæt")
        t = (now + dt.timedelta(days=days)).replace(hour=h, minute=mi, second=0, microsecond=0)
        if t <= now and not days:
            t += dt.timedelta(days=1)
        return t
    raise ValueError(f"Forstod ikke tidspunktet '{when}'. Brug fx '18:30', 'i morgen kl 8' eller 'om 20 minutter'.")


class Reminders:
    def __init__(self, data_dir: Path) -> None:
        self.file = Path(data_dir) / "reminders.json"
        self._lock = threading.Lock()

    def _load(self) -> list[dict]:
        try:
            return json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else []
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, items: list[dict]) -> None:
        self.file.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")

    def add(self, when: str, text: str) -> dict:
        if not (text or "").strip():
            raise ValueError("Hvad skal jeg minde dig om?")
        at = parse_when(when)
        r = {"id": uuid.uuid4().hex[:8], "at": at.strftime("%Y-%m-%d %H:%M"), "text": text.strip()[:500], "done": False}
        with self._lock:
            self._save(self._load() + [r])
        return r

    def upcoming(self) -> list[dict]:
        return sorted([r for r in self._load() if not r["done"]], key=lambda r: r["at"])

    def cancel(self, rid: str) -> bool:
        with self._lock:
            items = self._load()
            keep = [r for r in items if r["id"] != rid]
            self._save(keep)
        return len(keep) != len(items)

    def due(self, now: dt.datetime | None = None) -> list[dict]:
        now = now or dt.datetime.now()
        stamp = now.strftime("%Y-%m-%d %H:%M")
        with self._lock:
            items = self._load()
            hits = [r for r in items if not r["done"] and r["at"] <= stamp]
            for r in hits:
                r["done"] = True
            if hits:
                cutoff = (now - dt.timedelta(days=30)).strftime("%Y-%m-%d")
                self._save([r for r in items if not r["done"] or r["at"] >= cutoff])
        return hits


def make_backup(data_dir: Path, keep: int = BACKUP_KEEP) -> Path:
    """Zip hukommelse og indstillinger til data/backups/jarvis-ÅÅÅÅ-MM-DD-TTMM.zip (de seneste 14 gemmes)."""
    data_dir = Path(data_dir)
    bdir = data_dir / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    target = bdir / f"jarvis-{dt.datetime.now():%Y-%m-%d-%H%M}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in data_dir.rglob("*"):
            rel = p.relative_to(data_dir)
            if p.is_dir() or rel.parts[0] in ("backups", "logs") or p.suffix == ".log":
                continue
            z.write(p, rel.as_posix())
    for old in sorted(bdir.glob("jarvis-*.zip"))[:-keep]:
        old.unlink()
    return target


def list_backups(data_dir: Path) -> list[dict]:
    bdir = Path(data_dir) / "backups"
    return [{"name": p.name, "size_kb": round(p.stat().st_size / 1024)} for p in sorted(bdir.glob("jarvis-*.zip"), reverse=True)] \
        if bdir.exists() else []


def _plus_hours(hhmm: str, h: int) -> str:
    hh, mm = (int(x) for x in hhmm.split(":"))
    return f"{min(23, hh + h):02d}:{mm:02d}" if hh + h < 24 else "23:59"


class Scheduler:
    def __init__(self, data_dir: Path, reminders: Reminders, notifier: "Notifier", settings: "Settings",
                 briefing=None) -> None:
        self.data_dir, self.reminders, self.notifier, self.settings = Path(data_dir), reminders, notifier, settings
        self.briefing = briefing          # funktion der returnerer briefingtekst
        self.state_file = self.data_dir / "scheduler.json"
        self._task: asyncio.Task | None = None

    def _state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8")) if self.state_file.exists() else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def _set_state(self, **kw) -> None:
        s = self._state()
        s.update(kw)
        self.state_file.write_text(json.dumps(s), encoding="utf-8")

    def tick(self, now: dt.datetime | None = None) -> None:
        now = now or dt.datetime.now()
        for r in self.reminders.due(now):
            self.notifier.notify(f"Påmindelse: {r['text']}", priority="important", level="info", reminder=r["id"])
        today = now.strftime("%Y-%m-%d")
        st = self._state()
        if st.get("backup") != today:
            try:
                make_backup(self.data_dir)
                self._set_state(backup=today)
            except Exception:
                log.exception("Backup fejlede")
                self.notifier.notify("Den daglige backup fejlede. Se logfilen.", priority="important", level="warning")
        bt = self.settings.get("briefing_time")
        if self.settings.get("briefing") and bt and self.briefing and st.get("briefing") != today \
                and bt <= now.strftime("%H:%M") <= _plus_hours(bt, 3):
            self._set_state(briefing=today)
            try:
                self.notifier.notify(self.briefing(), priority="important", level="info", briefing=today)
            except Exception:
                log.exception("Briefing fejlede")

    async def _loop(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:
                log.exception("Scheduler-fejl")
            await asyncio.sleep(20)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_event_loop().create_task(self._loop())
