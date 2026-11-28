"""Samler alle komponenter til én kørende Jarvis-instans."""
from __future__ import annotations

import datetime as _dt
import json
import logging
import re
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from ..config import Config
from ..events import EventBus
from ..logging_setup import setup_logging

log = logging.getLogger("jarvis.factory")
from ..memory.store import MemoryStore
from ..models.providers import default_providers
from ..models.router import ModelRouter, UsageLedger
from ..security.audit import AuditLog
from ..security.policy import PinVerifier, Policy
from ..tools import builtin, home_assistant, hue as hue_mod, web as web_mod, files as files_mod, computer as computer_mod
from ..tools import mail_calendar
from .notify import Notifier, Settings
from .scheduler import Reminders, Scheduler
from .tasks import TaskManager
from .. import selfdev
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
    settings: Settings | None = None
    notifier: Notifier | None = None
    tasks: TaskManager | None = None
    reminders: Reminders | None = None
    scheduler: Scheduler | None = None
    selfdev: "selfdev.SelfDev | None" = None
    voice: object | None = None
    gcal: object | None = None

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
    web_mod.register(tools)
    roots = [Path(r) for r in os.environ.get("JARVIS_FILE_ROOTS", "").split(";") if r.strip()] or None
    ftools = files_mod.FileTools(roots, protected=[dd.resolve(), (Path(__file__).resolve().parents[2] / "config")])
    files_mod.register(tools, ftools)
    computer_mod.register(tools, computer_mod.Computer(), ftools)
    mail_calendar.register(tools)
    from ..tools import gcal as gcal_mod
    gcal = gcal_mod.GoogleCalendar(dd)
    gcal_mod.register(tools, gcal)
    from ..tools import computer_agent
    computer_agent.register(tools, router)
    sd = selfdev.SelfDev(dd)
    selfdev.register(tools, sd)
    bus = EventBus()
    assistant = Assistant(cfg, memory, router, tools, policy, AuditLog(dd / "audit.jsonl"), bus, pin)
    settings = Settings(dd)
    assistant.settings = settings
    from ..tools import mcp as mcp_mod
    mcp_mod.load(tools, Path(__file__).resolve().parents[2] / "config" / "mcp.json")
    from ..tools import claude_code as cc_mod
    cc = cc_mod.ClaudeCode(Path(__file__).resolve().parents[2], dd)
    cc_mod.register(tools, cc)
    from ..tools import doctor as doctor_mod
    doctor_mod.register(tools, assistant, dd, Path(__file__).resolve().parents[2])
    from ..tools import extras as extras_mod
    from .. import skills as skills_mod
    extras_mod.register(tools, Path(__file__).resolve().parents[2])
    assistant.skills = skills_mod.SkillLibrary(dd / "skills")
    skills_mod.register(tools, assistant.skills)
    # Mads bad selv om $0.60/dag (27-11-2026 23:17); engangs-opdatering af den gemte værdi
    if "budget_0.60" not in (settings.get("migrated") or []):
        if float(settings.get("daily_budget_usd")) < 0.6:
            settings.data["daily_budget_usd"] = 0.6
        settings.data["migrated"] = list(settings.get("migrated") or []) + ["budget_0.60"]
        settings.update()
    router.budget.daily_usd = float(settings.get("daily_budget_usd"))  # samlet dagsloft (Q11)
    # Mads (27-11-2026): Jarvis må selv lægge ændringer i almindelige filer ind uden at spørge
    sd.auto_enabled = lambda: bool(settings.get("selfdev_auto"))
    if settings.get("selfdev_auto"):
        policy.grant("self_modify_safe")
    else:
        policy.standing_grants.discard("self_modify_safe")
    assistant.intents.append(hue_mod.make_intent(hue))
    notifier = Notifier(dd, bus, settings)
    cc.notify = lambda text: notifier.notify(text, priority="important")
    assistant.skills.on_change = lambda sk, why, zp: notifier.notify(
        f"Jarvis har forbedret sin skill '{sk.name}' (nu v{sk.version}): {why[:160]}. "
        f"Til Claude: upload {zp.name} fra data\\skills\\_claude_export under Indstillinger → Skills "
        "(erstat den gamle). Kan rulles tilbage med skill_rollback.", priority="normal")
    sd.on_auto_apply = lambda meta, res: notifier.notify(
        f"Jarvis har selv ændret sin kode: {meta.get('summary', '')} ({', '.join(meta.get('files', []))}). "
        "Kan rulles tilbage under System → Selvudvikling.", priority="important")
    try:  # push kræver 'cryptography'; Jarvis skal kunne starte uden
        from .push import PushManager
        notifier.push = PushManager(dd)
    except ImportError:
        log.warning("Push slået fra: pakken 'cryptography' mangler (pip install cryptography)")
    reminders = Reminders(dd)
    tasks = TaskManager(dd, assistant, notifier)
    assistant.tasks = tasks

    async def task_intent(text: str):
        # "start en baggrundsopgave" (uden mere) -> brug det, brugeren lige har bedt om
        from .tasks import is_vague
        t = text.strip()
        if not re.search(r"baggrunds?opgave|i baggrunden", t, re.I) or not is_vague(t):
            return None
        def render(res):
            if isinstance(res, dict) and res.get("id"):
                return f"Forstået, hr. Jeg arbejder videre i baggrunden på: {res['goal'][:120]}. Du får besked, når jeg er færdig."
            return f"Jeg kunne ikke starte opgaven: {res.get('error') if isinstance(res, dict) else res}"
        return ("task_start", {"goal": t}, render)
    assistant.intents.append(task_intent)
    _register_task_tools(tools, tasks, reminders)

    def briefing() -> str:
        today = _dt.datetime.now().strftime("%Y-%m-%d")
        rem = [r for r in reminders.upcoming() if r["at"].startswith(today)]
        b = router.budget_status()
        lines = ["Godmorgen, hr. Her er dagens overblik:"]
        lines.append("Påmindelser i dag: " + ("; ".join(f"{r['at'][11:]} {r['text']}" for r in rem) if rem else "ingen"))
        open_tasks = [t for t in tasks.list() if t["status"] in ("waiting_approval", "interrupted", "failed")]
        if open_tasks:
            lines.append("Opgaver der venter på dig: " + "; ".join(t["goal"][:50] for t in open_tasks))
        lines.append(f"AI-forbrug denne måned: ${b['month']:.2f} af ${b['limits']['monthly']:.2f}.")
        return "\n".join(lines)

    scheduler = Scheduler(dd, reminders, notifier, settings, briefing)
    bridge = MessageBridge(dd, assistant)
    return Jarvis(cfg, assistant, bus, token_file.read_text(encoding="utf-8").strip(), sec_file, bridge, hue,
                  settings, notifier, tasks, reminders, scheduler, sd, None, gcal)


