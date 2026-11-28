"""HTTP/WebSocket-server. Web-UI'et virker på PC, telefon og tablet (PWA) - Q1/Q12.

Adgang kræver API-token (genereres ved første start i data/api_token).
Serveren binder som standard kun til 127.0.0.1.
"""
from __future__ import annotations

import asyncio
import hmac
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..core.factory import Jarvis
from ..security.policy import HARD_RED

UI_DIR = Path(__file__).resolve().parents[2] / "ui"


class ImageIn(BaseModel):
    mime: str
    data: str  # base64


class ChatIn(BaseModel):
    text: str = ""
    voice_ticket: str | None = None
    device: str = "web"
    model: str | None = None
    images: list[ImageIn] | None = None


class ApprovalIn(BaseModel):
    id: str
    approve: bool
    pin: str | None = None


class MemoryFileIn(BaseModel):
    name: str
    text: str | None = None          # Markdown/tekst
    data_b64: str | None = None      # PDF/Word/Excel
    always: bool = True              # med i hver samtale (fx "om mig")


class MemoryIn(BaseModel):
    text: str
    section: str = "Historical Memory"
    tags: list[str] = []


class PinIn(BaseModel):
    new_pin: str
    old_pin: str | None = None


class KillIn(BaseModel):
    enabled: bool
    pin: str | None = None


class TtsIn(BaseModel):
    text: str


class IncomingIn(BaseModel):
    sender: str = ""
    text: str = ""


class AskIn(BaseModel):
    text: str


class BridgeSettingsIn(BaseModel):
    auto_reply: list[str]
    pin: str | None = None


class HuePairIn(BaseModel):
    ip: str | None = None


class TaskIn(BaseModel):
    goal: str


class ReminderIn(BaseModel):
    when: str
    text: str


class SettingsIn(BaseModel):
    status_level: str | None = None
    briefing_time: str | None = None
    briefing: bool | None = None
    daily_budget_usd: float | None = None
    voice_id_strict: bool | None = None
    wake_word: bool | None = None
    selfdev_auto: bool | None = None
    pin: str | None = None


class PinOnly(BaseModel):
    pin: str | None = None


class IntegrationIn(BaseModel):
    name: str
    enabled: bool
    pin: str | None = None


class GrantIn(BaseModel):
    category: str
    enabled: bool
    pin: str | None = None


