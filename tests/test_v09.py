"""v0.9: ideer fra andre open source-assistenter (MCP, selvdiagnose, prompt-cache, Claude Code, forslag)."""
import asyncio
import json
import sys
from pathlib import Path

from jarvis.models.providers import anthropic_system
from jarvis.security.policy import Action, Decision, Policy
from jarvis.tools import mcp
from jarvis.tools.registry import ToolRegistry

HERE = Path(__file__).resolve().parent


def test_mcp_server_tools_are_registered_and_callable(tmp_path):
    cfg = tmp_path / "mcp.json"
    cfg.write_text(json.dumps({"servers": {"Test Srv": {"command": sys.executable,
                                                        "args": [str(HERE / "fake_mcp_server.py")], "risk": "green"}}}))
    reg = ToolRegistry()
    servers = mcp.load(reg, cfg)
    try:
        t = reg.get("mcp_test_srv_echo")
        assert t and t.category == "mcp_read" and t.params == {"text": "string"}
        assert asyncio.run(t.handler({"text": "hej"}))["result"] == "ekko: hej"
    finally:
        for s in servers:
            s.stop()


def test_mcp_actions_need_approval_and_broken_config_is_ignored(tmp_path):
    p = Policy()
    assert p.evaluate(Action("mcp_action", "x")).decision == Decision.NEEDS_APPROVAL
    assert p.evaluate(Action("mcp_read", "x")).decision == Decision.ALLOW
    bad = tmp_path / "mcp.json"
    bad.write_text("{ikke json")
    assert mcp.load(ToolRegistry(), bad) == []
    bad.write_text(json.dumps({"servers": {"x": {"command": "findes-ikke-123"}}}))
    assert mcp.load(ToolRegistry(), bad) == []


def test_anthropic_system_prompt_is_cached():
    sysp = "persona " * 600 + "\nRelevant hukommelse om brugeren:\nMads kan lide kaffe"
    blocks = anthropic_system(sysp)
    assert blocks[0]["cache_control"] == {"type": "ephemeral"} and "kaffe" in blocks[1]["text"]
    assert anthropic_system("kort") == "kort"


def test_diagnose_tool_reports_problems(jarvis):
    t = jarvis.assistant.tools.get("system_diagnose")
    assert t and t.category == "status"
    jarvis.assistant.policy.kill_switch = True
    rep = asyncio.run(t.handler({}))
    jarvis.assistant.policy.kill_switch = False
    assert any("Nødstop" in p for p in rep["problems"]) and "system" in rep and "budget" in rep


def test_claude_code_needs_approval_and_explains_install(jarvis, monkeypatch):
    from jarvis.tools import claude_code
    t = jarvis.assistant.tools.get("claude_code")
    assert jarvis.assistant.policy.evaluate(Action(t.category, "x")).decision == Decision.NEEDS_APPROVAL
    monkeypatch.setattr(claude_code, "find_claude", lambda: None)
    r = asyncio.run(t.handler({"task": "Tilføj en knap"}))
    assert "ikke installeret" in r["error"] and "npm install" in r["how"]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x"); monkeypatch.setenv("OPENAI_API_KEY", "y")
    env = claude_code.clean_env()
    assert "ANTHROPIC_API_KEY" not in env and "OPENAI_API_KEY" not in env


def test_claude_code_backup_skips_secrets(tmp_path):
    from jarvis.tools.claude_code import backup
    (tmp_path / "jarvis").mkdir(); (tmp_path / "config").mkdir()
    (tmp_path / "jarvis" / "a.py").write_text("x"); (tmp_path / "config" / "secrets.env").write_text("KEY=1")
    import zipfile
    names = zipfile.ZipFile(backup(tmp_path, tmp_path / "b")).namelist()
    assert "jarvis/a.py" in names and not any("secrets" in n for n in names)


def test_only_propose_blocks_auto_apply():
    from jarvis.core.assistant import _ONLY_PROPOSE as R
    for t in ("Foreslå en kommentar i README.md – anvend ikke", "lav kun et forslag til style.css",
              "foreslå en ændring, men læg den ikke ind", "propose it but don't apply"):
        assert R.search(t), t
    for t in ("ret fejlen i style.css", "gør scrollbaren tyndere"):
        assert not R.search(t), t


def test_no_auto_flag_refuses_auto_apply(tmp_path, monkeypatch):
    from jarvis.selfdev import SelfDev, register
    import tests.test_selfdev as ts
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    root = ts._project(tmp_path)
    sd = SelfDev(tmp_path / "data", root); sd.auto_enabled = lambda: True
    reg = ToolRegistry(); register(reg, sd); reg.no_auto = True
    pid = sd.propose("x", [{"path": "jarvis/hilsen.py", "find": '"hej"', "replace": '"hej hr."'}])["id"]
    assert "kun om et forslag" in asyncio.run(reg.get("code_apply_auto").handler({"id": pid}))["error"]
