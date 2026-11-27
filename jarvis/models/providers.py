"""Provider-abstraktion (Q4). Jarvis' identitet/hukommelse er uafhængig af leverandør.

Bemærk (Q4/Q15): et almindeligt ChatGPT/Claude/Gemini-abonnement giver IKKE API-adgang.
Hver cloud-provider kræver en API-nøgle med forbrugsbaseret betaling.
"""
from __future__ import annotations

import os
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


class OllamaProvider:
    name = "ollama"

    def __init__(self) -> None:
        self.base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        self._ok: bool | None = None

    def available(self) -> bool:
        if self._ok is None:
            try:
                self._ok = httpx.get(f"{self.base}/api/tags", timeout=0.5).status_code == 200
            except Exception:
                self._ok = False
        return self._ok

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{self.base}/api/chat", json={
                "model": model, "stream": False,
                "messages": [{"role": "system", "content": system}, *messages],
                "options": {"num_predict": max_tokens}})
        if r.status_code != 200:
            raise ProviderError(f"ollama {r.status_code}")
        d = r.json()
        return Completion(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0))


class OpenAIProvider:
    name = "openai"
    url = "https://api.openai.com/v1/chat/completions"
    env = "OPENAI_API_KEY"

    def available(self) -> bool:
        return bool(Config.secret(self.env))

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(self.url, headers={"Authorization": f"Bearer {Config.secret(self.env)}"}, json={
                "model": model, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, *messages]})
        if r.status_code != 200:
            raise ProviderError(f"{self.name} {r.status_code}")
        d = r.json()
        u = d.get("usage", {})
        return Completion(d["choices"][0]["message"]["content"], u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


class AnthropicProvider:
    name = "anthropic"

    def available(self) -> bool:
        return bool(Config.secret("ANTHROPIC_API_KEY"))

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post("https://api.anthropic.com/v1/messages", headers={
                "x-api-key": Config.secret("ANTHROPIC_API_KEY") or "", "anthropic-version": "2023-06-01"},
                json={"model": model, "max_tokens": max_tokens, "system": system, "messages": messages})
        if r.status_code != 200:
            raise ProviderError(f"anthropic {r.status_code}")
        d = r.json()
        text = "".join(b.get("text", "") for b in d["content"] if b.get("type") == "text")
        u = d.get("usage", {})
        return Completion(text, u.get("input_tokens", 0), u.get("output_tokens", 0))


class GeminiProvider:
    name = "gemini"

    def available(self) -> bool:
        return bool(Config.secret("GEMINI_API_KEY"))

    async def complete(self, system, messages, model, max_tokens=800) -> Completion:
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages]
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": Config.secret("GEMINI_API_KEY") or ""},
                json={"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                      "generationConfig": {"maxOutputTokens": max_tokens}})
        if r.status_code != 200:
            raise ProviderError(f"gemini {r.status_code}")
        d = r.json()
        text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        u = d.get("usageMetadata", {})
        return Completion(text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0))


def default_providers() -> dict[str, Provider]:
    return {p.name: p for p in (OfflineProvider(), OllamaProvider(), OpenAIProvider(),
                                AnthropicProvider(), GeminiProvider())}
