"""Provider-abstraktion (Q4). Jarvis' identitet/hukommelse er uafhængig af leverandør.

Bemærk (Q4/Q15): et almindeligt ChatGPT/Claude/Gemini-abonnement giver IKKE API-adgang.
Hver cloud-provider kræver en API-nøgle med forbrugsbaseret betaling.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import Config


@dataclass
class Completion:
    text: str
    tokens_in: int
    tokens_out: int
    model_id: str = ""


class ProviderError(RuntimeError):
    pass


class Provider(Protocol):
    name: str

    def available(self) -> bool: ...
    async def complete(self, system: str, messages: list[dict], model: str, max_tokens: int = 800) -> Completion: ...


_HINTS = {400: "forkert forespørgsel (tjek modelnavn)", 401: "ugyldig API-nøgle", 403: "nøglen har ikke adgang",
          404: "modellen findes ikke (opdatér modelnavn i config)", 429: "rate limit eller kvote opbrugt",
          500: "fejl hos udbyderen", 503: "udbyderen er overbelastet"}


def _err(name: str, r: httpx.Response) -> ProviderError:
    try:
        d = r.json()
        msg = (d.get("error") or {}).get("message") if isinstance(d.get("error"), dict) else d.get("error")
    except Exception:
        msg = None
    hint = _HINTS.get(r.status_code, "ukendt fejl")
    return ProviderError(f"{name} {r.status_code}: {hint}" + (f" ({str(msg)[:120]})" if msg else ""))


def _estimate(text: str) -> int:
    return max(1, len(text) // 4)


class OfflineProvider:
    """Virker altid uden netværk/nøgler, så Jarvis aldrig er helt stum (Q18)."""
    name = "offline"

    def available(self) -> bool:
        return True

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        last = messages[-1]["content"] if messages else ""
        text = ("Jeg kører i offline-tilstand, hr. Der er ingen AI-model forbundet endnu, "
                "så jeg kan kun huske, søge i hukommelsen og vise status. "
                "Tilføj en API-nøgle eller start Ollama, så er jeg fuldt til tjeneste.")
        return Completion(text, _estimate(system + last), _estimate(text))


# ---------- billeder (Q16.9): en besked kan have "images": [{"mime": "image/jpeg", "data": <base64>}] ----------
def _plain(m: dict) -> dict:
    return {"role": m["role"], "content": m["content"]}


def fmt_ollama(messages: list[dict]) -> list[dict]:
    return [{**_plain(m), "images": [i["data"] for i in m["images"]]} if m.get("images") else _plain(m) for m in messages]


def fmt_openai(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        if m.get("images"):
            out.append({"role": m["role"], "content": [{"type": "text", "text": m["content"]}] + [
                {"type": "image_url", "image_url": {"url": f"data:{i['mime']};base64,{i['data']}"}} for i in m["images"]]})
        else:
            out.append(_plain(m))
    return out


def fmt_anthropic(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        if m.get("images"):
            out.append({"role": m["role"], "content": [
                {"type": "image", "source": {"type": "base64", "media_type": i["mime"], "data": i["data"]}}
                for i in m["images"]] + [{"type": "text", "text": m["content"]}]})
        else:
            out.append(_plain(m))
    return out


def fmt_gemini(messages: list[dict]) -> list[dict]:
    return [{"role": "model" if m["role"] == "assistant" else "user",
             "parts": [{"text": m["content"]}] + [{"inline_data": {"mime_type": i["mime"], "data": i["data"]}}
                                                 for i in m.get("images") or []]} for m in messages]


class OllamaProvider:
    name = "ollama"

    def __init__(self) -> None:
        self.base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        self._ok: bool = False
        self._checked: float = 0.0
        self._models: set[str] = set()

    def available(self) -> bool:
        # Gen-tjek hvert 30. sekund, så Ollama opdages hvis det startes efter Jarvis.
        import time
        if time.time() - self._checked > 30:
            self._checked = time.time()
            try:
                r = httpx.get(f"{self.base}/api/tags", timeout=0.5)
                self._ok = r.status_code == 200
                self._models = {m.get("name", "") for m in r.json().get("models", [])} if self._ok else set()
            except Exception:
                self._ok = False
        return self._ok

    def has_model(self, model: str) -> bool:
        """Er modellen hentet (ollama pull)? Ukendt liste -> antag ja, så vi ikke udelukker noget ved en fejl."""
        if not self._models:
            return True
        return model in self._models or f"{model}:latest" in self._models

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{self.base}/api/chat", json={
                "model": model, "stream": False,
                "messages": [{"role": "system", "content": system}, *fmt_ollama(messages)],
                "options": {"num_predict": max_tokens, "num_ctx": int(os.environ.get("JARVIS_OLLAMA_CTX", "8192"))},
                # bliv i grafikkortets hukommelse i 30 min. (standard er 5), så næste svar ikke venter på indlæsning
                "keep_alive": os.environ.get("JARVIS_OLLAMA_KEEP_ALIVE", "30m")})
        if r.status_code != 200:
            raise _err("ollama", r)
        d = r.json()
        return Completion(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0))


class OllamaCloudProvider:
    """Ollama Cloud (store modeller på ollama.com) med OLLAMA_API_KEY. Opret nøglen på https://ollama.com/settings/keys.

    Ollama Cloud afregnes pr. abonnement (har en gratis plan med forbrugsgrænser), ikke pr. token,
    så modellerne tæller 0 $ i dagsbudgettet. Hvis et modelnavn er udgået, vælges en afløser fra /api/tags.
    """
    name = "ollama_cloud"
    base = "https://ollama.com"

    def __init__(self) -> None:
        self.alias: dict[str, str] = {}

    def available(self) -> bool:
        return bool(os.environ.get("OLLAMA_API_KEY"))

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {os.environ.get('OLLAMA_API_KEY', '')}"}

    async def _replacement(self, c: httpx.AsyncClient, model: str) -> str | None:
        r = await c.get(f"{self.base}/api/tags", headers=self._headers())
        if r.status_code != 200:
            return None
        family = model.split(":")[0].rstrip("0123456789.")
        names = [m.get("name") or m.get("model") for m in r.json().get("models", [])]
        same = [n for n in names if n and n.startswith(family)]
        return sorted(same)[-1] if same else None

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        async with httpx.AsyncClient(timeout=180) as c:
            for _ in range(2):
                m = self.alias.get(model, model)
                r = await c.post(f"{self.base}/api/chat", headers=self._headers(), json={
                    "model": m, "stream": False,
                    "messages": [{"role": "system", "content": system}, *fmt_ollama(messages)],
                    "options": {"num_predict": max_tokens, "num_ctx": int(os.environ.get("JARVIS_OLLAMA_CTX", "8192"))},
                # bliv i grafikkortets hukommelse i 30 min. (standard er 5), så næste svar ikke venter på indlæsning
                "keep_alive": os.environ.get("JARVIS_OLLAMA_KEEP_ALIVE", "30m")})
                if r.status_code == 404:
                    new = await self._replacement(c, model)
                    if new and new != m:
                        self.alias[model] = new
                        continue
                break
        if r.status_code != 200:
            raise _err("ollama_cloud", r)
        d = r.json()
        return Completion(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0))


class _Resolving:
    """Fælles logik: husk afløser-modelnavne og prøv igen ved 404."""
    name = ""

    def _resolved(self, model: str) -> str:
        return getattr(self, "_alias", {}).get(model, model)

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        try:
            return await self._complete(system, messages, self._resolved(model), max_tokens)
        except ProviderError as e:
            if " 404" not in str(e) and " 400" not in str(e):
                raise
            newer = await _discover(self.name, model)
            if not newer or newer == self._resolved(model):
                raise
            self.__dict__.setdefault("_alias", {})[model] = newer
            return await self._complete(system, messages, newer, max_tokens)


def _reasoning_model(model: str) -> bool:
    m = model.lower()
    return m.startswith(("gpt-5", "o1", "o3", "o4")) and "chat" not in m


class OpenAIProvider(_Resolving):
    name = "openai"
    url = "https://api.openai.com/v1/chat/completions"
    env = "OPENAI_API_KEY"

    def available(self) -> bool:
        return bool(Config.secret(self.env))

    async def _complete(self, system, messages, model, max_tokens=800) -> Completion:
        body = {"model": model, "max_completion_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, *fmt_openai(messages)]}
        if _reasoning_model(model):
            # Tænkende modeller bruger skjulte "reasoning"-tokens af samme loft. Uden ekstra plads
            # bliver svaret tomt (set på Mads' PC: openai/mini svarede ingenting i testen).
            body["reasoning_effort"] = "low"
            body["max_completion_tokens"] = max_tokens + 2048
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(self.url, headers={"Authorization": f"Bearer {Config.secret(self.env)}"}, json=body)
        if r.status_code != 200:
            raise _err(self.name, r)
        d = r.json()
        u = d.get("usage", {})
        return Completion(d["choices"][0]["message"]["content"], u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


CACHE_SPLIT = "\nRelevant hukommelse om brugeren:"


def anthropic_system(system: str):
    """Del systemprompten i en fast del (personlighed + værktøjer, caches hos Anthropic -> ca. 90 % billigere
    ved gentagne kald) og en skiftende del (hukommelse, tid). Idé fra OwnPilot (prompt caching)."""
    i = system.find(CACHE_SPLIT)
    if i < 3000:      # for kort til at kunne caches (min. ca. 1024 tokens)
        return system
    return [{"type": "text", "text": system[:i], "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": system[i:]}]


class AnthropicProvider(_Resolving):
    name = "anthropic"

    def available(self) -> bool:
        return bool(Config.secret("ANTHROPIC_API_KEY"))

    async def _complete(self, system, messages, model, max_tokens=800) -> Completion:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post("https://api.anthropic.com/v1/messages", headers={
                "x-api-key": Config.secret("ANTHROPIC_API_KEY") or "", "anthropic-version": "2023-06-01"},
                json={"model": model, "max_tokens": max_tokens, "system": anthropic_system(system),
                      "messages": fmt_anthropic(messages)})
        if r.status_code != 200:
            raise _err("anthropic", r)
        d = r.json()
        text = "".join(b.get("text", "") for b in d["content"] if b.get("type") == "text")
        u = d.get("usage", {})
        # cache: skrivning koster 1,25x, læsning 0,1x af normal input-pris -> regn om til "normale" tokens
        tin = u.get("input_tokens", 0) + 1.25 * u.get("cache_creation_input_tokens", 0) + 0.1 * u.get("cache_read_input_tokens", 0)
        return Completion(text, int(tin), u.get("output_tokens", 0))


class GeminiProvider(_Resolving):
    name = "gemini"

    def available(self) -> bool:
        return bool(Config.secret("GEMINI_API_KEY"))

    async def _complete(self, system, messages, model, max_tokens=800) -> Completion:
        contents = fmt_gemini(messages)
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": Config.secret("GEMINI_API_KEY") or ""},
                json={"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                      # Gemini "tænker" først og bruger af samme kvote; for lidt plads gav tomme svar
                      "generationConfig": {"maxOutputTokens": max(max_tokens, 2048)}})
        if r.status_code != 200:
            raise _err("gemini", r)
        d = r.json()
        if not d.get("candidates"):
            fb = (d.get("promptFeedback") or {}).get("blockReason")
            raise ProviderError(f"gemini: intet svar ({fb or 'ingen kandidater'})")
        cands = d.get("candidates") or [{}]
        text = "".join(p.get("text", "") for p in (cands[0].get("content") or {}).get("parts", []))
        u = d.get("usageMetadata", {})
        return Completion(text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0))


def _family(model: str) -> str:
    for f in ("flash-lite", "flash", "pro", "haiku", "sonnet", "opus", "nano", "mini"):
        if f in model:
            return f
    return model


async def _discover(name: str, model: str) -> str | None:
    """Q18 selv-reparation: hvis et modelnavn er udgået (404), find nyeste model i samme familie."""
    fam = _family(model)
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            if name == "gemini":
                r = await c.get("https://generativelanguage.googleapis.com/v1beta/models",
                                headers={"x-goog-api-key": Config.secret("GEMINI_API_KEY") or ""}, params={"pageSize": 200})
                ids = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                       if "generateContent" in m.get("supportedGenerationMethods", [])]
            elif name == "anthropic":
                r = await c.get("https://api.anthropic.com/v1/models", headers={
                    "x-api-key": Config.secret("ANTHROPIC_API_KEY") or "", "anthropic-version": "2023-06-01"})
                ids = [m["id"] for m in r.json().get("data", [])]  # nyeste først
            elif name == "openai":
                r = await c.get("https://api.openai.com/v1/models",
                                headers={"Authorization": f"Bearer {Config.secret('OPENAI_API_KEY')}"})
                ids = [m["id"] for m in sorted(r.json().get("data", []), key=lambda m: -m.get("created", 0))]
            else:
                return None
    except Exception:
        return None
    bad = ("image", "tts", "audio", "embed", "vision-preview", "realtime", "search", "transcribe", "live", "thinking")
    cands = [i for i in ids if fam in i and not any(b in i for b in bad)
             and (fam != "flash" or "lite" not in i)]
    if name == "gemini":
        cands.sort(key=lambda i: ("preview" in i or "exp" in i, [-int(x) for x in re.findall(r"\d+", i)][:2]))
    return cands[0] if cands else None


def default_providers() -> dict[str, Provider]:
    return {p.name: p for p in (OfflineProvider(), OllamaProvider(), OllamaCloudProvider(), OpenAIProvider(),
                                AnthropicProvider(), GeminiProvider())}
