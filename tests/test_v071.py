"""v0.7.1: Jarvis kender sin egen krop, og ønsker om at ændre sig selv går til kode-modellen."""
from pathlib import Path

import pytest

from jarvis.models.router import classify
from jarvis.personality import system_prompt


def test_persona_knows_it_has_a_face_and_mouth():
    p = system_prompt("Mads", "", "")
    assert "ui/avatar.js" in p and "IKKE bare en tekst-AI" in p


def test_self_change_requests_are_code_tasks():
    for t in ["Kan du gøre så din mund bevæger sig bedre synkroniseret med lyden?",
              "Jeg vil gerne have at du kan rette de her ting selv",
              "Kan du ændre det, tak", "Lav læbesynk bedre"]:
        assert classify(t).kind == "code", t
    assert classify("Hvad er klokken").kind != "code"


def test_lip_sync_compensates_speaker_latency():
    js = (Path(__file__).resolve().parents[1] / "ui" / "voice.js").read_text(encoding="utf-8")
    assert "outputLatency" in js and "src.start(t0)" in js and "gotBoundary" in js


def test_voice_install_pins_pyav():
    bat = (Path(__file__).resolve().parents[1] / "scripts" / "install_voice.bat").read_text(encoding="utf-8")
    assert '"av<15"' in bat


@pytest.mark.asyncio
async def test_router_pauses_model_that_requires_payment(tmp_path, providers):
    from jarvis.models.providers import ProviderError
    from jarvis.models.router import ModelRouter, UsageLedger
    from .conftest import make_cfg
    cfg = make_cfg(tmp_path)
    r = ModelRouter(cfg.models, providers, cfg.budget, UsageLedger(tmp_path / "u.jsonl"))
    q = "Hvad synes du om vejret?"
    providers["cheap"].script = [ProviderError("ollama_cloud 402: Add usage credits or subscribe")]
    c1 = await r.complete("s", [{"role": "user", "content": q}], classify(q))
    assert c1.model_id == "mid/b"
    calls = len(providers["cheap"].calls) if hasattr(providers["cheap"], "calls") else None
    c2 = await r.complete("s", [{"role": "user", "content": q}], classify(q))
    assert c2.model_id == "mid/b"                         # betalingskrævende model springes over
    if calls is not None:
        assert len(providers["cheap"].calls) == calls     # og kaldes ikke igen

def test_3d_head_is_optional_and_dots_stay():
    root = Path(__file__).resolve().parents[1]
    app = (root / "ui" / "app.js").read_text(encoding="utf-8")
    assert 'localStorage.getItem("jarvis_face") || "dots"' in app      # prikker er standard
    assert "avatar.hideFace = false" in app                              # fejl -> tilbage til prikkerne
    assert (root / "ui" / "avatar.js").exists() and "hideFace" in (root / "ui" / "avatar.js").read_text(encoding="utf-8")
    assert "ui/assets/avatar3d/" in (root / ".gitignore").read_text(encoding="utf-8")  # ansigtet er privat
