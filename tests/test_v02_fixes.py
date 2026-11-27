"""Regressionstests for fejl fundet i test af v0.1."""
import os

from fastapi.testclient import TestClient

from jarvis.config import load_secrets_file
from jarvis.server.app import create_app


async def test_empty_input_never_reaches_model_and_long_input_is_allowed(jarvis, providers):
    a = jarvis.assistant
    assert "hørte" in (await a.handle("   ")).text
    assert not providers["cheap"].calls
    # lange beskeder er tilladt nu (Mads' ønske) og går til en model med stor kontekst
    r = await a.handle("ord " * 6000)
    assert "for lang" not in r.text


async def test_kill_switch_blocks_local_commands_too(jarvis):
    a = jarvis.assistant
    a.policy.kill_switch = True
    r = await a.handle("husk at min kode er 1234")
    assert r.model == "blocked" and not a.memory.search("kode")


async def test_husk_parsing(jarvis):
    a = jarvis.assistant
    assert "Hvad skal" in (await a.handle("husk at")).text
    assert not a.memory.all()
    await a.handle("Husk: tandlæge tirsdag kl 9")
    assert a.memory.search("tandlæge")


async def test_auto_learn_stops_before_question(jarvis, providers):
    await jarvis.assistant.handle("Jeg bor i Aarhus, kan du huske det til senere?")
    texts = [e.text for e in jarvis.assistant.memory.all()]
    assert texts == ["Mads bor i Aarhus"]


async def test_pending_approvals_expire(jarvis, providers):
    import jarvis.core.assistant as mod
    a = jarvis.assistant
    providers["cheap"].script = ['<tool>{"name": "imessage_send", "args": {"to": "Anna", "text": "hej"}}</tool>']
    r = await a.handle("Skriv til Anna at jeg kommer")
    a.pending[r.approval["id"]].created -= mod.APPROVAL_TTL_S + 1
    assert "findes ikke" in (await a.resolve_approval(r.approval["id"], True)).text


async def test_conversation_log_written(jarvis):
    await jarvis.assistant.handle("status")
    logs = list((jarvis.cfg.data_dir / "memory" / "conversations").glob("*.md"))
    assert logs and "status" in logs[0].read_text(encoding="utf-8")


def test_memory_api_bad_input_is_400(jarvis):
    c = TestClient(create_app(jarvis))
    h = {"Authorization": f"Bearer {jarvis.token}"}
    assert c.post("/api/memory", json={"text": "x", "section": "Findes ikke"}, headers=h).status_code == 400
    assert c.post("/api/memory", json={"text": " ", "section": "Preferences"}, headers=h).status_code == 400


def test_secrets_file(tmp_path, monkeypatch):
    monkeypatch.delenv("JARVIS_TEST_KEY", raising=False)
    monkeypatch.setenv("JARVIS_TEST_EXISTING", "fra-miljoe")
    f = tmp_path / "secrets.env"
    f.write_text("# kommentar\nJARVIS_TEST_KEY = abc \nJARVIS_TEST_EXISTING=fra-fil\nTOM=\n", encoding="utf-8")
    assert load_secrets_file(f) == ["JARVIS_TEST_KEY"]
    assert os.environ["JARVIS_TEST_KEY"] == "abc" and os.environ["JARVIS_TEST_EXISTING"] == "fra-miljoe"
    monkeypatch.delenv("JARVIS_TEST_KEY")


async def test_model_rename_autodiscovery(monkeypatch):
    from jarvis.models import providers as P

    class Fake(P._Resolving):
        name = "gemini"
        seen = []

        async def _complete(self, system, messages, model, max_tokens=800):
            self.seen.append(model)
            if model == "old-flash":
                raise P.ProviderError("gemini 404: modellen findes ikke")
            return P.Completion("ok", 1, 1)

    async def disc(name, model):
        return "gemini-9-flash"

    monkeypatch.setattr(P, "_discover", disc)
    f = Fake()
    assert (await f.complete("s", [{"role": "user", "content": "x"}], "old-flash")).text == "ok"
    await f.complete("s", [{"role": "user", "content": "x"}], "old-flash")
    assert f.seen == ["old-flash", "gemini-9-flash", "gemini-9-flash"]


def test_choose_port_skips_blocked_and_remembers(tmp_path):
    import socket
    from jarvis.__main__ import choose_port
    blocker = socket.socket(); blocker.bind(("127.0.0.1", 0)); blocker.listen()
    busy = blocker.getsockname()[1]
    memo = tmp_path / "port"
    p = choose_port("127.0.0.1", busy, memo)
    assert p and p != busy and memo.read_text(encoding="utf-8") == str(p)
    assert choose_port("127.0.0.1", None, memo) == p
    blocker.close()


def test_tailscale_url(monkeypatch):
    import json
    import subprocess
    from jarvis import __main__ as m
    monkeypatch.setattr(m, "_tailscale_exe", lambda: "tailscale")

    class R:
        def __init__(self, out): self.stdout = out

    def fake_run(cmd, **kw):
        if "serve" in cmd:
            return R('{"Web":{"mads.x.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:47800"}}}}}')
        return R(json.dumps({"Self": {"DNSName": "mads.x.ts.net."}}))
    monkeypatch.setattr(subprocess, "run", fake_run)
    assert m.tailscale_url(47800) == "https://mads.x.ts.net"
    assert m.tailscale_url(8765) is None
    monkeypatch.setattr(m, "_tailscale_exe", lambda: None)
    assert m.tailscale_url(47800) is None
