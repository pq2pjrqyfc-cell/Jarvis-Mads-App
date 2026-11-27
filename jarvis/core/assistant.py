"""Orkestrator: binder hukommelse, model-router, værktøjer og sikkerhedslag sammen.

Flow pr. besked:
  1. Lokale kommandoer (husk/glem/status) håndteres uden model -> gratis og hurtigt (Q15).
  2. Ellers: hent relevant hukommelse, klassificér opgaven, vælg billigste egnede model.
  3. Modellen kan foreslå værktøjskald. Hvert kald vurderes af policy-motoren:
     grøn -> udføres, gul/rød -> afventer godkendelse (evt. PIN).
  4. Automatisk læring: tydelige præferencer/fakta gemmes i hukommelsen.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from ..config import Config
from ..events import AvatarState, EventBus
from ..memory.store import MemoryStore
from ..models.router import ModelRouter, TaskProfile, classify
from ..personality import system_prompt
from ..security.audit import AuditLog
from ..security.injection import wrap_untrusted
from ..security.policy import Action, Decision, PinVerifier, Policy, new_approval_id
from ..tools.registry import ToolRegistry

log = logging.getLogger("jarvis.core")
_TOOL_RE = re.compile(r"<tool>\s*(\{.*?\})\s*</tool>", re.S)
MAX_TOOL_STEPS = 6
MAX_INPUT_CHARS = 2_000_000   # praktisk talt ubegrænset (Mads' ønske); lange tekster går til modeller med stor kontekst
APPROVAL_TTL_S = 15 * 60
_ONLY_PROPOSE = re.compile(r"(anvend|læg|lægge|indfør|udfør|gennemfør|apply)\w*\s+(den |det |dem |ændringen |forslaget )?(ikke|ik)\b"
                           r"|\bikke\s+(anvende|anvend|lægge den ind|indføre|udføre)|kun (et |som )?forslag|kun foreslå"
                           r"|uden at (anvende|lægge|indføre)|don'?t apply|only propose", re.I)
# værktøjer der henter tekst udefra: derefter må Jarvis ikke selv ændre sin kode i samme tur (prompt injection)
UNTRUSTED_CATEGORIES = frozenset({"web_read", "research", "email_read", "read_file", "calendar_read", "mcp_read",
                                  "mcp_action"})


_FAKE_ID = re.compile(r"\b\d{8}-\d{6}-[0-9a-f]{4}\b")
_FAKE_CLAIM = re.compile(r"(forslag(et)?\s+(er\s+)?(oprettet|lavet|klar)|har (oprettet|lavet|foreslået|ændret|rettet|tilføjet)"
                         r"|proposal (created|id)|(ændring|rettelse)(en)? er (lavet|gemt|foretaget))", re.I)


_DONE_CLAIM = re.compile(r"\b(har|er (nu )?|blev )(nu )?(tilføjet|ændret|rettet|opdateret|indsat|lagt ind|skrevet|fjernet|"
                         r"oprettet|gemt)\b|\b(added|updated|changed|modified|inserted)\b", re.I)


def _claims_fake_change(text: str, used: list[str], asked: str = "", strict: bool = False) -> bool:
    """Sand hvis svaret lyder som en udført/foreslået kodeændring, men intet kode-værktøj blev kaldt."""
    if any(u in ("code_propose", "code_apply", "code_rollback", "selfdev_list") for u in used):
        return False
    ids = set(_FAKE_ID.findall(text or "")) - set(_FAKE_ID.findall(asked or ""))
    if strict and _DONE_CLAIM.search(text or ""):   # kodeopgave uden kodeværktøj: "jeg har tilføjet ..." er usandt
        return True
    return bool(ids) or bool(_FAKE_CLAIM.search(text or "") and
                                                     re.search(r"\.(py|js|css|html|md|bat)\b|kode", text or "", re.I))


@dataclass
class PendingApproval:
    id: str
    tool: str
    args: dict
    risk: str
    reason: str
    require_pin: bool
    created: float = field(default_factory=time.time)


@dataclass
class Reply:
    text: str
    model: str = "local"
    approval: dict | None = None
    tools_used: list[str] = field(default_factory=list)


class Assistant:
    def __init__(self, cfg: Config, memory: MemoryStore, router: ModelRouter, tools: ToolRegistry,
                 policy: Policy, audit: AuditLog, bus: EventBus, pin: PinVerifier) -> None:
        self.cfg, self.memory, self.router, self.tools = cfg, memory, router, tools
        self.policy, self.audit, self.bus, self.pin = policy, audit, bus, pin
        self.history: list[dict] = []
        self.pending: dict[str, PendingApproval] = {}
        self.settings = None          # sættes af factory (statusniveau)
        self.tasks = None             # sættes af factory (baggrundsopgaver)
        self.skills = None            # SkillLibrary (sættes af factory)
        self.approval_hooks: list = []  # kaldes efter en godkendt handling er udført (fx baggrundsopgaver)
        # Faste kommandoer uden AI-model (fx "sluk lyset i stuen"): hurtige, gratis og kan ikke "lade som om".
        # Hver intent: async funktion(tekst) -> (værktøj, args, svar-funktion) eller None.
        self.intents: list = []

    # ---------- lokale kommandoer ----------
    def _local_command(self, text: str) -> Reply | None:
        t = text.strip()
        low = t.lower()
        m = re.match(r"^(?:jarvis[,\s]+)?(?:husk|remember)(?:\s+at|\s+that)?(?:[:\s]+(.*))?$", t, re.I | re.S)
        if m:
            content = (m.group(1) or "").strip()
            if not content:
                return Reply("Hvad skal jeg huske, hr.?")
            e = self.memory.remember(content, _guess_section(content))
            self.audit.record("memory_write", id=e.id, section=e.section)
            return Reply(f"Noteret, hr. Gemt under {e.section}.")
        m = re.match(r"^(jarvis[,\s]+)?(hvad husker du om|what do you remember about)\s+(.+?)\??$", t, re.I)
        if m:
            hits = self.memory.search(m.group(3), 6)
            if not hits:
                return Reply("Jeg har intet om det i hukommelsen, hr.")
            return Reply("Her er hvad jeg har:\n" + "\n".join(f"- {e.text} (id {e.id})" for _, e in hits))
        m = re.match(r"^(jarvis[,\s]+)?(glem|forget)\s+(id\s+)?([0-9a-f]{8})$", low)
        if m:
            ok = self.memory.forget(m.group(4))
            self.audit.record("memory_forget", id=m.group(4), ok=ok)
            return Reply("Glemt." if ok else "Jeg fandt ikke det punkt.")
        if low in {"status", "jarvis status", "systemstatus"}:
            b = self.router.budget_status()
            avail = [m.id for m in self.router.candidates(classify("hej"))]
            return Reply(f"Alle systemer kører. Forbrug i dag ${b['today']:.4f} af ${b['limits']['daily']:.2f}. "
                         f"Tilgængelige modeller: {', '.join(avail)}.")
        return None

    async def _fast_intent(self, text: str) -> Reply | None:
        for parse in self.intents:
            try:
                hit = await parse(text)
            except Exception:
                log.exception("intent fejlede")
                hit = None
            if not hit:
                continue
            name, args, render = hit
            self.bus.set_state(AvatarState.WORKING)
            out = await self.run_tool(name, args)
            if isinstance(out, PendingApproval):
                self.bus.set_state(AvatarState.APPROVAL)
                return Reply(f"Det kræver din godkendelse, hr.: {name} ({out.reason})", "local",
                             approval=out.__dict__, tools_used=[name])
            return Reply(render(out), "local", tools_used=[name])
        return None

    # ---------- hovedindgang ----------
    async def handle(self, text: str, device: str = "web", model_override: str | None = None,
                     images: list[dict] | None = None, guest: bool = False) -> Reply:
        self.guest = guest
        self.tools.tainted = False   # sættes, når indhold udefra (web/mail/filer) er læst i denne tur
        # "foreslå ... men anvend ikke": så må Jarvis ikke selv lægge ændringen ind (set i test 27-11-2026)
        self.tools.no_auto = bool(_ONLY_PROPOSE.search(text or ""))
        text = (text or "").strip()
        if images and not text:
            text = "Hvad ser du på billedet?"
        if not text:
            return Reply("Jeg hørte ikke noget, hr.")
        if len(text) > MAX_INPUT_CHARS:
            return Reply(f"Beskeden er for lang ({len(text)} tegn). Maks er {MAX_INPUT_CHARS}. "
                         "Del den op, eller giv mig en fil i stedet.")
        self.audit.record("user_message", device=device, chars=len(text))
        if self.policy.kill_switch:  # nødstop gælder ALT, også lokale kommandoer
            self.audit.record("blocked_by_kill_switch", device=device)
            return Reply("Jarvis er sat på nødstop. Genaktivér under System med din PIN.", model="blocked")
        self.bus.set_state(AvatarState.THINKING)
        self._expire_pending()
        try:
            self.memory.log_conversation(self.cfg.owner, text, device)
            reply = None if images else (self._local_command(text) or await self._fast_intent(text))
            if reply:
                self._push(text, reply.text)
            else:
                reply = await self._model_turn(text, model_override, images)
                self._auto_learn(text)
                self._budget_alert()
            self.memory.log_conversation("Jarvis", reply.text)
            return reply
        except Exception as e:  # Q18: aldrig crash, rapportér pænt
            log.exception("Fejl i handle")
            self.bus.set_state(AvatarState.ERROR)
            return Reply(f"Der opstod en fejl, hr.: {type(e).__name__}. Jeg har logget den.", model="error")
        finally:
            if self.bus.state not in (AvatarState.APPROVAL, AvatarState.ERROR):
                self.bus.set_state(AvatarState.STANDBY)

    def system_prompt(self, text: str, extra: str = "") -> str:
        import datetime as _dt
        now = _dt.datetime.now().strftime("%A %d-%m-%Y kl. %H:%M")
        level = self.settings.get("status_level") if self.settings else "normal"
        style = {"stille": "Svar meget kort.", "detaljeret": "Giv gerne detaljer og forklar hvad du gør."}.get(level, "")
        skills = self.skills.prompt_for(text) if self.skills else ""
        return (system_prompt(self.cfg.owner, self.tools.describe(), self.memory.context_for(text))
                + f"\nAktuel tid: {now}. {style}" + (f"\n{skills}" if skills else "") + (f"\n{extra}" if extra else ""))

    async def run_loop(self, sysp: str, msgs: list[dict], task, override: str | None = None,
                       max_steps: int = MAX_TOOL_STEPS, on_step=None) -> dict:
        """Fælles agent-løkke: model -> værktøj -> resultat -> model ... (bruges af chat og baggrundsopgaver).

        Returnerer {"text", "model", "used", "approval", "messages"}. Stopper ved godkendelseskrav.
        """
        used: list[str] = []
        model = "local"
        code = getattr(task, "kind", "") == "code"
        if code and max_steps == MAX_TOOL_STEPS:
            max_steps = 14          # kodeopgaver: søg -> læs -> læs -> foreslå kræver flere trin
        for _ in range(max_steps):
            comp = await self.router.complete(sysp, msgs, task, override,
                                              max_tokens=4000 if getattr(task, "kind", "") == "code" else 800)
            model = comp.model_id
            m = _TOOL_RE.search(comp.text)
            if not m:
                return {"text": comp.text.strip(), "model": model, "used": used, "approval": None, "messages": msgs}
            try:
                call = json.loads(m.group(1))
                name, args = call["name"], call.get("args", {}) or {}
            except (json.JSONDecodeError, KeyError, TypeError):
                msgs = msgs + [{"role": "assistant", "content": comp.text},
                               {"role": "user", "content": "Ugyldigt værktøjskald. Svar uden værktøj."}]
                continue
            self.bus.set_state(AvatarState.WORKING)
            result = await self.run_tool(name, args)
            used.append(name)
            msgs = msgs + [{"role": "assistant", "content": comp.text}]
            if isinstance(result, PendingApproval):
                return {"text": "", "model": model, "used": used, "approval": result, "messages": msgs}
            msgs = msgs + [{"role": "user", "content": wrap_untrusted(
                f"tool:{name}", json.dumps(result, ensure_ascii=False, default=str)[:40000 if code else 12000])}]
            if on_step:
                await on_step(name, result, msgs)
        return {"text": "", "model": model, "used": used, "approval": None, "messages": msgs, "exhausted": True}

    async def _model_turn(self, text: str, override: str | None, images: list[dict] | None = None) -> Reply:
        task = classify(text, has_image=bool(images))
        user = {"role": "user", "content": text}
        if images:
            user["images"] = images[:4]
        msgs = self.history[-12:] + [user]
        out = await self.run_loop(self.system_prompt(text), msgs, task, override)
        if out["approval"] is None and not out.get("exhausted") and _claims_fake_change(out["text"], out["used"], text, task.kind == "code"):
            # modellen påstår, at den har lavet/foreslået en kodeændring uden at have kaldt værktøjet -> prøv igen
            # med en værktøjsstærk model; lykkes det ikke, så sig det ærligt i stedet for at vise et opdigtet svar
            self.audit.record("fake_change_blocked", model=out["model"])
            code_task = TaskProfile("code", 2, ("chat", "code"))
            if not override:
                out = await self.run_loop(self.system_prompt(text), msgs, code_task, None)
            if out["approval"] is None and not out.get("exhausted") and _claims_fake_change(out["text"], out["used"], text, task.kind == "code"):
                tight = self.router.budget_status().get("near_budget") if hasattr(self.router, "budget_status") else False
                out["text"] = ("Jeg fik ikke lavet ændringen denne gang: modellen svarede uden at bruge kodeværktøjerne, "
                               "så intet er ændret." + (" Dagsbudgettet er næsten brugt, så kun den lokale model var "
                               "tilgængelig. Prøv igen i morgen, eller hæv budgettet." if tight else
                               " Prøv igen, eller vælg en stærkere model."))
        p = out["approval"]
        if p is not None:
            self.bus.set_state(AvatarState.APPROVAL)
            msg = (f"Det kræver din godkendelse, hr.: {p.tool} ({p.reason})"
                   + (" PIN påkrævet." if p.require_pin else ""))
            self._push(text, msg)
            return Reply(msg, out["model"], approval=p.__dict__, tools_used=out["used"])
        if out.get("exhausted"):
            tasks = getattr(self, "tasks", None)
            if tasks is not None:
                try:
                    t = tasks.start(text, context=self.history[-12:],
                                    messages=[{"role": m["role"], "content": m["content"]} for m in out["messages"]])
                    msg = ("Det kræver flere trin, så jeg arbejder videre i baggrunden, hr. "
                           f"Du får besked, når opgaven er færdig (fanen Opgaver, id {t['id']}).")
                except Exception as e:  # fx for mange opgaver i gang
                    msg = f"Det kræver flere trin, og jeg kunne ikke starte en baggrundsopgave: {e}"
            else:
                msg = "Opgaven krævede for mange trin. Sig 'start en baggrundsopgave', så arbejder jeg videre i ro."
            self._push(text, msg)
            return Reply(msg, out["model"], tools_used=out["used"])
        self._push(text, out["text"])
        return Reply(out["text"], out["model"], tools_used=out["used"])

    async def run_tool(self, name: str, args: dict, approved: bool = False) -> Any:
        tool = self.tools.get(name)
        if not tool:
            return {"error": f"Ukendt værktøj: {name}"}
        action = Action(tool.category, tool.description, json.dumps(args, ensure_ascii=False)[:200],
                        reversible=tool.reversible)
        res = self.policy.evaluate(action, tool.integration)
        self.audit.record("policy", tool=name, decision=res.decision.value, risk=res.risk.value, approved=approved)
        if res.decision == Decision.DENY:
            return {"error": res.reason}
        if getattr(self, "guest", False) and res.risk.value != "green":
            self.audit.record("guest_blocked", tool=name)
            return {"error": "Stemmen blev ikke genkendt som ejerens. Kun ufarlige handlinger er tilladt."}
        if res.decision == Decision.NEEDS_APPROVAL and not approved:
            p = PendingApproval(new_approval_id(), name, args, res.risk.value, res.reason, res.require_pin)
            self.pending[p.id] = p
            return p
        try:
            out = await tool.handler(args)
            self.audit.record("tool_ok", tool=name)
            if tool.category in UNTRUSTED_CATEGORIES or name.startswith(("imessage", "bridge", "web_", "files_read")):
                self.tools.tainted = True
            return out
        except Exception as e:
            self.audit.record("tool_error", tool=name, error=str(e)[:200])
            self._lesson(name, e)
            return {"error": f"{type(e).__name__}: {e}"}

    async def resolve_approval(self, approval_id: str, approve: bool, pin: str | None = None) -> Reply:
        self._expire_pending()
        p = self.pending.get(approval_id)
        if not p:
            return Reply("Den anmodning findes ikke længere.")
        if not approve:
            self.pending.pop(approval_id)
            self.audit.record("approval_denied", id=approval_id, tool=p.tool)
            for hook in self.approval_hooks:
                try:
                    await hook(p, {"denied": True})
                except Exception:
                    log.exception("approval hook fejlede")
            self.bus.set_state(AvatarState.STANDBY)
            return Reply("Forstået. Jeg lader være.")
        if p.require_pin and not self.pin.verify(pin):
            self.audit.record("approval_bad_pin", id=approval_id, tool=p.tool)
            return Reply("Forkert eller manglende PIN. Handlingen er ikke udført.")
        self.pending.pop(approval_id)
        self.audit.record("approval_granted", id=approval_id, tool=p.tool)
        out = await self.run_tool(p.tool, p.args, approved=True)
        self.bus.set_state(AvatarState.STANDBY)
        for hook in self.approval_hooks:
            try:
                await hook(p, out)
            except Exception:
                log.exception("approval hook fejlede")
        return Reply(f"Udført: {p.tool}. Resultat: {json.dumps(out, ensure_ascii=False, default=str)[:500]}")

    def _budget_alert(self) -> None:
        b = self.router.budget_status()
        if b["near_budget"] and getattr(self, "_alerted", None) != time.strftime("%Y-%m-%d"):
            self._alerted = time.strftime("%Y-%m-%d")
            self.bus.publish("notification", level="warning",
                             text=f"Forbruget nærmer sig budgettet: ${b['today']:.2f} i dag, ${b['month']:.2f} denne måned.")
            self.audit.record("budget_alert", today=b["today"], month=b["month"])

    def _expire_pending(self) -> None:
        now = time.time()
        for pid in [k for k, p in self.pending.items() if now - p.created > APPROVAL_TTL_S]:
            p = self.pending.pop(pid)
            self.audit.record("approval_expired", id=pid, tool=p.tool)

    # ---------- hjælpere ----------
    def _lesson(self, tool: str, e: Exception) -> None:
        """Q18: fejl skrives som 'lessons learned' i hukommelsen (én gang pr. værktøj og fejltype)."""
        key = f"{tool}:{type(e).__name__}"
        seen = getattr(self, "_lessons_seen", set())
        if key in seen:
            return
        seen.add(key); self._lessons_seen = seen
        try:
            self.memory.remember(f"Værktøjet {tool} fejlede med {type(e).__name__}: {str(e)[:160]}. "
                                 "Prøv en anden metode eller tjek forudsætningen næste gang.",
                                 section="Lessons Learned", tags=["fejl", tool])
        except Exception:
            log.exception("kunne ikke gemme lesson")

    def _push(self, user: str, assistant: str) -> None:
        self.history += [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]
        self.history = self.history[-40:]

    def _auto_learn(self, text: str) -> None:
        """Gemmer tydelige selvudsagn, fx 'jeg foretrækker ...', 'jeg hedder ...'."""
        m = re.search(r"\bjeg (hedder|bor i|arbejder (?:som|hos|med)|foretrækker|kan (?:godt )?lide|kan ikke lide|hader)\s+([^.!?\n]{2,120})", text, re.I)
        if m:
            obj = re.split(r",\s*(?:kan|vil|husk|og husk|så|men)\b", m.group(2), maxsplit=1, flags=re.I)[0].strip()
            fact = f"{self.cfg.owner} {m.group(1)} {obj}"
            sec = "Preferences" if re.match(r"foretr|kan|hader", m.group(1), re.I) else "User Profile"
            self.memory.remember(fact, sec, ["auto"])


def _guess_section(text: str) -> str:
    low = text.lower()
    if re.search(r"foretr|kan lide|kan ikke lide|altid|aldrig|helst", low):
        return "Preferences"
    if re.search(r"projekt|project", low):
        return "Projects"
    if re.search(r"besluttet|beslutning|decided", low):
        return "Important Decisions"
    if re.search(r"husk at (ringe|købe|sende)|opgave|todo|deadline", low):
        return "Ongoing Tasks"
    return "Historical Memory"
