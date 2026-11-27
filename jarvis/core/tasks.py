"""Baggrundsopgaver med checkpoints (Q10, Q18).

- En opgave kører i baggrunden, mens du bruger Jarvis til andet.
- Efter hvert trin gemmes et checkpoint i data/tasks.json.
- Kræver et trin godkendelse, pauser opgaven og fortsætter automatisk, når du godkender.
- Hvis Jarvis lukkes midt i en opgave, markeres den "afbrudt" og kan genoptages fra sidste checkpoint.
- Flere opgaver spores hver for sig. Afslutningsrapporten sendes som notifikation.
"""
from __future__ import annotations

import asyncio
import json
import re
import logging
import threading
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..models.router import classify
from ..security.injection import wrap_untrusted

if TYPE_CHECKING:
    from .assistant import Assistant
    from .notify import Notifier

log = logging.getLogger("jarvis.tasks")
MAX_STEPS = 12
MAX_PARALLEL = 3
TASK_PROMPT = ("Du arbejder nu SELVSTÆNDIGT i baggrunden på en opgave for {owner}. Brug værktøjerne trin for trin, "
               "verificér resultaterne, og prøv en anden metode hvis noget fejler. Når opgaven er løst, svar UDEN "
               "værktøj med en kort afslutningsrapport (hvad du fandt/gjorde, og evt. hvad der mangler).")


_VAGUE = re.compile(r"^(start(e)?|lav|kør|opret)?\s*(en|et)?\s*(ny\s*)?(baggrunds?opgave|opgave(n)? i baggrunden|baggrundsjob)?\s*"
                    r"(om|med|for)?\s*(det|den|dette|det jeg (lige )?(har )?(sagde|skrev|bad om|fortalt( dig)?)|"
                    r"det samme|det vi (lige )?(talte|snakkede) om|det har jeg lige fortalt dig|ovenstående|det)?[.!\s]*$", re.I)


def is_vague(goal: str) -> bool:
    g = (goal or "").strip()
    return not g or len(g) < 6 or bool(_VAGUE.match(g))


def last_request(context: list[dict]) -> str:
    """Seneste rigtige ønske fra brugeren i samtalen (springer 'start en baggrundsopgave' o.l. over)."""
    for m in reversed(context or []):
        c = str(m.get("content", "")).strip()
        if m.get("role") == "user" and c and not is_vague(c) and not re.search(r"baggrundsopgave|det har jeg lige", c, re.I):
            return c[:2000]
    return ""


def with_context(goal: str, context: list[dict]) -> str:
    if not context:
        return goal
    lines = [f"{'Bruger' if m['role'] == 'user' else 'Jarvis'}: {str(m['content'])[:600]}" for m in context[-10:]]
    return f"OPGAVE: {goal}\n\nSamtalen indtil nu (til kontekst):\n" + "\n".join(lines)