def create_app(j: Jarvis) -> FastAPI:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        if j.scheduler:
            j.scheduler.start()  # påmindelser, morgenbriefing, daglig backup
        yield

    app = FastAPI(title="Jarvis", version="0.7.0", lifespan=lifespan)
    a = j.assistant

    bad_tokens: dict[str, list[float]] = {}

    def auth(request: Request, authorization: str = Header(default="")) -> None:
        import time as _t
        ip = request.client.host if request.client else "?"
        recent = [x for x in bad_tokens.get(ip, []) if _t.time() - x < 600]
        if len(recent) >= 20:  # Q17: mange forkerte tokens fra samme adresse -> midlertidigt spærret
            raise HTTPException(429, "For mange forkerte forsøg. Prøv igen om 10 minutter.")
        tok = authorization.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(tok, j.token):
            recent.append(_t.time()); bad_tokens[ip] = recent
            if len(recent) == 20:
                a.audit.record("suspicious_many_bad_tokens", ip=ip)
                j.notifier.notify(f"Advarsel: mange forkerte login-forsøg fra {ip}. Adressen er spærret i 10 minutter.",
                                  priority="important")
            raise HTTPException(401, "Ugyldigt token")

    def _ui_version() -> str:
        import hashlib
        h = hashlib.sha1()
        for f in sorted(UI_DIR.glob("*.*")):
            h.update(f.name.encode()); h.update(str(f.stat().st_mtime_ns).encode())
        return h.hexdigest()[:12]

    @app.middleware("http")
    async def no_stale_ui(request, call_next):
        # iPhone/Safari gemmer ellers gamle versioner af appen. "no-cache" = tjek altid om der er en ny (ETag/304).
        resp = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/ui/"):
            resp.headers.setdefault("Cache-Control", "no-cache, must-revalidate")
        # sikkerheds-headere: ingen indlejring i fremmede sider, ingen MIME-gæt, ingen referer-læk af token
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
        return resp

    @app.get("/sw.js")
    def service_worker():  # skal ligge i roden for at gælde hele appen
        return FileResponse(UI_DIR / "sw.js", media_type="text/javascript",
                            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})

    # Mobil-opdatering: alle filnavne får ?v=<version>, så iPhone (hjemmeskærms-appen) aldrig bruger en gammel
    # kopi. Versionen skifter, så snart en UI-fil ændres; siden spørger efter den og genindlæser sig selv.
    import re as _re
    _IMPORT_RE = _re.compile(r"""((?:from|import)\s*\(?\s*["'])\./([\w-]+\.(?:js|css))(["'])""")

    def _versioned(text: str, v: str) -> str:
        text = text.replace('/ui/app.js"', f'/ui/app.js?v={v}"').replace('/ui/style.css"', f'/ui/style.css?v={v}"')
        return _IMPORT_RE.sub(lambda m: f"{m.group(1)}./{m.group(2)}?v={v}{m.group(3)}", text)

    _NOCACHE = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}

    @app.get("/")
    def index():
        from fastapi.responses import HTMLResponse
        v = _ui_version()
        html = (UI_DIR / "index.html").read_text(encoding="utf-8").replace("</head>",
                f'<meta name="jarvis-ui-version" content="{v}"></head>', 1)
        return HTMLResponse(_versioned(html, v), headers=_NOCACHE)

    @app.get("/ui/{name}.js")
    def ui_js(name: str):
        from fastapi.responses import Response as _R
        p = UI_DIR / f"{name}.js"
        if not _re.fullmatch(r"[\w-]+", name) or not p.is_file():
            raise HTTPException(404)
        return _R(_versioned(p.read_text(encoding="utf-8"), _ui_version()), media_type="text/javascript",
                  headers=_NOCACHE)

    @app.get("/api/version")
    def ui_version_public():
        return {"ui_version": _ui_version()}   # ingen hemmeligheder: bare et tal, der skifter ved nye filer

    app.mount("/ui", StaticFiles(directory=UI_DIR), name="ui")

    @app.get("/api/health")
    def health():
        return {"ok": True, "state": j.bus.state.value}

    @app.post("/api/chat", dependencies=[Depends(auth)])
    async def chat(body: ChatIn):
        imgs = None
        if body.images:
            if len(body.images) > 4:
                raise HTTPException(400, "Højst 4 billeder ad gangen")
            imgs = []
            for im in body.images:
                if im.mime not in ("image/jpeg", "image/png", "image/webp", "image/gif") or len(im.data) > 8_000_000:
                    raise HTTPException(400, "Billedet skal være JPG/PNG/WebP og under ca. 6 MB")
                imgs.append({"mime": im.mime, "data": im.data})
        guest = False
        if body.voice_ticket is not None and j.settings.get("voice_id_strict"):
            # Q6: stemmebeskeder fra en ukendt stemme må kun bruge grønne (ufarlige) handlinger
            guest = app.state.ticket_owner(body.voice_ticket) is not True
        r = await a.handle(body.text, body.device, body.model, imgs, guest=guest)
        return r.__dict__

    @app.get("/api/status", dependencies=[Depends(auth)])
    def status():
        from ..models.router import classify
        return {"state": j.bus.state.value, "owner": j.cfg.owner, "ui_version": _ui_version(),
                "models": [m.id for m in a.router.candidates(classify("hej med dig"))],
                "budget": a.router.budget_status(), "tools": [t.name for t in a.tools.all()],
                "pending": [p.__dict__ for p in a.pending.values()],
                "kill_switch": a.policy.kill_switch, "pin_set": a.pin.digest is not None,
                "standing_grants": sorted(a.policy.standing_grants),
                "audit_ok": a.audit.verify_chain()}

    @app.get("/api/system/stats", dependencies=[Depends(auth)])
    async def system_stats():
        from ..core import sysstats
        return await asyncio.to_thread(sysstats.stats, UI_DIR.parent)

    @app.post("/api/system/shutdown", dependencies=[Depends(auth)])
    async def system_shutdown():
        """Skrivebordsappens "Afslut Jarvis helt": stopper kernen pænt (stemmeserveren stoppes bagefter)."""
        srv = getattr(app.state, "uv_server", None)
        if srv is None:
            raise HTTPException(409, "Kernen kan ikke stoppes herfra (startet uden for python -m jarvis).")
        a.audit.record("system_shutdown", source="desktop")
        asyncio.get_running_loop().call_later(0.3, setattr, srv, "should_exit", True)
        return {"ok": True}

    @app.post("/api/approve", dependencies=[Depends(auth)])
    async def approve(body: ApprovalIn):
        return (await a.resolve_approval(body.id, body.approve, body.pin)).__dict__

    @app.get("/api/memory", dependencies=[Depends(auth)])
    def memory_list(q: str | None = Query(default=None)):
        if q:
            return [{"score": round(s, 3), **e.__dict__} for s, e in a.memory.search(q, 20)]
        return [e.__dict__ for e in a.memory.all()]

    @app.post("/api/memory", dependencies=[Depends(auth)])
    def memory_add(body: MemoryIn):
        try:
            return a.memory.remember(body.text, body.section, body.tags).__dict__
        except (KeyError, ValueError) as e:
            raise HTTPException(400, str(e).strip("'"))

    # ---------- filer i hukommelsen (fx "om mig.md") ----------
    @app.get("/api/memory/files", dependencies=[Depends(auth)])
    def memory_files():
        return a.memory.list_files()

    @app.post("/api/memory/files", dependencies=[Depends(auth)])
    def memory_file_add(body: MemoryFileIn):
        import base64, tempfile
        from ..tools.files import DOC_EXT, read_document
        ext = Path(body.name).suffix.lower()
        if body.text is not None:
            text = body.text
        elif body.data_b64 and ext in DOC_EXT:
            raw = base64.b64decode(body.data_b64)
            if len(raw) > 50_000_000:
                raise HTTPException(413, "Filen er for stor (maks 50 MB)")
            with tempfile.TemporaryDirectory() as td:
                f = Path(td) / f"x{ext}"; f.write_bytes(raw)
                text = read_document(f)
        else:
            raise HTTPException(400, "Jarvis kan læse .md, .txt, .pdf, .docx og .xlsx")
        if not text.strip():
            raise HTTPException(400, "Filen er tom, eller teksten kunne ikke læses")
        info = a.memory.add_file(body.name, text, body.always)
        a.audit.record("memory_file_add", name=info["name"], chars=info["chars"], via="api")
        return info

    @app.get("/api/memory/files/{name}", dependencies=[Depends(auth)])
    def memory_file_read(name: str):
        return {"name": name, "text": a.memory.read_file(name)}

    @app.post("/api/memory/files/{name}/always", dependencies=[Depends(auth)])
    def memory_file_always(name: str, on: bool = True):
        return a.memory.set_file_always(name, on)

    @app.delete("/api/memory/files/{name}", dependencies=[Depends(auth)])
    def memory_file_del(name: str):
        ok = a.memory.delete_file(name)
        a.audit.record("memory_file_delete", name=name, ok=ok, via="api")
        return {"ok": ok}

    @app.delete("/api/memory/{entry_id}", dependencies=[Depends(auth)])
    def memory_del(entry_id: str):
        ok = a.memory.forget(entry_id)
        a.audit.record("memory_forget", id=entry_id, ok=ok, via="api")
        return {"ok": ok}

    @app.get("/api/check", dependencies=[Depends(auth)])
    async def check():
        """Tester hver konfigureret model med et lille kald, så Mads kan se om nøglerne virker."""
        return await a.router.check()

    @app.get("/api/audit", dependencies=[Depends(auth)])
    def audit(n: int = 50):
        return {"chain_ok": a.audit.verify_chain(), "entries": a.audit.tail(n)}

    @app.post("/api/security/pin", dependencies=[Depends(auth)])
    def set_pin(body: PinIn):
        if a.pin.digest is not None and not a.pin.verify(body.old_pin):
            raise HTTPException(403, "Forkert nuværende PIN")
        try:
            a.pin.set_pin(body.new_pin)
        except ValueError as e:
            raise HTTPException(400, str(e))
        a.audit.record("pin_changed")
        j.save_security()
        return {"ok": True}

    @app.post("/api/security/kill", dependencies=[Depends(auth)])
    def kill(body: KillIn):
        # Aktivering er altid tilladt (sikker retning). Deaktivering kræver PIN, hvis en er sat.
        if not body.enabled and a.pin.digest is not None and not a.pin.verify(body.pin):
            raise HTTPException(403, "PIN kræves for at genaktivere Jarvis")
        a.policy.kill_switch = body.enabled
        a.audit.record("kill_switch", enabled=body.enabled)
        j.save_security()
        return {"kill_switch": a.policy.kill_switch}

    @app.post("/api/security/grant", dependencies=[Depends(auth)])
    def grant(body: GrantIn):
        if body.category in HARD_RED:
            raise HTTPException(400, "Røde kategorier kan ikke frigives permanent")
        if a.pin.digest is None or not a.pin.verify(body.pin):
            raise HTTPException(403, "Ændring af tilladelser kræver PIN (sæt en PIN først)")
        if body.enabled:
            a.policy.grant(body.category)
        else:
            a.policy.standing_grants.discard(body.category)
        a.audit.record("permission_change", category=body.category, enabled=body.enabled)
        j.save_security()
        return {"standing_grants": sorted(a.policy.standing_grants)}

    # ---------- lokal tale: Røst (dansk Chatterbox) via stemmeserveren, ellers Piper ----------
    from ..voice.client import VoiceClient
    from ..voice.tts import PiperTTS
    tts = PiperTTS()
    vc = VoiceClient(j.token)
    a.voice_client = vc   # bruges af selvdiagnosen
    j.voice = vc

    @app.get("/api/tts/info", dependencies=[Depends(auth)])
    async def tts_info():
        h = await vc.health(fresh=True)
        return {**tts.info(), "voice_server": h,
                "engine": "roest" if h and str(h.get("tts", "")).startswith("klar") else ("piper" if tts.available else "browser")}

    @app.post("/api/tts", dependencies=[Depends(auth)])
    async def tts_speak(body: TtsIn):
        text = PiperTTS.clean(body.text)
        if not text:
            raise HTTPException(400, "Ingen tekst")
        if await vc.ready("tts"):
            try:
                return Response(await vc.tts(text), media_type="audio/wav", headers={"X-TTS": "roest"})
            except Exception:
                pass  # fald tilbage til Piper
        if not tts.available:
            raise HTTPException(404, "Ingen lokal stemme installeret")
        try:
            return Response(await tts.synth(text), media_type="audio/wav", headers={"X-TTS": "piper"})
        except ValueError as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(500, f"Piper fejlede: {type(e).__name__}")

    # ---------- lokal talegenkendelse + stemme-ID (Q5, Q6, Q15) ----------
    def _ticket(owner: bool | None) -> str:
        import hashlib, time as _t
        exp = int(_t.time()) + 120
        o = "1" if owner else ("0" if owner is False else "u")
        sig = hmac.new(j.token.encode(), f"{o}.{exp}".encode(), hashlib.sha256).hexdigest()[:24]
        return f"{o}.{exp}.{sig}"

    def ticket_owner(t: str | None) -> bool | None:
        import hashlib, time as _t
        try:
            o, exp, sig = (t or "").split(".")
            good = hmac.new(j.token.encode(), f"{o}.{exp}".encode(), hashlib.sha256).hexdigest()[:24]
            if not hmac.compare_digest(sig, good) or int(exp) < _t.time():
                return None
            return {"1": True, "0": False}.get(o)
        except ValueError:
            return None
    app.state.ticket_owner = ticket_owner

    async def _audio(request: Request) -> bytes:
        data = await request.body()
        if not data or len(data) > 20_000_000:
            raise HTTPException(400, "Ingen eller for meget lyd")
        return data

    @app.post("/api/stt", dependencies=[Depends(auth)])
    async def stt(request: Request):
        if not await vc.ready("stt"):
            raise HTTPException(503, "Lokal talegenkendelse er ikke klar")
        try:
            r = await vc.stt(await _audio(request))
        except RuntimeError as e:
            raise HTTPException(500, str(e))
        sc = r.get("speaker_score")
        owner = None if sc is None else sc >= float(j.settings.get("voice_id_threshold"))
        return {"text": r.get("text", ""), "owner": owner, "score": sc, "ticket": _ticket(owner)}

    @app.get("/api/voice/status", dependencies=[Depends(auth)])
    async def voice_status():
        return {"server": await vc.health(fresh=True), "voice_id_strict": j.settings.get("voice_id_strict")}

    @app.post("/api/voiceid/enroll", dependencies=[Depends(auth)])
    async def voice_enroll(request: Request):
        if a.pin.digest is not None and not a.pin.verify(request.headers.get("X-Pin")):
            raise HTTPException(403, "Kræver din PIN")
        try:
            out = await vc.enroll(await _audio(request), reset=request.query_params.get("reset") == "1")
        except Exception as e:
            raise HTTPException(400, str(e))
        a.audit.record("voiceid_enroll", samples=out.get("samples"))
        return out

    @app.post("/api/voiceid/finish", dependencies=[Depends(auth)])
    async def voice_finish(request: Request):
        if a.pin.digest is not None and not a.pin.verify(request.headers.get("X-Pin")):
            raise HTTPException(403, "Kræver din PIN")
        try:
            out = await vc.voice_finish()
        except Exception as e:
            raise HTTPException(400, str(e))
        if out.get("ok") and out.get("threshold"):
            j.settings.data["voice_id_threshold"] = out["threshold"]   # tærskel tilpasset din stemme
            j.settings.update()
        a.audit.record("voiceid_finish", samples=out.get("samples"), threshold=out.get("threshold"))
        return out

    @app.post("/api/voiceid/test", dependencies=[Depends(auth)])
    async def voice_test(request: Request):
        try:
            r = await vc.voice_test(await _audio(request))
        except Exception as e:
            raise HTTPException(400, str(e))
        sc, thr = r.get("score"), float(j.settings.get("voice_id_threshold"))
        return {"score": sc, "threshold": thr, "owner": None if sc is None else sc >= thr, "quality": r.get("quality")}

    # ---------- baggrundsopgaver, påmindelser, notifikationer (Q10-Q12) ----------
    @app.get("/api/tasks", dependencies=[Depends(auth)])
    def tasks_list():
        return j.tasks.list()

    @app.post("/api/tasks", dependencies=[Depends(auth)])
    async def tasks_start(body: TaskIn):  # async: opgaven skal startes på serverens løkke
        if a.policy.kill_switch:
            raise HTTPException(423, "Jarvis er på nødstop")
        try:
            return j.tasks.start(body.goal)
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))

    @app.post("/api/tasks/clear", dependencies=[Depends(auth)])
    async def tasks_clear():
        return j.tasks.clear_finished()

    @app.post("/api/tasks/{task_id}/{action}", dependencies=[Depends(auth)])
    async def tasks_action(task_id: str, action: str):
        try:
            if action == "retry":
                if a.policy.kill_switch:
                    raise HTTPException(423, "Jarvis er på nødstop")
                return j.tasks.retry(task_id)
            if action == "delete":
                return j.tasks.delete(task_id)
            if action == "resume":
                if a.policy.kill_switch:
                    raise HTTPException(423, "Jarvis er på nødstop")
                return j.tasks.resume(task_id)
            if action == "cancel":
                return j.tasks.cancel(task_id)
        except KeyError as e:
            raise HTTPException(404, str(e))
        except RuntimeError as e:
            raise HTTPException(400, str(e))
        raise HTTPException(404, "Ukendt handling")

    @app.get("/api/reminders", dependencies=[Depends(auth)])
    def reminders_list():
        return j.reminders.upcoming()

    @app.post("/api/reminders", dependencies=[Depends(auth)])
    def reminders_add(body: ReminderIn):
        try:
            return j.reminders.add(body.when, body.text)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.delete("/api/reminders/{rid}", dependencies=[Depends(auth)])
    def reminders_del(rid: str):
        return {"cancelled": j.reminders.cancel(rid)}

    @app.get("/api/notifications", dependencies=[Depends(auth)])
    def notifications(n: int = 30):
        return {"items": j.notifier.recent(n), "unread": len(j.notifier.unread())}

    @app.post("/api/notifications/read", dependencies=[Depends(auth)])
    def notifications_read():
        return {"marked": j.notifier.mark_read()}

    @app.get("/api/settings", dependencies=[Depends(auth)])
    def settings_get():
        return j.settings.data

    @app.post("/api/settings", dependencies=[Depends(auth)])
    def settings_set(body: SettingsIn):
        vals = {k: v for k, v in body.model_dump().items() if v is not None and k != "pin"}
        if vals.get("daily_budget_usd") is not None and float(vals["daily_budget_usd"]) > a.router.budget.daily_usd \
                and a.pin.digest is not None and not a.pin.verify(body.pin):
            raise HTTPException(403, "At hæve budgettet kræver din PIN")
        if vals.get("voice_id_strict") is False and j.settings.get("voice_id_strict") \
                and a.pin.digest is not None and not a.pin.verify(body.pin):
            raise HTTPException(403, "At slå stemme-tjek fra kræver din PIN")
        if vals.get("selfdev_auto") is True and not j.settings.get("selfdev_auto") \
                and a.pin.digest is not None and not a.pin.verify(body.pin):
            raise HTTPException(403, "At lade Jarvis ændre sig selv uden at spørge kræver din PIN")
        try:
            data = j.settings.update(**vals)
            if "selfdev_auto" in vals:
                (a.policy.grant if vals["selfdev_auto"] else a.policy.standing_grants.discard)("self_modify_safe")
            a.router.budget.daily_usd = float(j.settings.get("daily_budget_usd"))
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        a.audit.record("settings_change", **vals)
        return data

    # ---------- backup (Q7, Q8, Q18) ----------
    from ..core.scheduler import list_backups, make_backup

    @app.get("/api/backups", dependencies=[Depends(auth)])
    def backups():
        return list_backups(j.cfg.data_dir)

    @app.post("/api/backups", dependencies=[Depends(auth)])
    def backup_now():
        p = make_backup(j.cfg.data_dir)
        a.audit.record("backup", file=p.name)
        return {"ok": True, "name": p.name}

    # ---------- integrationer til/fra (Q17) ----------
    @app.get("/api/integrations", dependencies=[Depends(auth)])
    def integrations():
        names = sorted({t.integration for t in a.tools.all() if t.integration != "core"})
        return [{"name": n, "enabled": n not in a.policy.disabled_integrations,
                 "tools": [t.name for t in a.tools.all() if t.integration == n]} for n in names]

    @app.post("/api/security/integration", dependencies=[Depends(auth)])
    def integration_toggle(body: IntegrationIn):
        if body.enabled:  # at slå til igen kræver PIN (hvis sat); at slå fra kræver intet
            if a.pin.digest is not None and not a.pin.verify(body.pin):
                raise HTTPException(403, "Forkert PIN")
            a.policy.disabled_integrations.discard(body.name)
        else:
            a.policy.disabled_integrations.add(body.name)
        a.audit.record("integration_toggle", integration=body.name, enabled=body.enabled)
        j.save_security()
        return {"disabled": sorted(a.policy.disabled_integrations)}

    # ---------- selvudvikling (Q14/Q19): forslag, diff, anvend/rul tilbage med PIN ----------
    def _need_pin(pin: str | None):
        if a.pin.digest is None:
            raise HTTPException(403, "Sæt en PIN under System først. Kodeændringer kræver altid PIN.")
        if not a.pin.verify(pin):
            raise HTTPException(403, "Forkert PIN")

    @app.get("/api/selfdev", dependencies=[Depends(auth)])
    def selfdev_list():
        return j.selfdev.proposals() if j.selfdev else []

    @app.get("/api/selfdev/{pid}/diff", dependencies=[Depends(auth)])
    def selfdev_diff(pid: str):
        try:
            return {"id": pid, "diff": j.selfdev.diff(pid)}
        except KeyError as e:
            raise HTTPException(404, str(e))

    from ..core.selftest import SelfTest
    selftest = SelfTest(j)

    @app.get("/api/selftest", dependencies=[Depends(auth)])
    def selftest_state():
        return selftest.state

    @app.post("/api/selftest", dependencies=[Depends(auth)])
    async def selftest_start():
        try:
            return selftest.start()
        except RuntimeError as e:
            raise HTTPException(400, str(e))

    @app.post("/api/selfdev/{pid}/discard", dependencies=[Depends(auth)])
    def selfdev_discard(pid: str):
        try:
            res = j.selfdev.discard(pid)
        except (KeyError, RuntimeError) as e:
            raise HTTPException(400, str(e))
        a.audit.record("selfdev_discard", id=pid)
        return res

    @app.post("/api/selfdev/{pid}/{action}", dependencies=[Depends(auth)])
    async def selfdev_action(pid: str, action: str, body: PinOnly):
        if action not in ("apply", "rollback"):
            raise HTTPException(404, "Ukendt handling")
        _need_pin(body.pin)
        try:
            res = await j.selfdev.apply(pid) if action == "apply" else j.selfdev.rollback(pid)
        except (KeyError, RuntimeError, PermissionError) as e:
            raise HTTPException(400, str(e))
        a.audit.record(f"selfdev_{action}", id=pid, ok=res.get("ok"))
        return res

    # ---------- Google Kalender (Q16.7) ----------
    def _redirect(request: Request) -> str:
        return f"http://127.0.0.1:{request.url.port}/api/google/callback"

    @app.get("/api/google", dependencies=[Depends(auth)])
    def google_info():
        return {"configured": j.gcal.configured(), "connected": j.gcal.connected}

    @app.post("/api/google/connect", dependencies=[Depends(auth)])
    def google_connect(request: Request):
        if request.client and request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(403, "Forbind Google Kalender fra PC'en selv")
        try:
            return {"url": j.gcal.auth_url(_redirect(request))}
        except RuntimeError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/google/callback")
    async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        # Ingen token her: Google sender browseren tilbage hertil. Beskyttet af engangs-'state'.
        from fastapi.responses import HTMLResponse
        if error or not code:
            return HTMLResponse(f"<h2>Google Kalender blev ikke forbundet ({error or 'ingen kode'}).</h2>")
        try:
            await j.gcal.finish(code, state, _redirect(request))
        except Exception as e:
            return HTMLResponse(f"<h2>Fejl: {type(e).__name__}</h2>", status_code=400)
        a.audit.record("google_connected")
        return HTMLResponse("<h2>Google Kalender er forbundet. Du kan lukke denne fane.</h2>")

    @app.post("/api/google/forget", dependencies=[Depends(auth)])
    def google_forget():
        j.gcal.forget(); a.audit.record("google_forgotten")
        return {"ok": True}

    # ---------- push til låst telefon (Q12) ----------
    @app.get("/api/push/key", dependencies=[Depends(auth)])
    def push_key():
        return {"key": j.notifier.push.public_key, "devices": len(j.notifier.push.subs())}

    @app.post("/api/push/subscribe", dependencies=[Depends(auth)])
    async def push_subscribe(request: Request):
        body = await request.json()
        try:
            n = j.notifier.push.subscribe(body.get("subscription") or {}, body.get("device", ""))
        except ValueError as e:
            raise HTTPException(400, str(e))
        a.audit.record("push_subscribe", devices=n)
        return {"ok": True, "devices": n}

    @app.post("/api/push/test", dependencies=[Depends(auth)])
    async def push_test():
        return await j.notifier.push.send("Jarvis", "Test: push-notifikationer virker, hr.")

    # ---------- Philips Hue ----------
    @app.get("/api/hue", dependencies=[Depends(auth)])
    async def hue_info():
        info = {"paired": j.hue.paired, "ip": j.hue.ip}
        if j.hue.paired:
            try:
                info["overview"] = await j.hue.overview()
            except Exception as e:
                info["error"] = str(e)[:200]
        return info

    @app.post("/api/hue/discover", dependencies=[Depends(auth)])
    async def hue_discover():
        return {"bridges": await j.hue.discover()}

    @app.post("/api/hue/pair", dependencies=[Depends(auth)])
    async def hue_pair(body: HuePairIn):
        if body.ip:
            import ipaddress as _ip
            try:
                if not _ip.ip_address(body.ip).is_private:
                    raise ValueError
            except ValueError:
                raise HTTPException(400, "Angiv broens lokale IP-adresse, fx 192.168.1.20")
        res = await j.hue.pair(body.ip)
        if res.get("ok"):
            a.audit.record("integration_connected", integration="hue", ip=res.get("ip"))
        return res

    @app.post("/api/hue/forget", dependencies=[Depends(auth)])
    def hue_forget():
        j.hue.forget()
        a.audit.record("integration_disconnected", integration="hue")
        return {"paired": False}

    # ---------- iPhone-bro (Shortcuts) ----------
    @app.post("/api/bridge/ask", dependencies=[Depends(auth)])
    async def bridge_ask(body: AskIn):
        r = await a.handle(body.text, "iphone")
        return {"reply": r.text, "needs_approval": bool(r.approval), "outbox": len(j.bridge.outbox())}

    @app.post("/api/bridge/imessage/incoming", dependencies=[Depends(auth)])
    async def bridge_in(body: IncomingIn):
        return await j.bridge.incoming(body.sender, body.text)

    @app.get("/api/bridge/outbox", dependencies=[Depends(auth)])
    def bridge_outbox():
        items = j.bridge.outbox()
        return {"count": len(items), "items": items}

    @app.post("/api/bridge/outbox/{item_id}/sent", dependencies=[Depends(auth)])
    def bridge_sent(item_id: str):
        return {"ok": j.bridge.mark_sent(item_id)}

    @app.get("/api/bridge/settings", dependencies=[Depends(auth)])
    def bridge_settings():
        return {"auto_reply": sorted(j.bridge.auto_reply),
                "send_message_granted": "send_message" in a.policy.standing_grants}

    @app.post("/api/bridge/settings", dependencies=[Depends(auth)])
    def bridge_settings_set(body: BridgeSettingsIn):
        if a.pin.digest is None or not a.pin.verify(body.pin):
            raise HTTPException(403, "Ændring af auto-svar kræver PIN (sæt en PIN først)")
        j.bridge.auto_reply = {c.strip() for c in body.auto_reply if c.strip()}
        j.bridge.save_settings()
        a.audit.record("permission_change", auto_reply=sorted(j.bridge.auto_reply))
        return {"auto_reply": sorted(j.bridge.auto_reply)}

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        if not hmac.compare_digest(sock.query_params.get("token", ""), j.token):
            await sock.close(code=4401)
            return
        await sock.accept()
        q = j.bus.subscribe()
        await sock.send_json({"kind": "state", "state": j.bus.state.value})
        try:
            while True:
                msg = await q.get()
                await sock.send_json(msg)
        except (WebSocketDisconnect, asyncio.CancelledError, RuntimeError):
            pass
        finally:
            j.bus.unsubscribe(q)

    return app
