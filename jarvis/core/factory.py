"""Samler alle komponenter til én kørende Jarvis-instans."""
from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from pathlib import Path

from ..config import Config
from ..events import EventBus
from ..logging_setup import setup_logging
from ..memory.store import MemoryStore
from ..models.providers import default_providers
from ..models.router import ModelRouter, UsageLedger
from ..security.audit import AuditLog
from ..security.policy import PinVerifier, Policy
from ..tools import builtin, home_assistant, hue as hue_mod
from ..tools.registry import ToolRegistry
from ..bridge.messages import MessageBridge
from .assistant import Assistant


@dataclass
class Jarvis:
    cfg: Config
    assistant: Assistant
    bus: EventBus
    token: str
    security_file: Path
    bridge: MessageBridge | None = None
    hue: hue_mod.HueBridge | None = None

    def save_security(self) -> None:
        a = self.assistant
        data = {"standing_grants": sorted(a.policy.standing_grants),
                "disabled_integrations": sorted(a.policy.disabled_integrations),
                "kill_switch": a.policy.kill_switch,
                "pin_salt": a.pin.salt.hex(), "pin_digest": a.pin.digest.hex() if a.pin.digest else None}
        self.security_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def build(cfg: Config, providers=None) -> Jarvis:
    dd = cfg.data_dir
    dd.mkdir(parents=True, exist_ok=True)
    setup_logging(dd)
    token_file = dd / "api_token"
    if not token_file.exists():
        token_file.write_text(secrets.token_urlsafe(24), encoding="utf-8")
    sec_file = dd / "security.json"
    sec = json.loads(sec_file.read_text(encoding="utf-8")) if sec_file.exists() else {}
    policy = Policy(standing_grants=set(sec.get("standing_grants", [])),
                    disabled_integrations=set(sec.get("disabled_integrations", [])),
                    approval_over_usd=cfg.budget.approval_over_usd,
                    require_pin_for=tuple(cfg.require_pin_for),
                    kill_switch=cfg.kill_switch or sec.get("kill_switch", False))
    pin = PinVerifier(bytes.fromhex(sec["pin_salt"]) if sec.get("pin_salt") else None,
                      bytes.fromhex(sec["pin_digest"]) if sec.get("pin_digest") else None)
    memory = MemoryStore(dd / "memory")
    router = ModelRouter(cfg.models, providers or default_providers(), cfg.budget, UsageLedger(dd / "usage.jsonl"))
    tools = ToolRegistry()
    builtin.register_builtin(tools, memory)
    home_assistant.register(tools)
    hue = hue_mod.HueBridge(dd)
    hue_mod.register(tools, hue)
    bus = EventBus()
    assistant = Assistant(cfg, memory, router, tools, policy, AuditLog(dd / "audit.jsonl"), bus, pin)
    bridge = MessageBridge(dd, assistant)
    return Jarvis(cfg, assistant, bus, token_file.read_text(encoding="utf-8").strip(), sec_file, bridge, hue)
