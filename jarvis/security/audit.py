"""Audit-log med hash-kæde: hver linje indeholder hash af forrige linje, så manipulation opdages."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from ..logging_setup import redact


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._last = self._read_last_hash()

    def _read_last_hash(self) -> str:
        if not self.path.exists():
            return "0" * 64
        last = "0" * 64
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = json.loads(line)["hash"]
        return last

    def record(self, event: str, **data: Any) -> dict:
        entry = {"ts": time.time(), "event": event,
                 "data": json.loads(redact(json.dumps(data, ensure_ascii=False, default=str))),
                 "prev": self._last}
        entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._last = entry["hash"]
        return entry

    def verify_chain(self) -> bool:
        prev = "0" * 64
        if not self.path.exists():
            return True
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                e = json.loads(line)
                h = e.pop("hash")
                if e["prev"] != prev:
                    return False
                if hashlib.sha256(json.dumps(e, sort_keys=True).encode()).hexdigest() != h:
                    return False
                prev = h
        return True

    def tail(self, n: int = 50) -> list[dict]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(l) for l in lines[-n:] if l.strip()]
