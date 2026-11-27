"""Konfiguration: YAML-fil + miljøvariabler. Hemmeligheder læses kun fra miljøet."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "jarvis.yaml"
EXAMPLE_CONFIG = ROOT / "config" / "jarvis.example.yaml"


@dataclass
class ModelSpec:
    id: str
    provider: str
    model: str
    tier: int
    in_per_mtok: float = 0.0
    out_per_mtok: float = 0.0
    caps: list[str] = field(default_factory=lambda: ["chat"])

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.in_per_mtok + tokens_out * self.out_per_mtok) / 1_000_000


@dataclass
class Budget:
    daily_usd: float = 0.5
    weekly_usd: float = 3.5
    monthly_usd: float = 15.0
    approval_over_usd: float = 0.25


@dataclass
class Config:
    owner: str = "Mads"
    language: str = "da"
    data_dir: Path = ROOT / "data"
    budget: Budget = field(default_factory=Budget)
    models: list[ModelSpec] = field(default_factory=list)
    require_pin_for: list[str] = field(default_factory=lambda: ["red"])
    kill_switch: bool = False

    @staticmethod
    def secret(name: str) -> str | None:
        """Hemmeligheder kommer KUN fra miljøet, aldrig fra filer i repoet."""
        val = os.environ.get(name)
        return val or None


SECRETS_FILE = ROOT / "config" / "secrets.env"


def load_secrets_file(path: Path = SECRETS_FILE) -> list[str]:
    """Indlæser KEY=VALUE fra config/secrets.env (gitignoreret). Miljøvariabler har forrang."""
    loaded = []
    if not path.exists():
        return loaded
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and not os.environ.get(k):
            os.environ[k] = v
            loaded.append(k)
    return loaded


def load_config(path: Path | None = None, data_dir: Path | None = None) -> Config:
    load_secrets_file()
    path = path or (DEFAULT_CONFIG if DEFAULT_CONFIG.exists() else EXAMPLE_CONFIG)
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if path != EXAMPLE_CONFIG and raw.get("auto_add_models", True) and EXAMPLE_CONFIG.exists():
        # nye modeller fra eksempelfilen kommer automatisk med (egne indstillinger for eksisterende id'er bevares)
        ex = yaml.safe_load(EXAMPLE_CONFIG.read_text(encoding="utf-8")) or {}
        have = {m.get("id") for m in raw.get("models") or []}
        extra = [m for m in ex.get("models") or [] if m.get("id") not in have]
        if extra and raw.get("models"):
            off = [m for m in raw["models"] if m.get("provider") == "offline"]
            raw["models"] = [m for m in raw["models"] if m.get("provider") != "offline"] + \
                [m for m in extra if m.get("provider") != "offline"] + off
    dd = Path(data_dir or os.environ.get("JARVIS_DATA_DIR") or raw.get("data_dir", "data"))
    if not dd.is_absolute():
        dd = ROOT / dd
    sec = raw.get("security", {}) or {}
    return Config(
        owner=raw.get("owner", "Mads"),
        language=raw.get("language", "da"),
        data_dir=dd,
        budget=Budget(**(raw.get("budget") or {})),
        models=[ModelSpec(**m) for m in raw.get("models", [])],
        require_pin_for=sec.get("require_pin_for", ["red"]),
        kill_switch=bool(sec.get("kill_switch", False)),
    )
