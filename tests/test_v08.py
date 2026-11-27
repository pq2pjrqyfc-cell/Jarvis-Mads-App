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


def test_file_requests_go_to_code_models():
    # 10-test 27-11: "kommentar i sysstats.py" o.l. gik til gemma3:4b, som opfandt forslags-id'er
    from jarvis.models.router import classify
    for t in ("Tilføj en kommentar øverst i jarvis/core/sysstats.py", "Ret en stavefejl i README.md",
              "Gør scrollbaren 10px i ui/style.css", "Tilføj en REM-linje i start_jarvis.bat",
              "Lav en docstring i store.py", "Tilføj et punkt i CHANGELOG"):
        assert classify(t).kind == "code", t
    assert classify("hvad skal jeg have til aftensmad").kind != "code"


def test_invented_proposal_is_retried_and_never_shown(jarvis, providers):
    import asyncio
    # første model (chat-profil) opfinder et id; den stærke model gør det også -> ærlig besked i stedet
    for k in ("local", "cheap", "mid"):
        providers[k].script = ["Forslaget er oprettet med id 20261127-225724-e973."]
    providers["strong"].script = ["Forslag 20261127-111111-abcd er lavet i koden."]
    r = asyncio.run(jarvis.assistant.handle("Kan du gøre hilsenen venligere?"))
    assert "20261127" not in r.text and "intet er ændret" in r.text
    assert providers["strong"].calls, "skulle prøve igen med en kodestærk model"


def test_real_answers_are_untouched(jarvis, providers):
    import asyncio
    for k in ("local", "cheap", "mid"):
        providers[k].script = ["Det bliver solskin i morgen, hr."]
    r = asyncio.run(jarvis.assistant.handle("hvordan bliver vejret"))
    assert r.text == "Det bliver solskin i morgen, hr."


def test_old_half_dollar_budget_is_migrated_once(tmp_path, providers):
    import json
    from tests.conftest import make_cfg
    from jarvis.core.factory import build
    (tmp_path / "settings.json").write_text(json.dumps({"daily_budget_usd": 0.5}), encoding="utf-8")
    j = build(make_cfg(tmp_path), providers)
    assert j.settings.get("daily_budget_usd") == 0.6
    j.settings.update(daily_budget_usd=0.4)          # senere valg bliver ikke overskrevet
    j2 = build(make_cfg(tmp_path), providers)
    assert j2.settings.get("daily_budget_usd") == 0.4


def test_voice_store_finish_removes_outliers_and_sets_threshold(tmp_path):
    np = __import__("pytest").importorskip("numpy")
    from jarvis.voice.server import VoiceStore
    rng = np.random.default_rng(1)
    me = rng.normal(size=256)
    st = VoiceStore(tmp_path / "v.npy")
    for k in range(7):
        st.enroll(me + rng.normal(scale=0.3, size=256), reset=(k == 0))
    st.enroll(rng.normal(size=256))                   # en fremmed / støj
    r = st.finish()
    assert r["ok"] and r["samples"] == 7 and r["removed"] == 1 and 0.62 <= r["threshold"] <= 0.82
    assert st.score(me) > r["threshold"]


def test_code_task_on_cheap_fallback_cannot_claim_it_changed_files(jarvis, providers):
    import asyncio
    # 27-11 modeltest: budget brugt -> lokal model svarede "Jeg har tilføjet kommentaren i README.md" (usandt)
    for p in providers.values():
        if hasattr(p, "script"):
            p.script = ["Jeg har tilføjet en kommentar øverst i README.md."] * 3
    r = asyncio.run(jarvis.assistant.handle("Foreslå en kommentar i README.md"))
    assert "har tilføjet" not in r.text and "intet er ændret" in r.text
