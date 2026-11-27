"""Ekstra hverdagsværktøjer (v1.1): regning, enheder, datoer, vejr, valuta, Wikipedia, nyheder, udklipsholder,
systemstatus, processer, adgangskoder, tilfældige valg, tekststatistik, QR-link og en lille Python-sandkasse.

Alle gratis og uden nøgler. Netværksdata (vejr, valuta, Wikipedia, nyheder) er "research"/"web_read", så kernen
pakker dem ind som <untrusted> data. Kun python_run og clipboard_write ændrer noget og er gule (kræver tilladelse).
"""
from __future__ import annotations

import ast
import asyncio
import datetime as dt
import html
import math
import operator
import os
import re
import secrets
import string
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

import httpx

from .registry import Tool, ToolRegistry

UA = {"User-Agent": "JarvisAssistant/1.1 (personal assistant)"}

# ---------- sikker lommeregner (ingen eval) ----------
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "log", "log10", "log2",
                                        "exp", "floor", "ceil", "factorial", "radians", "degrees", "hypot")}
_FUNCS.update(abs=abs, round=round, min=min, max=max)
_CONST = {"pi": math.pi, "e": math.e, "tau": math.tau}


def calculate(expr: str) -> float | int:
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", ".")
    expr = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", expr)

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 1000:
                raise ValueError("For stor potens.")
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords:
            return _FUNCS[n.func.id](*[ev(x) for x in n.args])
        raise ValueError("Kun tal, + - * / ** %, parenteser og matematiske funktioner er tilladt.")
    if len(expr) > 300:
        raise ValueError("Udtrykket er for langt.")
    r = ev(ast.parse(expr, mode="eval"))
    return int(r) if isinstance(r, float) and r.is_integer() and abs(r) < 1e15 else r


# ---------- enheder ----------
_UNITS = {  # faktor til grundenhed
    "length": {"mm": .001, "cm": .01, "m": 1, "km": 1000, "in": .0254, "tomme": .0254, "ft": .3048, "fod": .3048,
               "yd": .9144, "mi": 1609.344, "mil": 10000, "sømil": 1852},
    "mass": {"mg": 1e-6, "g": .001, "kg": 1, "ton": 1000, "t": 1000, "oz": .028349523, "lb": .45359237, "pund": .5},
    "volume": {"ml": .001, "cl": .01, "dl": .1, "l": 1, "liter": 1, "m3": 1000, "tsk": .005, "spsk": .015,
               "kop": .25, "cup": .2365882, "gal": 3.785411784, "floz": .0295735},
    "speed": {"m/s": 1, "km/t": 1 / 3.6, "km/h": 1 / 3.6, "mph": .44704, "knob": .514444},
    "time": {"s": 1, "sek": 1, "min": 60, "t": 3600, "time": 3600, "timer": 3600, "h": 3600, "døgn": 86400,
             "dag": 86400, "dage": 86400, "uge": 604800, "uger": 604800, "år": 31557600},
    "data": {"b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3},
    "energy": {"j": 1, "kj": 1e3, "kcal": 4184, "cal": 4.184, "wh": 3600, "kwh": 3.6e6},
    "area": {"m2": 1, "km2": 1e6, "ha": 1e4, "cm2": 1e-4, "ft2": .09290304, "acre": 4046.8564224},
}


def convert_units(value: float, frm: str, to: str) -> float:
    f, t = frm.strip().lower(), to.strip().lower()
    temps = {"c", "°c", "celsius", "f", "°f", "fahrenheit", "k", "kelvin"}
    if f in temps and t in temps:
        c = value if f.endswith("c") or f == "celsius" else (value - 32) * 5 / 9 if "f" in f else value - 273.15
        return round(c if t.endswith("c") or t == "celsius" else c * 9 / 5 + 32 if "f" in t else c + 273.15, 4)
    for table in _UNITS.values():
        if f in table and t in table:
            return round(value * table[f] / table[t], 6)
    raise ValueError(f"Kan ikke omregne fra '{frm}' til '{to}'.")


# ---------- datoer ----------
def _parse_date(s: str) -> dt.date:
    s = s.strip().lower()
    if s in ("", "i dag", "idag", "today", "nu"):
        return dt.date.today()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d/%m-%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError("Skriv datoen som 24-12-2026 eller 2026-12-24.")


def date_calc(a: str, b: str = "", add_days: int = 0) -> dict:
    d1 = _parse_date(a)
    out: dict = {"dato": d1.isoformat(), "ugedag": ["mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag",
                                                     "søndag"][d1.weekday()], "uge": d1.isocalendar()[1]}
    if b:
        d2 = _parse_date(b)
        out.update(til=d2.isoformat(), dage_imellem=(d2 - d1).days)
    if add_days:
        out["plus_dage"] = (d1 + dt.timedelta(days=int(add_days))).isoformat()
    return out


# ---------- net (gratis, uden nøgle) ----------
_WMO = {0: "klart", 1: "mest klart", 2: "delvis skyet", 3: "overskyet", 45: "tåge", 48: "rimtåge", 51: "let støvregn",
        53: "støvregn", 55: "tæt støvregn", 61: "let regn", 63: "regn", 65: "kraftig regn", 71: "let sne", 73: "sne",
        75: "kraftig sne", 80: "byger", 81: "kraftige byger", 82: "voldsomme byger", 95: "torden", 96: "torden m. hagl"}


async def weather(place: str) -> dict:
    async with httpx.AsyncClient(timeout=10, headers=UA) as c:
        g = (await c.get("https://geocoding-api.open-meteo.com/v1/search",
                         params={"name": place or "København", "count": 1, "language": "da"})).json()
        if not g.get("results"):
            return {"error": f"Fandt ikke stedet '{place}'."}
        p = g["results"][0]
        w = (await c.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
            "wind_speed_unit": "ms"})).json()
    cur, d = w.get("current", {}), w.get("daily", {})
    days = [{"dato": d["time"][i], "vejr": _WMO.get(d["weather_code"][i], "?"), "min": d["temperature_2m_min"][i],
             "max": d["temperature_2m_max"][i], "nedbør_mm": d["precipitation_sum"][i],
             "vind_ms": d["wind_speed_10m_max"][i]} for i in range(len(d.get("time", [])))]
    return {"sted": f"{p['name']}, {p.get('country', '')}", "nu": {
        "temp": cur.get("temperature_2m"), "føles_som": cur.get("apparent_temperature"),
        "vejr": _WMO.get(cur.get("weather_code"), "?"), "vind_ms": cur.get("wind_speed_10m"),
        "nedbør_mm": cur.get("precipitation")}, "prognose": days, "kilde": "open-meteo.com"}


