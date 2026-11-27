import json

import pytest

from jarvis.tools.registry import Tool


@pytest.mark.asyncio
async def test_local_memory_commands_cost_nothing(jarvis, providers):
    a = jarvis.assistant
    r = await a.handle("Husk at jeg foretrækker korte svar")
    assert "Preferences" in r.text
    r = await a.handle("Hvad husker du om svar?")
    assert "korte svar" in r.text
    assert all(not p.calls for k, p in providers.items() if k != "offline")


@pytest.mark.asyncio
async def test_model_reply_and_auto_learn(jarvis, providers):
    providers["cheap"].script = ["Selvfølgelig, hr."]
    r = await jarvis.assistant.handle("Jeg bor i Aarhus, kan du huske det til senere?")
    assert r.text == "Selvfølgelig, hr." and r.model == "cheap/a"
    assert jarvis.assistant.memory.search("Aarhus")


@pytest.mark.asyncio
async def test_green_tool_runs_yellow_tool_waits_for_approval(jarvis, providers):
    a = jarvis.assistant
    sent = []

    async def send_email(args):
        sent.append(args)
        return {"sent": True}

    a.tools.register(Tool("send_email", "Send e-mail", "send_email", send_email, integration="email"))
    providers["cheap"].script = [
        '<tool>{"name": "current_time", "args": {}}</tool>', "Klokken er mange.",
        '<tool>{"name": "send_email", "args": {"to": "x@y.dk"}}</tool>',
    ]
    r = await a.handle("Hvad er tiden lige nu?")
    assert r.text == "Klokken er mange." and r.tools_used == ["current_time"]
    r = await a.handle("Send en mail til x@y.dk om mødet")
    assert r.approval and not sent
    assert jarvis.bus.state.value == "approval"
    r2 = await a.resolve_approval(r.approval["id"], True)
    assert sent == [{"to": "x@y.dk"}] and "Udført" in r2.text


@pytest.mark.asyncio
async def test_red_tool_requires_pin(jarvis, providers):
    a = jarvis.assistant
    paid = []

    async def pay(args):
        paid.append(1)

    a.tools.register(Tool("pay", "Betal", "payment", pay))
    a.pin.set_pin("4321")
    providers["cheap"].script = ['<tool>{"name": "pay", "args": {"amount": 100}}</tool>']
    r = await a.handle("Betal regningen nu")
    assert r.approval["require_pin"]
    bad = await a.resolve_approval(r.approval["id"], True, "0000")
    assert "PIN" in bad.text and not paid
    ok = await a.resolve_approval(r.approval["id"], True, "4321")
    assert paid and "Udført" in ok.text


@pytest.mark.asyncio
async def test_tool_output_is_wrapped_as_untrusted(jarvis, providers):
    a = jarvis.assistant
    providers["cheap"].script = ['<tool>{"name": "memory_search", "args": {"query": "x"}}</tool>', "ok"]
    await a.handle("Find noget i hukommelsen om x tak")
    assert providers["cheap"].calls[-1][1].startswith("<untrusted")


@pytest.mark.asyncio
async def test_offline_fallback_when_all_fail(jarvis, providers):
    for k in ("local", "cheap", "mid", "strong"):
        providers[k]._avail = False
    r = await jarvis.assistant.handle("Hvad synes du om det her?")
    assert r.model == "offline/echo" and "offline" in r.text


@pytest.mark.asyncio
async def test_audit_records_everything(jarvis):
    await jarvis.assistant.handle("status")
    events = [e["event"] for e in jarvis.assistant.audit.tail()]
    assert "user_message" in events and jarvis.assistant.audit.verify_chain()
