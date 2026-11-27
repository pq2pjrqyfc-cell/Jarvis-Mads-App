"""HTTP/WebSocket-server. Web-UI'et virker på PC, telefon og tablet (PWA) - Q1/Q12.

Adgang kræver API-token (genereres ved første start i data/api_token).
Serveren binder som standard kun til 127.0.0.1.
"""
from __future__ import annotations

import asyncio
import hmac
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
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


class GrantIn(BaseModel):
    category: str
    enabled: bool
    pin: str | None = None


def create_app(j: Jarvis) -> FastAPI:
    app = FastAPI(title="Jarvis", version="0.1.0")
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
        return a.memory.remember(body.text, body.section, body.tags).__dict__

    @app.delete("/api/memory/{entry_id}", dependencies=[Depends(auth)])
    def memory_del(entry_id: str):
        ok = a.memory.forget(entry_id)
        a.audit.record("memory_forget", id=entry_id, ok=ok, via="api")
        return {"ok": ok}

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
