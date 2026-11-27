"""Model-router med økonomisk standard (Q15).

1. Klassificér opgaven -> krævede evner + minimumsniveau.
2. Vælg den billigste tilgængelige model, der opfylder kravene.
3. Fallback til næste kandidat ved fejl/rate limit. Til sidst offline-provider.
4. Registrér forbrug og håndhæv dag/uge/måned-budget. Ved overskredet budget: kun gratis modeller.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from ..config import Budget, ModelSpec
from .providers import Completion, Provider, ProviderError

log = logging.getLogger("jarvis.router")


@dataclass
class TaskProfile:
    kind: str
    min_tier: int
    caps: tuple[str, ...] = ("chat",)


_COMPLEX = re.compile(r"analys|strateg|sammenlign|vurder|beslut|arkitektur|plan for|grundig|detaljeret|explain in depth|compare", re.I)
_CODE = re.compile(r"\b(kode|code|python|javascript|funktion|bug|fejl i koden|script|regex|sql|kodning|koden|egen kode|selvudvikling|kernekode)\b", re.I)
# ønsker om at Jarvis ændrer sig selv (udseende, mund, stemme ...) -> kodeopgave med selvudviklingsværktøjer
_SELF = re.compile(r"(\b(din|dit|dine|jeres)\s+(mund|læber|ansigt|stemme|avatar|prikker|udseende|kode|funktion\w*)\b"
                   r"|læbesynk|lip.?sync|synkronis|(ret|rette|fikse|fixe|forbedre) (dig|det|det her|de her ting|dem) selv|forbedr (dig|det)( selv)?"
                   r"|kan du (ændre|rette|forbedre|lave om på) (det|dig|din|dit|dine))", re.I)
# filnavne/stier og ord om Jarvis' egne filer -> altid kodeopgave (lokale småmodeller kalder ikke værktøjer og
# opfinder ellers forslags-id'er; set i 10-test 27-11-2026)
_FILES = re.compile(r"(\b[\w./\\-]+\.(py|js|mjs|css|html?|md|bat|ps1|ya?ml|toml|json|txt|cfg|ini|sh)\b"
                    r"|\b(docstring|kommentar i|readme|changelog|stylesheet|selvudvikl\w*|code_\w+|forslag til (en )?ændring"
                    r"|din(e)? (egen |egne )?(kode|fil|filer|dokument\w*)|i (din|dit|dine) (kode|fil\w*|dokument\w*))\b)", re.I)
_SIMPLE = re.compile(r"^(hej|hey|hi|tak|godmorgen|godnat|hvad er klokken|ok|okay)\b", re.I)


def classify(text: str, has_image: bool = False) -> TaskProfile:
    if has_image:
        return TaskProfile("vision", 1, ("chat", "vision"))
    if len(text) > 20000:   # lang tekst: kun modeller med stor kontekst, ellers bliver den klippet af i stilhed
        return TaskProfile("complex", 2, ("chat", "long_context"))
    if _CODE.search(text) or _SELF.search(text) or _FILES.search(text):
        return TaskProfile("code", 2, ("chat", "code"))
    if _COMPLEX.search(text) or len(text) > 1500:
        return TaskProfile("complex", 2, ("chat",))
    if _SIMPLE.search(text.strip()) and len(text) < 60:
        return TaskProfile("simple", 0, ("chat",))
    return TaskProfile("chat", 1, ("chat",))


class UsageLedger:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def add(self, model_id: str, kind: str, cost: float, tin: int, tout: int) -> None:
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": dt.datetime.now().isoformat(), "model": model_id, "kind": kind,
                                "usd": round(cost, 6), "in": tin, "out": tout}) + "\n")

    def _rows(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def spent_since(self, since: dt.datetime) -> float:
        return sum(r["usd"] for r in self._rows() if dt.datetime.fromisoformat(r["ts"]) >= since)

    def summary(self) -> dict:
        now = dt.datetime.now()
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        rows = self._rows()
        by_model: dict[str, float] = {}
        for r in rows:
            by_model[r["model"]] = by_model.get(r["model"], 0) + r["usd"]
        return {"today": self.spent_since(day), "week": self.spent_since(day - dt.timedelta(days=day.weekday())),
                "month": self.spent_since(day.replace(day=1)), "by_model": by_model, "calls": len(rows)}


class BudgetExceeded(RuntimeError):
    pass


class ModelRouter:
    def __init__(self, models: list[ModelSpec], providers: dict[str, Provider], budget: Budget, ledger: UsageLedger):
        self.models = models
        self.providers = providers
        self.budget = budget
        self.ledger = ledger

    def ledger_today(self) -> float:
        day = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return self.ledger.spent_since(day)

    def budget_status(self) -> dict:
        s = self.ledger.summary()
        s["limits"] = {"daily": self.budget.daily_usd, "weekly": self.budget.weekly_usd, "monthly": self.budget.monthly_usd}
        s["over_budget"] = (s["today"] >= self.budget.daily_usd or s["week"] >= self.budget.weekly_usd
                            or s["month"] >= self.budget.monthly_usd)
        s["near_budget"] = s["today"] >= 0.8 * self.budget.daily_usd or s["month"] >= 0.8 * self.budget.monthly_usd
        return s

    def candidates(self, task: TaskProfile, override: str | None = None) -> list[ModelSpec]:
        avail = [m for m in self.models if m.provider in self.providers and self.providers[m.provider].available()
                 and getattr(self.providers[m.provider], "has_model", lambda _m: True)(m.model)]
        if override:
            chosen = [m for m in avail if m.id == override]
            if chosen:
                return chosen + [m for m in avail if m.provider == "offline"]
        over = self.budget_status()["over_budget"]
        if over:
            avail = [m for m in avail if m.in_per_mtok == 0 and m.out_per_mtok == 0]
        capable = [m for m in avail if all(c in m.caps for c in task.caps) and m.provider != "offline"]
        price = lambda m: (m.in_per_mtok + 4 * m.out_per_mtok)  # noqa: E731  (output vejer typisk mest)
        primary = sorted([m for m in capable if m.tier >= task.min_tier], key=lambda m: (m.tier, price(m)))
        # nedgradering hvis intet på niveauet er tilgængeligt (bedre et svar end intet)
        lower = sorted([m for m in capable if m.tier < task.min_tier], key=lambda m: (-m.tier, price(m)))
        # sidste udvej: modeller uden de ekstra evner (fx 'code'), men som kan chatte
        degraded = sorted([m for m in avail if "chat" in m.caps and m.provider != "offline"
                           and m not in capable], key=lambda m: (-m.tier, price(m)))
        offline = [m for m in avail if m.provider == "offline"]
        return primary + lower + degraded + offline

    async def check(self) -> list[dict]:
        out = []
        for m in self.models:
            prov = self.providers.get(m.provider)
            if not prov or m.provider == "offline":
                continue
            if not prov.available():
                out.append({"model": m.id, "ok": False, "detail": "ingen nøgle / ikke startet"})
                continue
            try:
                c = await prov.complete("Svar kun med ordet OK.", [{"role": "user", "content": "test"}], m.model, 64)
                self.ledger.add(m.id, "check", m.cost(c.tokens_in, c.tokens_out), c.tokens_in, c.tokens_out)
                txt = (c.text or "").strip()
                out.append({"model": m.id, "ok": bool(txt), "detail": txt[:40] or "tomt svar"})
            except Exception as e:
                out.append({"model": m.id, "ok": False, "detail": (f"{type(e).__name__}: {e}" if str(e) else type(e).__name__)[:160]})
        return out

    async def complete(self, system: str, messages: list[dict], task: TaskProfile,
                       override: str | None = None, max_tokens: int = 800) -> Completion:
        errors = []
        chars = len(system) + sum(len(str(m.get("content", ""))) for m in messages)
        import time as _t
        cool = getattr(self, "_cooldown", None)
        if cool is None:
            cool = self._cooldown = {}
        for spec in self.candidates(task, override):
            if cool.get(spec.id, 0) > _t.time() and spec.id != override:
                errors.append(f"{spec.id}: sat på pause (kræver betaling/nøgle)")
                continue
            if spec.in_per_mtok or spec.out_per_mtok:
                est = spec.cost(int(chars / 3.5), max_tokens)
                if self.ledger_today() + est > self.budget.daily_usd:
                    errors.append(f"{spec.id}: ville overskride dagsbudgettet")
                    continue
            try:
                comp = await self.providers[spec.provider].complete(system, messages, spec.model, max_tokens)
                comp.model_id = spec.id
                if not (comp.text or "").strip():
                    self.ledger.add(spec.id, task.kind, spec.cost(comp.tokens_in, comp.tokens_out),
                                    comp.tokens_in, comp.tokens_out)
                    raise ProviderError(f"{spec.id} gav et tomt svar")
                cost = spec.cost(comp.tokens_in, comp.tokens_out)
                self.ledger.add(spec.id, task.kind, cost, comp.tokens_in, comp.tokens_out)
                if errors:
                    log.warning("Fallback brugt: %s efter fejl %s", spec.id, errors)
                return comp
            except (ProviderError, Exception) as e:  # netværk, rate limit, kvote ...
                errors.append(f"{spec.id}: {e}")
                log.warning("Model %s fejlede: %s", spec.id, e)
                if re.search(r"\b(401|402|403)\b|credits|subscribe|quota", str(e), re.I):
                    cool[spec.id] = _t.time() + 6 * 3600   # betalingskrav/ugyldig nøgle: spring over i 6 timer
        raise ProviderError("Ingen modeller svarede: " + "; ".join(errors))