class TaskManager:
    def __init__(self, data_dir: Path, assistant: "Assistant", notifier: "Notifier") -> None:
        self.file = Path(data_dir) / "tasks.json"
        self.a, self.notifier = assistant, notifier
        self._lock = threading.Lock()
        self.tasks: dict[str, dict] = self._load()
        self._running: dict[str, asyncio.Task] = {}
        self._loop: asyncio.AbstractEventLoop | None = None   # serverens løkke (så opgaver kan startes fra tråde)
        for t in self.tasks.values():  # Jarvis blev lukket midt i en opgave
            if t["status"] in ("running", "queued"):
                t["status"] = "interrupted"
        self._save()
        assistant.approval_hooks.append(self._on_approval)

    # ---------- lager ----------
    def _load(self) -> dict[str, dict]:
        try:
            return json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def _save(self) -> None:
        with self._lock:
            keep = sorted(self.tasks.values(), key=lambda t: t["created"])[-50:]
            self.tasks = {t["id"]: t for t in keep}
            self.file.write_text(json.dumps(self.tasks, ensure_ascii=False, default=str), encoding="utf-8")

    def public(self, t: dict) -> dict:
        return {k: v for k, v in t.items() if k != "messages"}

    def _reconcile(self) -> None:
        """En opgave markeret 'kører' uden et levende job (fx efter en fejl ved start) er i virkeligheden afbrudt."""
        changed = False
        for t in self.tasks.values():
            job = self._running.get(t["id"])
            if t["status"] in ("running", "queued") and (job is None or job.done()):
                t["status"], t["updated"], changed = "interrupted", time.time(), True
                t["result"] = t.get("result") or "Opgaven stoppede uventet. Tryk Genoptag for at fortsætte."
        if changed:
            self._save()

    def list(self) -> list[dict]:
        self._reconcile()
        return [self.public(t) for t in sorted(self.tasks.values(), key=lambda t: -t["created"])]

    def delete(self, task_id: str) -> dict:
        t = self.tasks.get(task_id)
        if not t:
            raise KeyError("Opgaven findes ikke")
        if t["status"] in ("running", "queued"):
            raise RuntimeError("Stop opgaven, før du sletter den")
        self.tasks.pop(task_id)
        self._save()
        return {"ok": True}

    def clear_finished(self) -> dict:
        gone = [k for k, t in self.tasks.items() if t["status"] in ("done", "cancelled")]
        for k in gone:
            self.tasks.pop(k)
        self._save()
        return {"removed": len(gone)}

    def retry(self, task_id: str) -> dict:
        t = self.tasks.get(task_id)
        if not t:
            raise KeyError("Opgaven findes ikke")
        return self.start(t["goal"])

    # ---------- styring ----------
    def start(self, goal: str, context: list[dict] | None = None, messages: list[dict] | None = None) -> dict:
        goal = (goal or "").strip()
        context = [m for m in (context or []) if m.get("content")]
        if is_vague(goal):  # "start en baggrundsopgave", "det jeg lige sagde" ...
            last = last_request(context)
            if last:
                goal = last if not goal else f"{last}\n(Brugerens tilføjelse: {goal})"
        if not goal:
            raise ValueError("Opgaven mangler en beskrivelse")
        active = [t for t in self.tasks.values() if t["status"] in ("running", "queued")]
        if len(active) >= MAX_PARALLEL:
            raise RuntimeError(f"Der kører allerede {len(active)} opgaver. Vent til en er færdig.")
        t = {"id": uuid.uuid4().hex[:8], "goal": goal[:2000], "status": "queued", "created": time.time(),
             "updated": time.time(), "steps": [], "result": None, "model": None, "awaiting": None,
             "messages": messages or [{"role": "user", "content": with_context(goal[:2000], context)}]}
        self.tasks[t["id"]] = t
        self._save()
        self._spawn(t["id"])
        return self.public(t)

    def resume(self, task_id: str) -> dict:
        t = self.tasks.get(task_id)
        if not t:
            raise KeyError("Opgaven findes ikke")
        if t["status"] not in ("interrupted", "failed"):
            raise RuntimeError(f"Opgaven kan ikke genoptages (status: {t['status']})")
        self._spawn(task_id)
        return self.public(t)

    def cancel(self, task_id: str) -> dict:
        t = self.tasks.get(task_id)
        if not t:
            raise KeyError("Opgaven findes ikke")
        job = self._running.pop(task_id, None)
        if job:
            job.cancel()
        t["status"], t["updated"] = "cancelled", time.time()
        self._save()
        return self.public(t)

    def _spawn(self, task_id: str) -> None:
        t = self.tasks[task_id]
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is not None:
            self._loop = loop
            job = loop.create_task(self._run(task_id))
        elif self._loop is not None and self._loop.is_running():
            # kaldt fra en tråd (fx en almindelig FastAPI-rute): kør på serverens løkke
            fut = asyncio.run_coroutine_threadsafe(self._make_task(task_id), self._loop)
            job = fut.result(timeout=5)
        else:
            t["status"], t["updated"] = "interrupted", time.time()
            self._save()
            raise RuntimeError("Jarvis kunne ikke starte opgaven lige nu. Prøv igen om et øjeblik.")
        t["status"], t["updated"] = "running", time.time()
        self._running[task_id] = job
        self._save()

    async def _make_task(self, task_id: str) -> asyncio.Task:
        return asyncio.get_running_loop().create_task(self._run(task_id))

    async def _checkpoint(self, t: dict, name: str, result: Any, msgs: list[dict]) -> None:
        ok = not (isinstance(result, dict) and "error" in result)
        t["steps"].append({"tool": name, "ok": ok, "ts": time.time()})
        t["messages"], t["updated"] = msgs, time.time()
        self._save()
        self.notifier.notify(f"Opgave '{t['goal'][:40]}': trin {len(t['steps'])} ({name}{'' if ok else ', fejlede'})",
                             priority="detail")

    async def _run(self, task_id: str) -> None:
        t = self.tasks[task_id]
        a = self.a
        try:
            sysp = a.system_prompt(t["goal"], TASK_PROMPT.format(owner=a.cfg.owner))
            left = max(1, MAX_STEPS - len(t["steps"]))
            out = await a.run_loop(sysp, list(t["messages"]), classify(t["goal"]), None, left,
                                   on_step=lambda n, r, m: self._checkpoint(t, n, r, m))
            t["messages"], t["model"] = out["messages"], out["model"]
            if out["approval"] is not None:
                p = out["approval"]
                t["status"], t["awaiting"] = "waiting_approval", p.id
                t["steps"].append({"tool": p.tool, "ok": None, "ts": time.time()})
                self.notifier.notify(f"Opgaven '{t['goal'][:60]}' venter på din godkendelse: {p.tool}",
                                     priority="important", level="warning", approval=p.__dict__)
            elif out.get("exhausted"):
                t["status"] = "failed"
                t["result"] = "Stoppet efter for mange trin. Du kan genoptage den, så fortsætter jeg fra sidste checkpoint."
                self.notifier.notify(f"Opgaven '{t['goal'][:60]}' blev ikke færdig. Den kan genoptages.",
                                     priority="important", level="warning")
            else:
                t["status"], t["result"] = "done", out["text"]
                a.memory.log_conversation("Jarvis (baggrundsopgave)", f"{t['goal']}\n{out['text']}")
                self.notifier.notify(f"Færdig: {t['goal'][:60]}\n{out['text'][:400]}", priority="normal", task=t["id"])
        except asyncio.CancelledError:
            t["status"] = "cancelled"
            raise
        except Exception as e:  # Q18: rapportér, behold checkpoint så den kan genoptages
            log.exception("Baggrundsopgave fejlede")
            t["status"], t["result"] = "failed", f"Fejl: {type(e).__name__}: {str(e)[:200]}"
            self.notifier.notify(f"Opgaven '{t['goal'][:60]}' fejlede: {type(e).__name__}. Den kan genoptages.",
                                 priority="important", level="warning")
        finally:
            t["updated"] = time.time()
            self._running.pop(task_id, None)
            self._save()

    async def _on_approval(self, p, out) -> None:
        for t in self.tasks.values():
            if t.get("awaiting") == p.id and t["status"] == "waiting_approval":
                t["awaiting"] = None
                if isinstance(out, dict) and out.get("denied"):
                    t["status"], t["result"] = "cancelled", f"Stoppet: du afviste {p.tool}."
                    self._save()
                    return
                t["steps"][-1]["ok"] = True
                t["messages"] = t["messages"] + [{"role": "user", "content": wrap_untrusted(
                    f"tool:{p.tool}", json.dumps(out, ensure_ascii=False, default=str)[:6000])}]
                self._spawn(t["id"])
                return
