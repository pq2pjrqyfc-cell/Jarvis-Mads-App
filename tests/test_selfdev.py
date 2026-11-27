"""Selvudvikling: Jarvis kan foreslå og anvende ændringer i sin egen kode, men kun under kontrol."""
import asyncio
from pathlib import Path

import pytest

from jarvis.security.policy import HARD_RED, Action, Decision, Policy
from jarvis.selfdev import SelfDev, check_writable
from jarvis.tools.registry import ToolRegistry
from jarvis import selfdev as selfdev_mod


def _project(tmp_path: Path, passing: bool = True) -> Path:
    root = tmp_path / "proj"
    (root / "jarvis" / "security").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "jarvis" / "__init__.py").write_text("")
    (root / "jarvis" / "hilsen.py").write_text('def hilsen():\n    return "hej"\n', encoding="utf-8")
    (root / "jarvis" / "security" / "policy.py").write_text("X = 1\n")
    (root / "tests" / "test_x.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
        "from jarvis.hilsen import hilsen\n\ndef test_hilsen():\n    assert hilsen().startswith('hej')\n",
        encoding="utf-8")
    return root


def test_secrets_data_and_escapes_are_rejected_but_all_code_is_writable(tmp_path):
    # v0.8 (Mads' ønske): Jarvis må foreslå ændringer i ALT sin kode og sine dokumenter. Beskyttelsen er PIN +
    # sandkasse-tests + backup. Nøgler, data, stier ud af mappen og programmer er stadig udelukket.
    root = _project(tmp_path)
    for bad in ("config/secrets.env", "data/memory/x.md", ".git/config", "../evil.py", "C:/x.py", "jarvis/x.exe",
                ".env", "config/my_secret.yaml"):
        with pytest.raises(PermissionError):
            check_writable(bad, root)
    for ok in ("jarvis/hilsen.py", "tests/test_ny.py", "tests/test_x.py", "jarvis/security/policy.py",
               "jarvis/selfdev.py", "docs/README.md", "README.md", "start_jarvis.bat", "pyproject.toml"):
        assert check_writable(ok, root) == ok
    from jarvis.selfdev import is_sensitive
    assert is_sensitive("jarvis/security/policy.py") and is_sensitive("tests/test_x.py")
    assert not is_sensitive("ui/avatar.js")


def test_propose_does_not_touch_running_code(tmp_path):
    root = _project(tmp_path)
    sd = SelfDev(tmp_path / "data", root)
    r = sd.propose("Venligere hilsen", [{"path": "jarvis/hilsen.py", "find": '"hej"', "replace": '"hej hr."'}])
    assert "hej hr." in r["diff_preview"]
    assert '"hej"' in (root / "jarvis/hilsen.py").read_text()  # uændret indtil godkendt
    with pytest.raises(ValueError):
        sd.propose("x", [{"path": "jarvis/hilsen.py", "find": "findes ikke", "replace": "y"}])


def test_apply_runs_tests_and_rollback(tmp_path):
    root = _project(tmp_path)
    sd = SelfDev(tmp_path / "data", root)
    pid = sd.propose("Venligere", [{"path": "jarvis/hilsen.py", "find": '"hej"', "replace": '"hej hr."'}])["id"]
    res = asyncio.run(sd.apply(pid))
    assert res["ok"], res
    assert "hej hr." in (root / "jarvis/hilsen.py").read_text()
    assert sd.rollback(pid)["ok"]
    assert '"hej"' in (root / "jarvis/hilsen.py").read_text()


def test_failing_tests_change_nothing(tmp_path):
    root = _project(tmp_path)
    sd = SelfDev(tmp_path / "data", root)
    pid = sd.propose("Ødelæg", [{"path": "jarvis/hilsen.py", "find": '"hej"', "replace": '"farvel"'}])["id"]
    res = asyncio.run(sd.apply(pid))
    assert not res["ok"]
    assert '"hej"' in (root / "jarvis/hilsen.py").read_text()
    assert sd.proposals()[0]["status"] == "tests_failed"


def test_outdated_proposal_is_refused(tmp_path):
    root = _project(tmp_path)
    sd = SelfDev(tmp_path / "data", root)
    pid = sd.propose("x", [{"path": "jarvis/hilsen.py", "find": '"hej"', "replace": '"hej!"'}])["id"]
    (root / "jarvis/hilsen.py").write_text('def hilsen():\n    return "hej igen"\n')
    with pytest.raises(RuntimeError):
        asyncio.run(sd.apply(pid))


def test_apply_is_red_and_needs_pin(tmp_path):
    assert "self_modify" in HARD_RED
    reg = ToolRegistry()
    selfdev_mod.register(reg, SelfDev(tmp_path / "data", _project(tmp_path)))
    pol = Policy()
    cat = {t.name: t.category for t in reg.all()}
    res = pol.evaluate(Action(cat["code_apply"], "code_apply"))
    assert res.decision == Decision.NEEDS_APPROVAL and res.require_pin
    with pytest.raises(PermissionError):
        pol.grant("self_modify")  # kan aldrig gives stående tilladelse
    assert pol.evaluate(Action(cat["code_read"], "code_read")).decision == Decision.ALLOW
    assert pol.evaluate(Action(cat["code_propose"], "code_propose")).decision == Decision.ALLOW


def test_selfdev_api_requires_pin(jarvis):
    from fastapi.testclient import TestClient
    from jarvis.server.app import create_app
    c, h = TestClient(create_app(jarvis)), {"Authorization": f"Bearer {jarvis.token}"}
    assert c.get("/api/selfdev", headers=h).status_code == 200
    assert c.post("/api/selfdev/x/apply", headers=h, json={"pin": "1234"}).status_code == 403  # ingen PIN sat
    assert c.post("/api/selfdev/x/apply", json={}).status_code == 401
    assert any(t.name == "code_apply" for t in jarvis.assistant.tools.all())


def test_tolerant_find_and_line_numbers(tmp_path):
    root = _project(tmp_path)
    sd = SelfDev(tmp_path / "data", root)
    src = (root / "jarvis/hilsen.py").read_text()
    first = src.splitlines()[0]
    # modellen kopierer linjenummer + ekstra mellemrum for enden
    r = sd.propose("x", [{"path": "jarvis/hilsen.py", "find": f"    1  {first}   ", "replace": first + "  # ok"}])
    assert "# ok" in r["diff_preview"]


def test_code_search_finds_text(tmp_path):
    root = _project(tmp_path)
    sd = SelfDev(tmp_path / "data", root)
    hits = sd.search("def hilsen")
    assert hits and hits[0].startswith("jarvis/hilsen.py:")
