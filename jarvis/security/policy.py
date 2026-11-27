"""Sikkerhedslag (Q2, Q13, Q17).

Policy-motoren er bevidst adskilt fra AI'en: modellen kan kun *foreslå* en handling.
Beslutningen træffes her ud fra faste regler, som AI'en ikke kan ændre. Ændringer af
selve reglerne, sikkerhedsindstillinger og tilladelser er altid RØD.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass, field
from enum import Enum


class Risk(str, Enum):
    GREEN = "green"    # autonomt
    YELLOW = "yellow"  # efter tilladelser
    RED = "red"        # kræver altid godkendelse


class Decision(str, Enum):
    ALLOW = "allow"
    NEEDS_APPROVAL = "needs_approval"
    DENY = "deny"


# Kategorier som ALTID er røde, uanset hvad brugeren eller AI'en har konfigureret.
HARD_RED = frozenset({
    "payment", "purchase", "delete_important", "security_change", "permission_change",
    "privilege_escalation", "system_change", "install", "run_script", "irreversible",
    "share_private_data", "credential_access", "self_modify", "desktop_agent",
})

DEFAULT_CATEGORY_RISK: dict[str, Risk] = {
    "research": Risk.GREEN, "summarize": Risk.GREEN, "organize": Risk.GREEN,
    "memory_read": Risk.GREEN, "memory_write": Risk.GREEN, "read_file": Risk.GREEN,
    "web_read": Risk.GREEN, "status": Risk.GREEN, "smart_home_read": Risk.GREEN,
    "lights": Risk.GREEN, "code_read": Risk.GREEN, "email_read": Risk.GREEN, "calendar_read": Risk.GREEN,  # lys (Hue) er lav risiko og kan altid ændres tilbage
    "send_message": Risk.YELLOW, "send_email": Risk.YELLOW, "calendar_change": Risk.YELLOW,
    "booking": Risk.YELLOW, "write_file": Risk.YELLOW, "smart_home_control": Risk.YELLOW,
    "computer_control": Risk.YELLOW, "browser_action": Risk.YELLOW, "memory_forget": Risk.YELLOW,
    "camera_access": Risk.YELLOW,
    "self_modify_safe": Risk.YELLOW,
    "claude_code": Risk.YELLOW,
    "code_exec": Risk.YELLOW,   # python_run: lille isoleret Python-sandkasse (godkendes, eller stående tilladelse)
    "mcp_read": Risk.GREEN, "mcp_action": Risk.YELLOW,   # værktøjer fra MCP-servere (config/mcp.json)        # opgaver til Claude Code (godkendes hver gang, eller stående tilladelse)   # selvudvikling i almindelige filer; frigives af indstillingen selfdev_auto
}


@dataclass(frozen=True)
class Action:
    category: str
    description: str
    target: str = ""
    estimated_cost_usd: float = 0.0
    device: str = "server"
    reversible: bool = True


@dataclass
class PolicyResult:
    decision: Decision
    risk: Risk
    reason: str
    require_pin: bool = False


@dataclass
class Policy:
    """Regelsæt. Brugeren kan give stående tilladelser til gule kategorier."""
    standing_grants: set[str] = field(default_factory=set)  # gule kategorier brugeren har frigivet
    disabled_integrations: set[str] = field(default_factory=set)
    approval_over_usd: float = 0.25
    require_pin_for: tuple[str, ...] = ("red",)
    kill_switch: bool = False

    def classify(self, action: Action) -> Risk:
        if action.category in HARD_RED or not action.reversible:
            return Risk.RED
        return DEFAULT_CATEGORY_RISK.get(action.category, Risk.YELLOW)  # ukendt => gul

    def evaluate(self, action: Action, integration: str | None = None) -> PolicyResult:
        if self.kill_switch:
            return PolicyResult(Decision.DENY, Risk.RED, "Jarvis er deaktiveret (kill switch).")
        if integration and integration in self.disabled_integrations:
            return PolicyResult(Decision.DENY, Risk.RED, f"Integrationen '{integration}' er slået fra.")
        risk = self.classify(action)
        if action.estimated_cost_usd > self.approval_over_usd and risk == Risk.GREEN:
            risk = Risk.YELLOW
        pin = risk.value in self.require_pin_for
        if risk == Risk.RED:
            return PolicyResult(Decision.NEEDS_APPROVAL, risk, "Rød handling kræver godkendelse.", pin)
        if risk == Risk.YELLOW:
            if action.category in self.standing_grants and action.estimated_cost_usd <= self.approval_over_usd:
                return PolicyResult(Decision.ALLOW, risk, "Stående tilladelse.")
            return PolicyResult(Decision.NEEDS_APPROVAL, risk, "Gul handling uden stående tilladelse.", pin)
        return PolicyResult(Decision.ALLOW, risk, "Grøn handling.")

    def grant(self, category: str) -> None:
        if category in HARD_RED:
            raise PermissionError("Røde kategorier kan ikke gives stående tilladelse.")
        self.standing_grants.add(category)


class PinVerifier:
    """PIN gemmes som PBKDF2-hash. Bruges ved følsomme handlinger (Q6)."""

    def __init__(self, salt: bytes | None = None, digest: bytes | None = None) -> None:
        self.salt = salt or os.urandom(16)
        self.digest = digest
        self.failures = 0          # Q17: beskyttelse mod at gætte PIN
        self.locked_until = 0.0

    @property
    def locked(self) -> bool:
        import time
        return time.time() < self.locked_until

    def set_pin(self, pin: str) -> None:
        if len(pin) < 4 or not pin.isdigit():
            raise ValueError("PIN skal være mindst 4 cifre.")
        self.salt = os.urandom(16)
        self.digest = self._hash(pin)

    def verify(self, pin: str | None) -> bool:
        import time
        if self.digest is None or not pin or self.locked:
            return False
        ok = hmac.compare_digest(self._hash(pin), self.digest)
        if ok:
            self.failures = 0
        else:
            self.failures += 1
            if self.failures >= 5:  # 5 forkerte -> låst 5 min, derefter dobbelt så længe hver gang (maks 1 døgn)
                self.locked_until = time.time() + min(86400, 300 * 2 ** (self.failures - 5))
        return ok

    def _hash(self, pin: str) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", pin.encode(), self.salt, 200_000)


def new_approval_id() -> str:
    return secrets.token_urlsafe(8)
