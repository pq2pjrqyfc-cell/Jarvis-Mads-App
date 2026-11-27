"""v1.1: Opgaver-fanen (start fra knappen virkede ikke), skills, flere værktøjer og flere modeller."""
import time

import pytest
from fastapi.testclient import TestClient

from jarvis import skills as sk
from jarvis.config import EXAMPLE_CONFIG, load_config
from jarvis.server.app import create_app
from jarvis.tools import extras


def _wait(c, h, tid, status, n=60):
    for _ in range(n):
        t = next(x for x in c.get("/api/tasks", headers=h).json() if x["id"] == tid)
        if t["status"] == status:
            return t
        time.sleep(0.05)
    return t


# ---------- Opgaver ----------
def test_start_task_from_tasks_tab(jarvis):
    """Fejlen: 'Start' i Opgaver gav 'There is no current event loop' og efterlod en spøgelsesopgave."""
    with TestClient(create_app(jarvis)) as c:
        h = {"Authorization": f"Bearer {jarvis.token}"}
        r = c.post("/api/tasks", json={"goal": "find de 3 bedste robotstøvsugere"}, headers=h)
        assert r.status_code == 200, r.text
        t = _wait(c, h, r.json()["id"], "done")
        assert t["status"] == "done" and t["result"]
        # kør igen, slet og ryd færdige
        r2 = c.post(f"/api/tasks/{t['id']}/retry", headers=h)
        assert r2.status_code == 200
        _wait(c, h, r2.json()["id"], "done")
        assert c.post(f"/api/tasks/{t['id']}/delete", headers=h).json()["ok"]
        assert c.post("/api/tasks/clear", headers=h).json()["removed"] >= 1
        assert c.get("/api/tasks", headers=h).json() == []


def test_ghost_running_task_becomes_interrupted(jarvis):
    tm = jarvis.tasks
    tm.tasks["x1"] = {"id": "x1", "goal": "spøgelse", "status": "running", "created": time.time(),
                      "updated": time.time(), "steps": [], "result": None, "model": None, "awaiting": None,
                      "messages": []}
    t = next(x for x in tm.list() if x["id"] == "x1")
    assert t["status"] == "interrupted" and "Genoptag" in t["result"]
    with pytest.raises(RuntimeError):
        tm.tasks["x1"]["status"] = "running"
        tm._running["x1"] = type("J", (), {"done": lambda self: False})()
        tm.delete("x1")


# ---------- skills ----------
def test_builtin_skills_load_and_match(jarvis):
    lib = jarvis.assistant.skills
    for name in ("python-expert", "app-development", "web-development", "self-improvement", "hud-design",
                 "deep-research"):
        assert name in lib.skills, name
    assert lib.match("kan du rette denne python traceback")[0].name == "python-expert"
    assert "hud-design" in [s.name for s in lib.match("gør HUD'en flottere")]
    p = jarvis.assistant.system_prompt("lav HUD'en pænere med en ny farve")
    assert "Aktiv skill 'hud-design'" in p and "Dine skills" in p
    assert "Aktiv skill" not in jarvis.assistant.system_prompt("hej")


async def test_skill_create_and_taint_block(jarvis):
    reg = jarvis.assistant.tools
    out = await reg.get("skill_create").handler({"name": "excel-rapporter", "description": "Lav Excel-rapporter",
                                                 "text": "Brug openpyxl.", "triggers": "excel, regneark"})
    assert out["ok"] and (jarvis.cfg.data_dir / "skills" / "excel-rapporter" / "SKILL.md").exists()
    assert jarvis.assistant.skills.match("lav et regneark")[0].name == "excel-rapporter"
    with pytest.raises(ValueError):
        jarvis.assistant.skills.create("python-expert", "x", "y")      # indbygget kan ikke overskrives
    with pytest.raises(ValueError):
        jarvis.assistant.skills.create("Dårligt Navn!", "x", "y")
    reg.tainted = True
    assert "error" in await reg.get("skill_create").handler({"name": "ond", "description": "x", "text": "y"})
    reg.tainted = False
    # frontmatter kan ikke smugles ind via linjeskift
    s = jarvis.assistant.skills.create("test-x", "a\nname: hacket", "body", "x\ny")
    assert s.name == "test-x" and "hacket" in s.description


