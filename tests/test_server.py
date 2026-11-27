from fastapi.testclient import TestClient

from jarvis.server.app import create_app


def client(j):
    return TestClient(create_app(j)), {"Authorization": f"Bearer {j.token}"}


def test_auth_required(jarvis):
    c, h = client(jarvis)
    assert c.post("/api/chat", json={"text": "status"}).status_code == 401
    assert c.post("/api/chat", json={"text": "status"}, headers=h).status_code == 200
    assert c.get("/").status_code == 200 and c.get("/ui/avatar.js").status_code == 200


def test_memory_api_and_status(jarvis):
    c, h = client(jarvis)
    e = c.post("/api/memory", json={"text": "Mads kan lide jazz", "section": "Preferences"}, headers=h).json()
    assert c.get("/api/memory?q=jazz", headers=h).json()[0]["id"] == e["id"]
    assert c.delete(f"/api/memory/{e['id']}", headers=h).json()["ok"]
    s = c.get("/api/status", headers=h).json()
    assert s["audit_ok"] and "memory_search" in s["tools"]


def test_pin_kill_switch_and_grants(jarvis):
    c, h = client(jarvis)
    assert c.post("/api/security/grant", json={"category": "send_email", "enabled": True}, headers=h).status_code == 403
    assert c.post("/api/security/pin", json={"new_pin": "2468"}, headers=h).status_code == 200
    assert c.post("/api/security/pin", json={"new_pin": "1111"}, headers=h).status_code == 403
    assert c.post("/api/security/grant", json={"category": "payment", "enabled": True, "pin": "2468"}, headers=h).status_code == 400
    assert c.post("/api/security/grant", json={"category": "send_email", "enabled": True, "pin": "2468"}, headers=h).status_code == 200
    assert c.post("/api/security/kill", json={"enabled": True}, headers=h).json()["kill_switch"]
    assert c.post("/api/security/kill", json={"enabled": False}, headers=h).status_code == 403
    assert not c.post("/api/security/kill", json={"enabled": False, "pin": "2468"}, headers=h).json()["kill_switch"]
    assert (jarvis.security_file).exists()


def test_websocket_requires_token(jarvis):
    c, _ = client(jarvis)
    with c.websocket_connect(f"/ws?token={jarvis.token}") as ws:
        assert ws.receive_json()["kind"] == "state"
