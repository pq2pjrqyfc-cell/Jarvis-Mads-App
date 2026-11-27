"""v0.7: push, Google Kalender, mus/tastatur-agent, stemmeserver, stemme-ID."""
import base64
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient

from jarvis.core.push import PushManager, _pub_bytes, b64u, encrypt, unb64u
from jarvis.security.policy import HARD_RED, Action, Decision, Policy
from jarvis.server.app import create_app
from jarvis.tools.computer_agent import check_action, parse_action
from jarvis.tools.gcal import GoogleCalendar


def _hk(salt, ikm, info, n):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def test_webpush_encryption_roundtrip():
    ua = ec.generate_private_key(ec.SECP256R1()); ua_pub = _pub_bytes(ua.public_key()); auth = b"0123456789abcdef"
    body = encrypt(b'{"title":"Jarvis"}', b64u(ua_pub), b64u(auth))
    salt, idlen = body[:16], body[20]
    as_pub = body[21:21 + idlen]; ct = body[21 + idlen:]
    shared = ua.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = _hk(auth, shared, b"WebPush: info\x00" + ua_pub + as_pub, 32)
    pt = AESGCM(_hk(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(
        _hk(salt, ikm, b"Content-Encoding: nonce\x00", 12), ct, None)
    assert pt == b'{"title":"Jarvis"}\x02'


def test_vapid_and_subscriptions(tmp_path):
    p = PushManager(tmp_path)
    assert len(unb64u(p.public_key)) == 65
    hdr = p.vapid_header("https://web.push.apple.com/abc")
    jwt = hdr.split("t=")[1].split(",")[0]
    claims = json.loads(unb64u(jwt.split(".")[1]))
    assert claims["aud"] == "https://web.push.apple.com" and claims["sub"].startswith("mailto:")
    with pytest.raises(ValueError):
        p.subscribe({"endpoint": "https://evil.example.com/x", "keys": {"p256dh": "a", "auth": "b"}})
    assert p.subscribe({"endpoint": "https://web.push.apple.com/x", "keys": {"p256dh": "a", "auth": "b"}}) == 1
    assert PushManager(tmp_path).public_key == p.public_key  # nøglen genbruges


def test_gcal_needs_config_and_state(tmp_path, monkeypatch):
    g = GoogleCalendar(tmp_path)
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    with pytest.raises(RuntimeError):
        g.auth_url("http://127.0.0.1:1/api/google/callback")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid"); monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "sec")
    url = g.auth_url("http://127.0.0.1:1/api/google/callback")
    assert "calendar.events" in url and "state=" in url
    import asyncio
    with pytest.raises(PermissionError):
        asyncio.run(g.finish("code", "forkert-state", "x"))
    assert g._when("2026-12-24") == {"date": "2026-12-24"}
    assert "dateTime" in g._when("2026-12-24 18:00")


def test_calendar_write_needs_approval_and_delete_pin(jarvis):
    pol, tools = Policy(), {t.name: t for t in jarvis.assistant.tools.all()}
    assert pol.evaluate(Action(tools["gcal_create"].category, "x")).decision == Decision.NEEDS_APPROVAL
    d = pol.evaluate(Action(tools["gcal_delete"].category, "x", reversible=False))
    assert d.decision == Decision.NEEDS_APPROVAL and d.require_pin


def test_desktop_agent_is_red_and_guarded(jarvis):
    t = {t.name: t for t in jarvis.assistant.tools.all()}["computer_agent"]
    assert t.category in HARD_RED
    assert parse_action('blabla {"action": "click", "x": 3, "y": 4} slut')["x"] == 3
    assert check_action({"action": "type", "text": "hemmelig123", "think": "skriv password"})
    assert check_action({"action": "type", "text": "4571 1234 5678 9012"})
    assert check_action({"action": "click", "think": "klik på Betal nu"})
    assert check_action({"action": "type", "text": "Coldplay", "think": "søg efter sangen"}) is None


def _load_server():
    spec = importlib.util.spec_from_file_location("vs", Path("jarvis/voice/server.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def test_voice_server_sentence_split():
    m = _load_server()
    parts = m.split_sentences("Godaften, hr. Lyset er slukket. " + "Meget lang sætning, " * 30 + "slut.")
    assert parts[0].startswith("Godaften") and all(len(p) <= 230 for p in parts)


def test_tts_and_stt_fallback_without_voice_server(jarvis):
    c, h = TestClient(create_app(jarvis)), {"Authorization": f"Bearer {jarvis.token}"}
    info = c.get("/api/tts/info", headers=h).json()
    assert info["engine"] in ("piper", "browser") and info["voice_server"] is None
    assert c.post("/api/stt", headers=h, content=b"xx").status_code == 503


async def test_unknown_voice_is_guest_when_strict(jarvis, providers):
    jarvis.settings.update(voice_id_strict=True)
    c, h = TestClient(create_app(jarvis)), {"Authorization": f"Bearer {jarvis.token}"}
    for p in providers.values():
        if hasattr(p, "script"):
            p.script = ['<tool>{"name": "memory_remember", "args": {"text": "x"}}</tool>', "ok"]
    r = c.post("/api/chat", headers=h, json={"text": "sluk alt", "voice_ticket": "0.9999999999.forfalsket"}).json()
    assert jarvis.assistant.guest is True
    r2 = c.post("/api/chat", headers=h, json={"text": "hej"}).json()  # skrevet tekst = ejeren
    assert jarvis.assistant.guest is False