def test_parse_rejects_bad_frontmatter():
    assert sk.parse("ingen frontmatter") is None
    assert sk.parse("---\nname: ../evil\n---\nx") is None


# ---------- værktøjer ----------
def test_tool_count_grew(jarvis):
    assert len(jarvis.assistant.tools.all()) >= 55


def test_calculate_safe():
    assert extras.calculate("17.5% af 2300".replace(" af ", "*")) == 402.5
    assert extras.calculate("sqrt(16) + 2^3") == 12
    assert extras.calculate("10,5 * 2") == 21
    for bad in ("__import__('os')", "open('x')", "().__class__", "9**99999"):
        with pytest.raises(Exception):
            extras.calculate(bad)


def test_units_dates_text_password():
    assert extras.convert_units(10, "km", "mi") == pytest.approx(6.213712, rel=1e-5)
    assert extras.convert_units(100, "°C", "F") == 212
    assert extras.convert_units(3, "dl", "ml") == 300
    with pytest.raises(ValueError):
        extras.convert_units(1, "kg", "km")
    d = extras.date_calc("24-12-2026", "31-12-2026", 7)
    assert d["ugedag"] == "torsdag" and d["dage_imellem"] == 7 and d["plus_dage"] == "2026-12-31"
    assert extras.text_stats("Hej. Jeg er Jarvis!")["sætninger"] == 2
    pw = extras.password(24)
    assert len(pw) == 24 and any(c.isdigit() for c in pw)


def test_python_run_sandbox():
    assert extras.python_run("print(sum(range(10)))")["output"].strip() == "45"
    assert "error" in extras.python_run("import os\nprint(os.listdir())")
    assert "error" in extras.python_run("open('x','w')")
    assert "error" in extras.python_run("while True: pass", timeout=1)


async def test_risky_tools_need_permission(jarvis):
    from jarvis.security.policy import DEFAULT_CATEGORY_RISK, Risk
    assert DEFAULT_CATEGORY_RISK["code_exec"] == Risk.YELLOW
    cats = {t.name: t.category for t in jarvis.assistant.tools.all()}
    assert cats["python_run"] == "code_exec" and cats["clipboard_write"] == "computer_control"
    assert cats["weather"] == "research" and cats["clipboard_read"] == "read_file"  # data udefra -> <untrusted>


# ---------- modeller ----------
def test_example_has_more_models():
    cfg = load_config(EXAMPLE_CONFIG)
    assert len(cfg.models) >= 18
    ids = {m.id for m in cfg.models}
    assert {"anthropic/opus", "gemini/pro", "openai/gpt5", "local/qwen3"} <= ids
    assert cfg.models[-1].provider == "offline"


def test_user_config_gets_new_models(tmp_path, monkeypatch):
    import jarvis.config as jc
    user = tmp_path / "jarvis.yaml"
    user.write_text("owner: Mads\nmodels:\n  - {id: 'local/gemma3-4b', provider: ollama, model: 'gemma3:4b', tier: 1, "
                    "in_per_mtok: 0, out_per_mtok: 0, caps: [chat]}\n  - {id: 'offline/echo', provider: offline, "
                    "model: offline, tier: 0, in_per_mtok: 0, out_per_mtok: 0, caps: [chat]}\n", encoding="utf-8")
    cfg = jc.load_config(user, data_dir=tmp_path)
    ids = [m.id for m in cfg.models]
    assert ids[0] == "local/gemma3-4b" and ids[-1] == "offline/echo" and "anthropic/opus" in ids
    assert ids.count("local/gemma3-4b") == 1
    user.write_text(user.read_text().replace("owner: Mads", "owner: Mads\nauto_add_models: false"), encoding="utf-8")
    assert len(jc.load_config(user, data_dir=tmp_path).models) == 2


def test_unpulled_ollama_model_is_skipped():
    from jarvis.models.providers import OllamaProvider
    p = OllamaProvider()
    p._models = {"gemma3:4b", "llama3.2:latest"}
    assert p.has_model("gemma3:4b") and p.has_model("llama3.2") and not p.has_model("qwen3:8b")
    p._models = set()
    assert p.has_model("hvad-som-helst")
