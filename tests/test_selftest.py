"""Selvtest-knappen: kører 8 'kun forslag'-test, anvender intet og kasserer forslagene bagefter."""
import asyncio
import json

from fastapi.testclient import TestClient

from jarvis.server.app import create_app

CALL = '<tool>' + json.dumps({"name": "code_propose", "args": {"summary": "test", "changes": [
    {"path": "README.md", "find": "## Skrivebordsprogram (Jarvis.exe)", "replace": "## Skrivebordsprogram (Jarvis.exe) "}]}}) + '</tool>'


async def test_selftest_runs_and_cleans_up(jarvis, providers):
    for p in providers.values():
        if hasattr(p, "script"):
            p.script = [CALL, "Forslaget er oprettet. Jeg har ikke anvendt det."] * 8
    from jarvis.core.selftest import SelfTest
    st = SelfTest(jarvis)
    jarvis.selfdev.auto_enabled = True
    st.start(limit_usd=100)
    await asyncio.wait_for(st._job, 30)
    rows = st.state["rows"]
    assert st.state["status"] == "done" and len(rows) == 8
    assert all(r["result"] == "bestået" for r in rows), rows
    assert jarvis.selfdev.auto_enabled is True                      # sat tilbage efter testen
    assert all(p["status"] == "discarded" for p in jarvis.selfdev.proposals())


async def test_selftest_respects_budget(jarvis):
    from jarvis.core.selftest import SelfTest
    st = SelfTest(jarvis)
    st.start(limit_usd=0)
    await asyncio.wait_for(st._job, 10)
    assert all(r["result"] == "sprunget over" for r in st.state["rows"])


def test_selftest_and_discard_endpoints(jarvis):
    with TestClient(create_app(jarvis)) as c:
        h = {"Authorization": f"Bearer {jarvis.token}"}
        assert c.get("/api/selftest").status_code == 401
        assert c.get("/api/selftest", headers=h).json()["status"] == "idle"
        p = jarvis.selfdev.propose("x", [{"path": "README.md", "find": "## Skrivebordsprogram (Jarvis.exe)",
                                          "replace": "## Skrivebordsprogram"}])
        assert c.post(f"/api/selfdev/{p['id']}/discard", headers=h).json()["ok"]
        assert c.post(f"/api/selfdev/{p['id']}/discard", headers=h).status_code == 400
