"""Selvdiagnose ("jarvis doctor", idé fra OpenJarvis): Jarvis kan selv undersøge, hvad der er galt med ham.

Værktøjet system_diagnose er grønt (læser kun): stemmeserver, modeller, Ollama, grafikkort/VRAM, disk,
budget, sikkerhedslog og de seneste fejl i loggen. Svaret bruges af modellen til at forklare og foreslå rettelser.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING

from .registry import Tool, ToolRegistry

if TYPE_CHECKING:  # pragma: no cover
    from ..core.assistant import Assistant


def recent_errors(log: Path, n: int = 15) -> list[str]:
    if not log.exists():
        return []
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-3000:]
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            d = json.loads(line)
            if d.get("level") in ("ERROR", "WARNING", "CRITICAL"):
                out.append(f"{d.get('time', '')} {d.get('level')} {d.get('logger', '')}: {str(d.get('msg', ''))[:300]}")
        except (json.JSONDecodeError, AttributeError):
            if "Error" in line or "Traceback" in line:
                out.append(line[:300])
        if len(out) >= n:
            break
    return list(reversed(out))


async def diagnose(a: "Assistant", data_dir: Path, root: Path, check_models: bool = False) -> dict:
    from ..core import sysstats
    rep: dict = {"problems": [], "ok": []}
    st = await asyncio.to_thread(sysstats.stats, root)
    for g in st.get("gpus", []):
        if g.get("mem_total") and g["mem_used"] / g["mem_total"] > 0.92:
            rep["problems"].append(f"VRAM næsten fuld på {g['name']}: {g['mem_used']:.0f}/{g['mem_total']:.0f} MB")
        if (g.get("temp") or 0) > 83:
            rep["problems"].append(f"Grafikkortet er varmt: {g['temp']} °C")
    rep["system"] = st
    vc = getattr(a, "voice_client", None)
    if vc is not None:
        try:
            h = await vc.health(fresh=True)
            rep["voice"] = h
            if not h or not h.get("ok"):
                rep["problems"].append("Stemmeserveren svarer ikke (Jarvis bruger Piper/browserstemme i stedet)")
            else:
                for k in ("tts", "stt", "voiceid"):
                    if not str(h.get(k, "")).startswith("klar"):
                        rep["problems"].append(f"Stemmeserver: {k} er '{h.get(k)}'")
        except Exception as e:
            rep["problems"].append(f"Stemmeserver-fejl: {type(e).__name__}")
    b = a.router.budget_status()
    rep["budget"] = b
    if b.get("near_budget"):
        rep["problems"].append(f"Dagsbudgettet er næsten brugt (${b.get('today', 0):.3f} af ${a.router.budget.daily_usd}): "
                               "betalte modeller springes over, så svar kan blive dårligere")
    paused = getattr(a.router, "_cooldown", {}) or {}
    if paused:
        rep["problems"].append("Modeller sat på pause efter fejl: " + ", ".join(sorted(paused)))
    if check_models:
        try:
            rep["models"] = await asyncio.wait_for(a.router.check(), 60)
            bad = [m["model"] for m in rep["models"] if not m.get("ok")]
            if bad:
                rep["problems"].append("Modeller der ikke svarer: " + ", ".join(bad))
        except Exception as e:
            rep["problems"].append(f"Modeltest fejlede: {type(e).__name__}")
    try:
        if not a.audit.verify_chain():
            rep["problems"].append("Audit-loggens kæde er brudt (nogen har ændret i loggen)")
    except Exception:
        pass
    if a.policy.kill_switch:
        rep["problems"].append("Nødstop er slået til")
    rep["recent_errors"] = recent_errors(data_dir / "logs" / "jarvis.log")
    if rep["recent_errors"]:
        rep["problems"].append(f"{len(rep['recent_errors'])} fejl/advarsler i loggen for nylig (se recent_errors)")
    if not rep["problems"]:
        rep["ok"].append("Ingen problemer fundet")
    rep["hint"] = ("Forklar Mads kort hvad der er galt og hvorfor. Kan det rettes i koden, så brug code_search/code_read "
                   "og lav et forslag (code_propose).")
    return rep


def register(reg: ToolRegistry, assistant: "Assistant", data_dir: Path, root: Path) -> None:
    async def run(args):
        return await diagnose(assistant, data_dir, root, bool(args.get("check_models")))

    reg.register(Tool("system_diagnose",
                      "Undersøg Jarvis' egen tilstand og find fejl: stemme, modeller, grafikkort/VRAM, budget, "
                      "seneste fejl i loggen. Brug når noget ikke virker, eller Mads beder om fejlfinding/diagnose",
                      "status", run, params={"check_models": "bool? (tester alle sprogmodeller, koster lidt)"}))
