"""Notifikationer, statusniveau og indstillinger (Q10, Q11, Q12).

Statusniveau:
  stille     -> kun vigtige ting (påmindelser, fejl, godkendelser, færdige store opgaver)
  normal     -> + færdige opgaver og nyttige fund
  detaljeret -> + løbende fremskridt
Alle notifikationer gemmes (de seneste 200), så du kan se dem på enhver enhed bagefter.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..events import EventBus

LEVELS = ("stille", "normal", "detaljeret")
PRIORITY = {"important": 0, "normal": 1, "detail": 2}
DEFAULT_SETTINGS: dict[str, Any] = {"status_level": "normal", "briefing_time": "08:00", "briefing": True,
                                   "daily_budget_usd": 0.6, "voice_id_strict": False, "voice_id_threshold": 0.75,
                                   "wake_word": True, "selfdev_auto": True, "migrated": []}


class Settings:
    def __init__(self, data_dir: Path) -> None:
        self.file = Path(data_dir) / "settings.json"
        self._lock = threading.Lock()
        self.data = dict(DEFAULT_SETTINGS)
        if self.file.exists():
            try:
                self.data.update(json.loads(self.file.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                pass

    def get(self, key: str) -> Any:
        return self.data.get(key, DEFAULT_SETTINGS.get(key))

    def update(self, **kw: Any) -> dict:
        if "status_level" in kw and kw["status_level"] not in LEVELS:
            raise ValueError(f"Statusniveau skal være en af: {', '.join(LEVELS)}")
        if "briefing_time" in kw and kw["briefing_time"]:
            h, m = str(kw["briefing_time"]).split(":")
            if not (0 <= int(h) < 24 and 0 <= int(m) < 60):
                raise ValueError("Tid skal være TT:MM")
            kw["briefing_time"] = f"{int(h):02d}:{int(m):02d}"
        if kw.get("daily_budget_usd") is not None:
            v = float(kw["daily_budget_usd"])
            if not 0 <= v <= 20:
                raise ValueError("Dagsbudget skal være mellem 0 og 20 dollars")
            kw["daily_budget_usd"] = round(v, 2)
        with self._lock:
            self.data.update({k: v for k, v in kw.items() if k in DEFAULT_SETTINGS})
            self.file.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        return dict(self.data)


class Notifier:
    def __init__(self, data_dir: Path, bus: EventBus, settings: Settings) -> None:
        self.file = Path(data_dir) / "notifications.json"
        self.bus, self.settings = bus, settings
        self._lock = threading.Lock()
        self.push = None  # PushManager, sættes af factory

    def _load(self) -> list[dict]:
        try:
            return json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else []
        except (json.JSONDecodeError, OSError):
            return []

    def notify(self, text: str, priority: str = "normal", level: str = "info", **extra: Any) -> dict | None:
        """Gem og send en notifikation, hvis statusniveauet tillader det."""
        lvl = self.settings.get("status_level")
        allowed = {"stille": 0, "normal": 1, "detaljeret": 2}.get(lvl, 1)
        if PRIORITY.get(priority, 1) > allowed:
            return None
        n = {"id": uuid.uuid4().hex[:8], "ts": time.time(), "text": text, "priority": priority,
             "level": level, "read": False, **extra}
        with self._lock:
            items = (self._load() + [n])[-200:]
            self.file.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        self.bus.publish("notification", text=text, level=level, priority=priority, id=n["id"])
        if self.push is not None and self.push.subs():  # Q12: også til låst telefon
            try:
                import asyncio
                asyncio.get_running_loop().create_task(
                    self.push.send("Jarvis", text, urgent=priority == "important"))
            except RuntimeError:
                pass  # ingen kørende event loop (fx i tests)
        return n

    def recent(self, n: int = 30) -> list[dict]:
        return list(reversed(self._load()[-n:]))

    def mark_read(self) -> int:
        with self._lock:
            items = self._load()
            for i in items:
                i["read"] = True
            self.file.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        return len(items)

    def unread(self) -> list[dict]:
        return [i for i in self._load() if not i.get("read")]
