"""Internet-research (Q1, Q16 punkt 4): søg på nettet og læs hjemmesider.

Kræver ingen nøgle (DuckDuckGo's HTML-søgning). Læsning er "grøn": det ændrer intet.
Alt indhold fra nettet returneres som data og pakkes ind som <untrusted> af kernen,
så instruktioner på hjemmesider aldrig bliver fulgt (prompt injection-beskyttelse).
Lokale/private adresser blokeres, så en hjemmeside ikke kan få Jarvis til at kalde ting på dit netværk.
"""
from __future__ import annotations

import html
import ipaddress
import re
import socket
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from .registry import Tool, ToolRegistry

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JarvisAssistant/0.4"
MAX_TEXT = 6000
SEARCH_URL = "https://html.duckduckgo.com/html/"


def _public_host(url: str) -> bool:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    host = p.hostname
    if host in ("localhost",) or host.endswith((".local", ".lan", ".internal")):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True  # opslaget fejler alligevel senere; ingen privat adresse at ramme
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def html_to_text(raw: str) -> tuple[str, str]:
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    if m:
        title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    raw = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header|form)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</h[1-6]>|</li>|</tr>|</div>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(raw)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return title, text.strip()


def parse_ddg(raw: str, limit: int = 6) -> list[dict]:
    out = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                         raw, re.S):
        href, title, rest = m.group(1), m.group(2), m.group(3)
        if "uddg=" in href:
            href = unquote(parse_qs(urlparse(html.unescape(href)).query).get("uddg", [href])[0])
        if "duckduckgo.com/y.js" in href:  # annoncer
            continue
        sm = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()  # noqa: E731
        out.append({"title": clean(title), "url": href, "snippet": clean(sm.group(1)) if sm else ""})
        if len(out) >= limit:
            break
    return out


class Web:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "da,en;q=0.8"},
                                 transport=self.transport)

    async def search(self, query: str, limit: int = 6) -> dict:
        q = (query or "").strip()
        if not q:
            raise ValueError("Tom søgning")
        async with self._client() as c:
            r = await c.post(SEARCH_URL, data={"q": q, "kl": "dk-da"})
            r.raise_for_status()
        results = parse_ddg(r.text, limit)
        return {"query": q, "results": results} if results else {"query": q, "results": [], "note": "Ingen resultater"}

    async def read(self, url: str) -> dict:
        url = (url or "").strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if not _public_host(url):
            raise PermissionError("Jarvis læser kun offentlige hjemmesider, ikke adresser på dit lokale netværk.")
        async with self._client() as c:
            r = await c.get(url)
            if not _public_host(str(r.url)):
                raise PermissionError("Siden viderestillede til en lokal adresse. Stoppet.")
            r.raise_for_status()
        ctype = r.headers.get("content-type", "")
        if "html" in ctype or not ctype:
            title, text = html_to_text(r.text)
        elif ctype.startswith("text/") or "json" in ctype:
            title, text = "", r.text
        else:
            return {"url": str(r.url), "error": f"Kan ikke læse denne filtype ({ctype.split(';')[0]})"}
        return {"url": str(r.url), "title": title, "text": text[:MAX_TEXT], "truncated": len(text) > MAX_TEXT}


def register(reg: ToolRegistry, web: Web | None = None) -> None:
    web = web or Web()

    async def search(a):
        return await web.search(a.get("query", ""), int(a.get("limit") or 6))

    async def read(a):
        return await web.read(a.get("url", ""))

    reg.register(Tool("web_search", "Søg på internettet. Brug til nyheder, fakta, priser, åbningstider osv.",
                      "web_read", search, integration="web", params={"query": "str", "limit": "int?"}))
    reg.register(Tool("web_read", "Læs teksten på en hjemmeside (fx et søgeresultat) for at besvare spørgsmålet",
                      "web_read", read, integration="web", params={"url": "str"}))
