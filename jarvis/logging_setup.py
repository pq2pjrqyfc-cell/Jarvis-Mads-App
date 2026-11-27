"""Struktureret logging (JSON-linjer) til fil + konsol. Hemmeligheder maskeres."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{20,}|(?i:api[_-]?key)\s*[=:]\s*\S+)")


def redact(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {"t": self.formatTime(record), "lvl": record.levelname, "src": record.name,
             "msg": redact(record.getMessage())},
            ensure_ascii=False,
        )


def setup_logging(data_dir: Path, level: int = logging.INFO) -> None:
    (data_dir / "logs").mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("jarvis")
    if root.handlers:
        return
    root.setLevel(level)
    fh = logging.FileHandler(data_dir / "logs" / "jarvis.log", encoding="utf-8")
    fh.setFormatter(JsonFormatter())
    ch = logging.StreamHandler()
    ch.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(fh)
    root.addHandler(ch)
