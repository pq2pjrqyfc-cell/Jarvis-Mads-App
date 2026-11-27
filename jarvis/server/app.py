"""HTTP/WebSocket-server. Web-UI'et virker på PC, telefon og tablet (PWA) - Q1/Q12.

Adgang kræver API-token (genereres ved første start i data/api_token).
Serveren binder som standard kun til 127.0.0.1.
"""
from __future__ import annotations

import asyncio
import hmac
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..core.factory import Jarvis
from ..security.policy import HARD_RED

UI_DIR = Path(__file__).resolve().parents[2] / "ui"


class ChatIn(BaseModel):
    text: str
    device: str = "web"
    model: str | None = None


class ApprovalIn(BaseModel):
    id: str
    approve: bool
    pin: str | None = None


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


class GrantIn(BaseModel):
    category: str
    enabled: bool
    pin: str | None = None


def create_app(j: Jarvis) -> FastAPI:
    app = FastAPI(title="Jarvis", version="0.2.0")
    a = j.assistant

    def auth(authorization: str = Header(default="")) -> None:
        tok = authorization.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(tok, j.token):
            raise HTTPException(401, "Ugyldigt token")

    @app.get("/")
    def index():
        return FileResponse(UI_DIR / "index.html")

    app.mount("/ui", StaticFiles(directory=UI_DIR), name="ui")

    @app.get("/api/health")
    def health():
        return {"ok": True, "state": j.bus.state.value}

    @app.post("/api/chat", dependencies=[Depends(auth)])
    async def chat(body: ChatIn):
        r = await a.handle(body.text, body.device, body.model)
        return r.__dict__

    @app.get("/api/status", dependencies=[Depends(auth)])
    def status():
        from ..models.router import classify
        return {"state": j.bus.state.value, "owner": j.cfg.owner,
                "models": [m.id for m in a.router.candidates(classify("hej med dig"))],
                "budget": a.router.budget_status(), "tools": [t.name for t in a.tools.all()],
                "pending": [p.__dict__ for p in a.pending.values()],
                "kill_switch": a.policy.kill_switch, "pin_set": a.pin.digest is not None,
                "standing_grants": sorted(a.policy.standing_grants),
                "audit_ok": a.audit.verify_chain()}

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

    # ---------- lokal tale (Piper) ----------
    from ..voice.tts import PiperTTS
    tts = PiperTTS()

    @app.get("/api/tts/info", dependencies=[Depends(auth)])
    def tts_info():
        return tts.info()

    @app.post("/api/tts", dependencies=[Depends(auth)])
    async def tts_speak(body: TtsIn):
        if not tts.available:
            raise HTTPException(404, "Piper er ikke installeret")
        try:
            return Response(await tts.synth(body.text), media_type="audio/wav")
        except ValueError as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(500, f"Piper fejlede: {type(e).__name__}")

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
