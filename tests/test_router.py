import pytest

from jarvis.models.router import ModelRouter, UsageLedger, classify
from jarvis.config import Budget
from jarvis.models.providers import ProviderError

from .conftest import make_cfg


def router(tmp_path, providers, **budget):
    cfg = make_cfg(tmp_path, **budget)
    return ModelRouter(cfg.models, providers, cfg.budget, UsageLedger(tmp_path / "u.jsonl"))


def test_classify():
    assert classify("hej").kind == "simple"
    assert classify("Hvad synes du om vejret i morgen?").kind == "chat"
    assert classify("Lav en grundig analyse af min økonomi").kind == "complex"
    assert classify("Skriv en python funktion").kind == "code"


def test_cheapest_sufficient_model(tmp_path, providers):
    r = router(tmp_path, providers)
    assert r.candidates(classify("hej"))[0].id == "local/x"
    assert r.candidates(classify("Hvad synes du om vejret?"))[0].id == "cheap/a"
    assert r.candidates(classify("skriv python kode"))[0].id == "strong/c"
    assert r.candidates(classify("x"))[-1].id == "offline/echo"


@pytest.mark.asyncio
async def test_fallback_on_error(tmp_path, providers):
    providers["cheap"].script = [ProviderError("429 rate limit")]
    r = router(tmp_path, providers)
    c = await r.complete("s", [{"role": "user", "content": "Hvad synes du om vejret?"}], classify("Hvad synes du om vejret?"))
    assert c.model_id == "mid/b"
    assert r.ledger.summary()["calls"] == 1


@pytest.mark.asyncio
async def test_over_budget_only_free_models(tmp_path, providers):
    r = router(tmp_path, providers, daily_usd=0.0001)
    r.ledger.add("cheap/a", "chat", 1.0, 1, 1)
    st = r.budget_status()
    assert st["over_budget"]
    ids = [m.id for m in r.candidates(classify("skriv python kode"))]
    assert "strong/c" not in ids and "local/x" in ids


def test_unavailable_provider_skipped(tmp_path, providers):
    providers["cheap"]._avail = False
    r = router(tmp_path, providers)
    assert r.candidates(classify("Hvad synes du om vejret?"))[0].id == "mid/b"


async def test_empty_reply_falls_back(tmp_path, providers):
    from jarvis.models.router import ModelRouter, UsageLedger, classify
    from tests.conftest import make_cfg
    cfg = make_cfg(tmp_path)
    providers["local"].script = ["   "]
    providers["cheap"].script = ["Hej"]
    r = ModelRouter(cfg.models, providers, cfg.budget, UsageLedger(tmp_path / "u.jsonl"))
    c = await r.complete("s", [{"role": "user", "content": "hej"}], classify("hej"))
    assert c.text == "Hej" and c.model_id != "local/x"


def test_openai_reasoning_models_get_headroom():
    from jarvis.models.providers import _reasoning_model
    assert _reasoning_model("gpt-5-mini") and _reasoning_model("o4-mini")
    assert not _reasoning_model("gpt-4o-mini") and not _reasoning_model("gpt-5-chat-latest")