async def currency(amount: float, frm: str, to: str) -> dict:
    frm, to = frm.strip().upper()[:3], to.strip().upper()[:3]
    async with httpx.AsyncClient(timeout=10, headers=UA) as c:
        r = await c.get("https://api.frankfurter.app/latest", params={"amount": amount, "from": frm, "to": to})
    if r.status_code != 200:
        return {"error": "Ukendt valuta. Brug koder som DKK, EUR, USD, SEK, GBP."}
    d = r.json()
    return {"beløb": amount, "fra": frm, "til": to, "resultat": d["rates"].get(to), "dato": d.get("date"),
            "kilde": "ECB via frankfurter.app"}


async def wikipedia(query: str, lang: str = "da") -> dict:
    lang = lang if lang in ("da", "en", "sv", "no", "de") else "da"
    async with httpx.AsyncClient(timeout=10, headers=UA, follow_redirects=True) as c:
        s = (await c.get(f"https://{lang}.wikipedia.org/w/api.php", params={
            "action": "opensearch", "search": query, "limit": 1, "format": "json"})).json()
        if not s[1] and lang != "en":
            return await wikipedia(query, "en")
        if not s[1]:
            return {"error": "Ingen artikel fundet."}
        title = s[1][0]
        r = await c.get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title)}")
    d = r.json()
    return {"titel": d.get("title"), "resume": d.get("extract", "")[:1500],
            "link": (d.get("content_urls") or {}).get("desktop", {}).get("page")}


FEEDS = {"dr": "https://www.dr.dk/nyheder/service/feeds/senestenyt", "tv2": "https://feeds.tv2.dk/nyheder/rss",
         "tech": "https://feeds.arstechnica.com/arstechnica/index", "bbc": "https://feeds.bbci.co.uk/news/world/rss.xml"}


async def news(source: str = "dr", limit: int = 8) -> dict:
    url = FEEDS.get(source.lower().strip(), FEEDS["dr"])
    async with httpx.AsyncClient(timeout=10, headers=UA, follow_redirects=True) as c:
        raw = (await c.get(url)).text
    items = []
    for m in re.finditer(r"<item\b.*?</item>", raw, re.S | re.I):
        it = m.group(0)
        t = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", it, re.S)
        lk = re.search(r"<link>(.*?)</link>", it, re.S)
        if t:
            items.append({"overskrift": html.unescape(t.group(1).strip()), "link": (lk.group(1).strip() if lk else "")})
        if len(items) >= max(1, min(int(limit), 20)):
            break
    return {"kilde": url, "nyheder": items}


# ---------- lokalt ----------
def _ps(cmd: str) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=8,
                          creationflags=flags).stdout


