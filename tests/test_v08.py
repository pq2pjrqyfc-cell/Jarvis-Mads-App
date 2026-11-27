"""v0.8: filer i hukommelsen, ingen tegngrænse, selvudvikling på alle filer, systemstatus, hurtig mobil-opdatering."""
import base64

from fastapi.testclient import TestClient

from jarvis.server.app import create_app


def _c(jarvis):
    return TestClient(create_app(jarvis)), {"Authorization": f"Bearer {jarvis.token}"}


def test_memory_file_upload_is_used_in_context(jarvis):
    c, h = _c(jarvis)
    r = c.post("/api/memory/files", headers=h, json={"name": "Om mig.md", "text": "# Om Mads\n\nJeg elsker kaffe uden mælk.\n\nMin hund hedder Bølle."})
    assert r.status_code == 200 and r.json()["name"] == "Om mig.md"
    assert [f["name"] for f in c.get("/api/memory/files", headers=h).json()] == ["Om mig.md"]
    ctx = jarvis.assistant.memory.context_for("hvad hedder min hund")
    assert "Bølle" in ctx and "kaffe" in ctx                    # "altid med" -> hele filen kommer med
    c.post("/api/memory/files/Om mig.md/always?on=false", headers=h)
    ctx = jarvis.assistant.memory.context_for("hvad hedder min hund")
    assert "Bølle" in ctx                                       # findes stadig via søgning
    assert c.delete("/api/memory/files/Om mig.md", headers=h).json()["ok"]
    assert c.get("/api/memory/files", headers=h).json() == []
    assert any(jarvis.assistant.memory.root.joinpath(".trash").iterdir())   # aldrig slettet helt


def test_memory_file_name_cannot_escape_folder(jarvis):
    c, h = _c(jarvis)
    r = c.post("/api/memory/files", headers=h, json={"name": "../../config/secrets.env", "text": "x"})
    assert r.status_code == 200 and "/" not in r.json()["name"] and r.json()["name"].endswith(".md")
    assert (jarvis.assistant.memory.files_dir / r.json()["name"]).exists()


def test_memory_file_rejects_unknown_binary(jarvis):
    c, h = _c(jarvis)
    r = c.post("/api/memory/files", headers=h, json={"name": "x.exe", "data_b64": base64.b64encode(b"MZ").decode()})
    assert r.status_code == 400


async def test_very_long_message_is_accepted(jarvis):
    r = await jarvis.assistant.handle("Her er mine noter: " + "abc " * 30000)
    assert "for lang" not in r.text


def test_system_stats_endpoint(jarvis):
    from fastapi.testclient import TestClient
    from jarvis.server.app import create_app
    c, h = TestClient(create_app(jarvis)), {"Authorization": f"Bearer {jarvis.token}"}
    assert c.get("/api/system/stats").status_code == 401
    s = c.get("/api/system/stats", headers=h).json()
    assert {"cpu", "ram", "disk", "gpus", "models"} <= set(s)


def test_nvidia_smi_parsing(monkeypatch):
    from jarvis.core import sysstats
    monkeypatch.setattr(sysstats.shutil, "which", lambda n: __file__)
    monkeypatch.setattr(sysstats, "_run", lambda cmd, timeout=3: "0, NVIDIA GeForce RTX 4070, 37, 7900, 12282, 61, 118.50, 40\n")
    g = sysstats.gpus()[0]
    assert g["name"] == "RTX 4070" and g["util"] == 37 and g["mem_total"] == 12282 and g["power"] == 118.5


def test_themed_scrollbar_and_stats_ui():
    from pathlib import Path
    ui = Path(__file__).resolve().parents[1] / "ui"
    css = (ui / "style.css").read_text(encoding="utf-8")
    assert "::-webkit-scrollbar-thumb" in css and "scrollbar-color" in css
    html = (ui / "index.html").read_text(encoding="utf-8")
    assert 'id="hudstats"' in html and 'id="sysstats"' in html