def _register_task_tools(reg: ToolRegistry, tasks: TaskManager, reminders: Reminders) -> None:
    from ..tools.registry import Tool

    async def t_start(a):
        # Opgaven får altid samtalen med, så "start en baggrundsopgave" virker uden at gentage sig selv
        return tasks.start(a.get("goal", ""), context=tasks.a.history[-12:])

    async def t_list(_a):
        return tasks.list()[:10]

    async def r_set(a):
        r = reminders.add(a.get("when", ""), a.get("text", ""))
        return {"ok": True, "id": r["id"], "at": r["at"], "text": r["text"]}

    async def r_list(_a):
        return reminders.upcoming()[:20]

    async def r_cancel(a):
        return {"cancelled": reminders.cancel(a.get("id", ""))}

    reg.register(Tool("task_start", "Start en større opgave i baggrunden (fx research eller flertrinsarbejde). "
                      "Brug når noget kræver mange trin; du får besked når den er færdig", "organize", t_start,
                      params={"goal": "str"}))
    reg.register(Tool("task_list", "Vis baggrundsopgaver og deres status", "status", t_list))
    reg.register(Tool("reminder_set", "Sæt en påmindelse. when = fx '18:30', 'i morgen kl 8', 'om 20 minutter' "
                      "eller 'ÅÅÅÅ-MM-DD TT:MM'", "organize", r_set, params={"when": "str", "text": "str"}))
    reg.register(Tool("reminder_list", "Vis kommende påmindelser", "status", r_list))
    reg.register(Tool("reminder_cancel", "Annullér en påmindelse via id", "organize", r_cancel, params={"id": "str"}))