def clipboard_read() -> str:
    if sys.platform.startswith("win"):
        return _ps("Get-Clipboard -Raw")[:8000]
    for cmd in (["wl-paste"], ["xclip", "-o", "-selection", "clipboard"], ["pbpaste"]):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout[:8000]
        except (OSError, subprocess.SubprocessError):
            continue
    raise RuntimeError("Udklipsholderen kan ikke læses på dette system.")


def clipboard_write(text: str) -> None:
    if sys.platform.startswith("win"):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(["clip"], input=text.encode("utf-16-le"), timeout=5, creationflags=flags, check=True)
        return
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["pbcopy"]):
        try:
            subprocess.run(cmd, input=text.encode(), timeout=5, check=True)
            return
        except (OSError, subprocess.SubprocessError):
            continue
    raise RuntimeError("Udklipsholderen kan ikke skrives på dette system.")


def process_list(top: int = 12) -> list[dict]:
    if sys.platform.startswith("win"):
        out = _ps("Get-Process | Sort-Object WS -Descending | Select-Object -First %d Name,Id,"
                  "@{n='MB';e={[int]($_.WS/1MB)}},@{n='CPU';e={[int]$_.CPU}} | ConvertTo-Csv -NoTypeInformation"
                  % max(1, min(int(top), 40)))
        rows = [r.strip().strip('"').split('","') for r in out.strip().splitlines()[1:]]
        return [{"navn": r[0], "pid": r[1], "ram_mb": r[2], "cpu_sek": r[3]} for r in rows if len(r) >= 4]
    out = subprocess.run(["ps", "-eo", "comm,pid,rss,time", "--sort=-rss"], capture_output=True, text=True,
                         timeout=5).stdout.splitlines()[1:max(2, min(int(top), 40) + 1)]
    return [dict(zip(("navn", "pid", "ram_mb", "cpu_tid"), (p[0], p[1], int(p[2]) // 1024, p[3])))
            for p in (line.split() for line in out) if len(p) >= 4]


def password(length: int = 20, symbols: bool = True) -> str:
    length = max(8, min(int(length), 128))
    alphabet = string.ascii_letters + string.digits + ("!#%&*+-=?@_" if symbols else "")
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isdigit() for c in pw) and any(c.islower() for c in pw) and any(c.isupper() for c in pw):
            return pw


def text_stats(text: str) -> dict:
    words = re.findall(r"\w+", text)
    sents = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    return {"tegn": len(text), "ord": len(words), "sætninger": len(sents),
            "læsetid_min": round(len(words) / 200, 1), "taletid_min": round(len(words) / 140, 1)}


PY_BLOCK = re.compile(r"\b(import\s+(os|sys|subprocess|shutil|socket|ctypes|requests|httpx|urllib|pathlib)|"
                      r"from\s+(os|sys|subprocess|shutil|socket|ctypes|urllib|pathlib)\b|__import__|open\s*\(|"
                      r"eval\s*\(|exec\s*\(|compile\s*\()")


def python_run(code: str, timeout: float = 10) -> dict:
    """Kør et lille regne-/dataprogram isoleret: ny proces (-I), tom midlertidig mappe, tidsgrænse, ingen fil/net-import.
    Til beregninger og datahåndtering (CodeAct), ikke til at ændre PC'en."""
    if len(code) > 8000:
        return {"error": "Koden er for lang (max 8000 tegn)."}
    if PY_BLOCK.search(code):
        return {"error": "Sandkassen tillader ikke filer, netværk eller systemkald. Brug de rigtige værktøjer til det."}
    with tempfile.TemporaryDirectory(prefix="jarvis_py_") as d:
        env = {"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
               "PYTHONIOENCODING": "utf-8"}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            r = subprocess.run([sys.executable, "-I", "-c", code], cwd=d, env=env, capture_output=True, text=True,
                               timeout=max(1, min(float(timeout), 30)), creationflags=flags)
        except subprocess.TimeoutExpired:
            return {"error": "Tidsgrænsen blev overskredet."}
    return {"output": r.stdout[-4000:], "fejl": r.stderr[-2000:], "exit": r.returncode}


def register(reg: ToolRegistry, root: Path) -> None:
    def t(name, desc, cat, fn, params=None, reversible=True):
        reg.register(Tool(name, desc, cat, fn, integration="extras", params=params or {}, reversible=reversible))

    async def _calc(a):
        return {"udtryk": a.get("expression", ""), "resultat": calculate(str(a.get("expression", "")))}

    async def _conv(a):
        return {"resultat": convert_units(float(a.get("value", 0)), str(a.get("from", "")), str(a.get("to", ""))),
                "enhed": a.get("to")}

    async def _date(a):
        return date_calc(str(a.get("date", "")), str(a.get("other_date", "")), int(a.get("add_days", 0) or 0))

    async def _weather(a):
        return await weather(str(a.get("place", "")))

    async def _cur(a):
        return await currency(float(a.get("amount", 1)), str(a.get("from", "EUR")), str(a.get("to", "DKK")))

    async def _wiki(a):
        return await wikipedia(str(a.get("query", "")), str(a.get("lang", "da")))

    async def _news(a):
        return await news(str(a.get("source", "dr")), int(a.get("limit", 8) or 8))

    async def _clip_r(_a):
        return {"tekst": await asyncio.to_thread(clipboard_read)}

    async def _clip_w(a):
        await asyncio.to_thread(clipboard_write, str(a.get("text", "")))
        return {"ok": True}

    async def _sys(_a):
        from ..core import sysstats
        return await asyncio.to_thread(sysstats.stats, root)

    async def _procs(a):
        return await asyncio.to_thread(process_list, int(a.get("top", 12) or 12))

    async def _pw(a):
        return {"adgangskode": password(int(a.get("length", 20) or 20), str(a.get("symbols", "true")).lower() != "false"),
                "note": "Lavet lokalt med secrets-modulet. Gem den i din adgangskodeadministrator."}

    async def _rand(a):
        opts = [o.strip() for o in str(a.get("options", "")).split(",") if o.strip()]
        if opts:
            return {"valgt": secrets.choice(opts)}
        lo, hi = int(a.get("min", 1) or 1), int(a.get("max", 6) or 6)
        return {"tal": lo + secrets.randbelow(max(1, hi - lo + 1))}

    async def _stats(a):
        return text_stats(str(a.get("text", "")))

    async def _qr(a):
        data = str(a.get("text", ""))[:900]
        return {"billede": "https://api.qrserver.com/v1/create-qr-code/?size=300x300&data=" + quote(data),
                "note": "Åbn linket for at se QR-koden."}

    async def _py(a):
        return await asyncio.to_thread(python_run, str(a.get("code", "")), float(a.get("timeout", 10) or 10))

    t("calculate", "Regn præcist (fx '17.5% af 2300', 'sqrt(2)*3^4'). Brug altid denne til tal frem for hovedregning",
      "status", _calc, {"expression": "str"})
    t("unit_convert", "Omregn enheder (km, mil, kg, pund, liter, dl, °C/°F, km/t, kWh, GB ...)", "status", _conv,
      {"value": "float", "from": "str", "to": "str"})
    t("date_calc", "Ugedag, ugenummer, dage mellem to datoer eller dato + N dage", "status", _date,
      {"date": "str", "other_date": "str", "add_days": "int"})
    t("weather", "Vejret nu og 3 dages prognose for et sted (gratis, open-meteo)", "research", _weather,
      {"place": "str"})
    t("currency_convert", "Omregn valuta med dagens kurs (ECB), fx 100 EUR til DKK", "research", _cur,
      {"amount": "float", "from": "str", "to": "str"})
    t("wikipedia", "Kort opslag på Wikipedia (dansk, ellers engelsk)", "research", _wiki,
      {"query": "str", "lang": "str"})
    t("news_headlines", "Seneste nyhedsoverskrifter. source = dr, tv2, tech eller bbc", "research", _news,
      {"source": "str", "limit": "int"})
    t("clipboard_read", "Læs teksten i udklipsholderen (det Mads har kopieret)", "read_file", _clip_r)
    t("clipboard_write", "Læg tekst i udklipsholderen, så Mads kan sætte den ind", "computer_control", _clip_w,
      {"text": "str"})
    t("system_stats", "Grafikkort (GPU), CPU, RAM, disk og indlæste AI-modeller lige nu", "status", _sys)
    t("process_list", "De programmer der bruger mest hukommelse lige nu", "status", _procs, {"top": "int"})
    t("password_generate", "Lav en stærk tilfældig adgangskode", "status", _pw, {"length": "int", "symbols": "bool"})
    t("random_pick", "Tilfældigt valg: options = 'a, b, c' eller et tal mellem min og max (terning)", "status",
      _rand, {"options": "str", "min": "int", "max": "int"})
    t("text_stats", "Tæl tegn, ord og sætninger og beregn læse-/taletid", "status", _stats, {"text": "str"})
    t("qr_code", "Lav en QR-kode (link til billede) af en tekst eller et link", "status", _qr, {"text": "str"})
    t("python_run", "Kør et lille Python-program til beregning/dataanalyse i en isoleret sandkasse "
      "(ingen filer, net eller systemkald). Print resultatet", "code_exec", _py, {"code": "str", "timeout": "float"})
