import json

import httpx
import pytest

from jarvis.tools.hue import HueBridge, color_state, rgb_to_xy

LIGHTS = {"1": {"name": "Loftlampe", "state": {"on": False, "bri": 254, "reachable": True}},
          "2": {"name": "Sofalampe", "state": {"on": True, "bri": 127, "reachable": True}}}
GROUPS = {"1": {"name": "Stue", "type": "Room", "lights": ["1", "2"], "state": {"any_on": True}},
          "9": {"name": "Entertainment", "type": "Entertainment", "lights": ["1"]}}
SCENES = {"abc": {"name": "Hygge", "group": "1"}, "def": {"name": "Læs", "group": "1"}}


class FakeBridge:
    def __init__(self, press=True):
        self.press, self.puts = press, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if req.url.host == "discovery.meethue.com":
            return httpx.Response(200, json=[{"id": "x", "internalipaddress": "192.168.1.50"}])
        if req.method == "POST" and p == "/api":
            if not self.press:
                return httpx.Response(200, json=[{"error": {"type": 101, "description": "link button not pressed"}}])
            return httpx.Response(200, json=[{"success": {"username": "u123"}}])
        if req.method == "GET":
            data = {"/api/u123/lights": LIGHTS, "/api/u123/groups": GROUPS, "/api/u123/scenes": SCENES}.get(p)
            return httpx.Response(200, json=data if data is not None else [{"error": {"type": 1, "description": "unauthorized user"}}])
        if req.method == "PUT":
            self.puts.append((p, json.loads(req.content)))
            return httpx.Response(200, json=[{"success": {p: True}}])
        return httpx.Response(404)


@pytest.fixture
def fake():
    return FakeBridge()


@pytest.fixture
def hue(tmp_path, fake):
    return HueBridge(tmp_path, httpx.MockTransport(fake))


async def test_pair_needs_button(tmp_path):
    h = HueBridge(tmp_path, httpx.MockTransport(FakeBridge(press=False)))
    res = await h.pair()
    assert not res["ok"] and res["reason"] == "button" and not h.paired


async def test_pair_and_persist(tmp_path, hue):
    res = await hue.pair()
    assert res == {"ok": True, "ip": "192.168.1.50"}
    again = HueBridge(tmp_path)
    assert again.paired and again.ip == "192.168.1.50"
    again.forget()
    assert not HueBridge(tmp_path).paired


async def test_control_room_light_all_and_scene(hue, fake):
    await hue.pair()
    r = await hue.set("stuen", on=True, brightness=50, color="varm hvid")
    assert r["ok"] and r["target"] == "Stue"
    assert fake.puts[-1] == ("/api/u123/groups/1/action", {"bri": 127, "on": True, "ct": 420})
    r = await hue.set("sofa", on=False)
    assert fake.puts[-1] == ("/api/u123/lights/2/state", {"on": False})
    await hue.set("alle", brightness=0)
    assert fake.puts[-1] == ("/api/u123/groups/0/action", {"on": False})
    r = await hue.set("køkken", on=True)
    assert not r["ok"] and "Stue" in r["rooms"]
    r = await hue.scene("hygge", "stue")
    assert r["ok"] and fake.puts[-1] == ("/api/u123/groups/1/action", {"scene": "abc"})
    ov = await hue.overview()
    assert [x["name"] for x in ov["rooms"]] == ["Stue"] and "Hygge" in ov["scenes"]


async def test_not_paired_error(hue):
    with pytest.raises(RuntimeError, match="ikke forbundet"):
        await hue.overview()


def test_colors():
    assert color_state("blå")["xy"] == rgb_to_xy(0, 60, 255)
    assert color_state("#FF0000")["xy"][0] > 0.6
    with pytest.raises(ValueError):
        color_state("plaid")


async def test_hue_tool_is_green_and_runs(jarvis, tmp_path, fake):
    j = jarvis
    j.hue.transport = httpx.MockTransport(fake)
    await j.hue.pair()
    out = await j.assistant.run_tool("hue_light", {"target": "Stue", "on": "true"})
    assert out["ok"] and fake.puts[-1][1] == {"on": True}


def test_hue_api_routes(jarvis):
    from fastapi.testclient import TestClient
    from jarvis.server.app import create_app
    c = TestClient(create_app(jarvis))
    h = {"Authorization": f"Bearer {jarvis.token}"}
    assert c.get("/api/hue", headers=h).json()["paired"] is False
    assert c.post("/api/hue/pair", json={"ip": "8.8.8.8"}, headers=h).status_code == 400
    assert c.get("/api/hue").status_code == 401


async def test_light_commands_bypass_model(jarvis, fake, providers):
    """Lyskommandoer må ikke gå gennem AI-modellen (den 'lod som om' den slukkede)."""
    jarvis.hue.transport = httpx.MockTransport(fake)
    await jarvis.hue.pair()
    a = jarvis.assistant
    for text, expect in [("sluk stuelyset", {"on": False}), ("Jarvis, tænd lyset i stuen igen", {"on": True}),
                         ("dæmp stuen til 30 %", {"bri": 76, "on": True}), ("sluk alt lys", {"on": False})]:
        before = len(fake.puts)
        r = await a.handle(text)
        assert r.model == "local" and r.tools_used == ["hue_light"], text
        assert len(fake.puts) == before + 1 and fake.puts[-1][1] == expect, text
    assert fake.puts[-1][0] == "/api/u123/groups/0/action"
    r = await a.handle("gør stuen blå")
    assert "blå" in r.text and "xy" in fake.puts[-1][1]
    assert not any(p.calls for p in providers.values() if hasattr(p, "calls"))  # ingen modelkald
    r = await a.handle("sluk computeren")   # ikke et rum -> går videre til modellen
    assert r.tools_used != ["hue_light"]


def test_room_matching():
    from jarvis.tools.hue import _match
    items = {"1": {"name": "Stue lys"}, "2": {"name": "Køkken"}, "3": {"name": "Soveværelse"}}
    assert [_match(n, items) for n in ["stuen", "stuelyset", "køkkenet", "soveværelset", "bad"]] == ["1", "1", "2", "3", None]
