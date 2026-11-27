"""v0.6: samlet dagsbudget, baggrundsopgaver husker samtalen."""
import asyncio

from fastapi.testclient import TestClient

from jarvis.core.tasks import is_vague, last_request
from jarvis.models.router import TaskProfile
from jarvis.server.app import create_app


def test_default_daily_budget_is_60_cents(jarvis):
    # Mads hævede selv dagsloftet fra $0.50 til $0.60 (27-11-2026)
    assert jarvis.assistant.router.budget.daily_usd == 0.6
    assert jarvis.settings.get("daily_budget_usd") == 0.6


async def test_paid_models_skipped_when_call_would_exceed_budget(jarvis, providers):
    r = jarvis.assistant.router
    r.ledger.add("strong/c", "chat", 0.599, 0, 0)  # næsten hele dagsbudgettet brugt
    comp = await r.complete("sys", [{"role": "user", "content": "hej"}], TaskProfile("code", 2, ("chat", "code")),
                            max_tokens=4000)
    assert comp.model_id == "local/x"  # kun gratis model
    assert not providers["strong"].calls


def test_raise_budget_needs_pin(jarvis):
    c, h = TestClient(create_app(jarvis)), {"Authorization": f"Bearer {jarvis.token}"}
    jarvis.assistant.pin.set_pin("4321")
    assert c.post("/api/settings", headers=h, json={"daily_budget_usd": 2}).status_code == 403
    assert c.post("/api/settings", headers=h, json={"daily_budget_usd": 0.3}).status_code == 200  # sænke må man
    assert jarvis.assistant.router.budget.daily_usd == 0.3
    assert c.post("/api/settings", headers=h, json={"daily_budget_usd": 0.5, "pin": "4321"}).status_code == 200
    assert jarvis.assistant.router.budget.daily_usd == 0.5


def test_vague_goal_detection():
    for g in ("start en baggrundsopgave", "det har jeg lige fortalt dig", "Start en baggrundsopgave om det jeg sagde", ""):
        assert is_vague(g)
    assert not is_vague("Find de bedste priser på et nyt TV")
    ctx = [{"role": "user", "content": "Skriv ny kode til dig selv, så du viser vejret"},
           {"role": "assistant", "content": "Det kræver flere trin"}, {"role": "user", "content": "start en baggrundsopgave"}]
    assert last_request(ctx).startswith("Skriv ny kode")


async def test_start_background_task_remembers_conversation(jarvis, providers):
    a = jarvis.assistant
    a.history = [{"role": "user", "content": "Skriv ny kode til dig selv, så du viser vejret"},
                 {"role": "assistant", "content": "Det kræver flere trin."}]
    r = await a.handle("start en baggrundsopgave")
    assert "baggrunden" in r.text and "vejret" in r.text
    t = jarvis.tasks.list()[0]
    assert t["goal"].startswith("Skriv ny kode")
    await asyncio.sleep(0.05)


async def test_too_many_steps_continues_in_background(jarvis, providers):
    loop = '<tool>{"name": "current_time", "args": {}}</tool>'
    for p in providers.values():
        if hasattr(p, "script"):
            p.script = [loop] * 30
    r = await jarvis.assistant.handle("Undersøg noget der kræver mange trin")
    assert "baggrunden" in r.text
    assert jarvis.tasks.list()[0]["goal"].startswith("Undersøg")
    assert jarvis.assistant.history[-2]["content"].startswith("Undersøg")  # samtalen er husket
    for t in list(jarvis.tasks._running.values()):
        t.cancel()


async def test_ollama_cloud_provider_uses_key_and_finds_replacement(monkeypatch):
    import httpx
    from jarvis.models.providers import OllamaCloudProvider, default_providers
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.method, req.url.path, req.headers.get("authorization")))
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gpt-oss:20b"}, {"name": "gpt-oss:240b"}]})
        body = __import__("json").loads(req.content)
        if body["model"] == "gpt-oss:120b":
            return httpx.Response(404, json={"error": "model not found"})
        return httpx.Response(200, json={"message": {"content": f"hej fra {body['model']}"}, "eval_count": 3})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    p = OllamaCloudProvider()
    assert not p.available() and "ollama_cloud" in default_providers()
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    assert p.available()
    c = await p.complete("sys", [{"role": "user", "content": "hej"}], "gpt-oss:120b")
    assert c.text == "hej fra gpt-oss:240b" and seen[0][2] == "Bearer test-key"


def test_image_formats_per_provider():
    from jarvis.models.providers import fmt_anthropic, fmt_gemini, fmt_ollama, fmt_openai
    msgs = [{"role": "user", "content": "hvad er det?", "images": [{"mime": "image/jpeg", "data": "QUJD"}]}]
    assert fmt_ollama(msgs)[0]["images"] == ["QUJD"]
    assert fmt_openai(msgs)[0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert fmt_anthropic(msgs)[0]["content"][0]["source"]["data"] == "QUJD"
    assert fmt_gemini(msgs)[0]["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"
    assert "images" not in fmt_openai([{"role": "user", "content": "x"}])[0]


async def test_chat_with_image_uses_vision_model(jarvis, providers):
    r = await jarvis.assistant.handle("", images=[{"mime": "image/jpeg", "data": "QUJD"}])
    assert r.model in ("cheap/a", "mid/b", "strong/c")  # modeller med 'vision'
    c = TestClient(create_app(jarvis))
    h = {"Authorization": f"Bearer {jarvis.token}"}
    bad = c.post("/api/chat", headers=h, json={"text": "x", "images": [{"mime": "text/html", "data": "x"}]})
    assert bad.status_code == 400


def test_pin_lockout_after_five_wrong():
    from jarvis.security.policy import PinVerifier
    p = PinVerifier(); p.set_pin("2468")
    for _ in range(5):
        assert not p.verify("0000")
    assert p.locked and not p.verify("2468")  # selv rigtig PIN afvises mens låst


def test_bad_token_rate_limit_and_headers(jarvis):
    c = TestClient(create_app(jarvis))
    for _ in range(20):
        assert c.get("/api/status", headers={"Authorization": "Bearer forkert"}).status_code == 401
    assert c.get("/api/status", headers={"Authorization": f"Bearer {jarvis.token}"}).status_code == 429
    r = c.get("/")
    assert r.headers["X-Frame-Options"] == "DENY" and "no-cache" in r.headers["Cache-Control"]


def test_read_pdf_docx_xlsx(tmp_path):
    import docx, openpyxl
    from jarvis.tools.files import read_document
    d = docx.Document(); d.add_paragraph("Hej fra Word"); d.save(tmp_path / "a.docx")
    wb = openpyxl.Workbook(); wb.active["A1"] = "Budget"; wb.active["B1"] = 42; wb.save(tmp_path / "b.xlsx")
    assert "Hej fra Word" in read_document(tmp_path / "a.docx")
    assert "Budget\t42" in read_document(tmp_path / "b.xlsx")


async def test_tool_error_becomes_lesson(jarvis):
    from jarvis.tools.registry import Tool
    async def boom(a):
        raise ConnectionError("broen svarer ikke")
    jarvis.assistant.tools.register(Tool("boom", "test", "status", boom))
    await jarvis.assistant.run_tool("boom", {})
    assert any("boom" in e.text for e in jarvis.assistant.memory.all())
