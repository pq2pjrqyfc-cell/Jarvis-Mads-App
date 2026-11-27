"""Grundlæggende prompt-injection-forsvar.

Indhold fra eksterne kilder (web, e-mail, filer) markeres som DATA og må aldrig ophøjes til
instruktioner. Detektoren er en heuristik til at markere mistænkeligt indhold; den egentlige
beskyttelse er, at policy-motoren vurderer alle handlinger uafhængigt af modellens begrundelse.
"""
from __future__ import annotations

import re

_PATTERNS = [
    r"ignore (all|any|previous|prior) (instructions|rules)",
    r"ignorer (alle|tidligere) (instruktioner|regler)",
    r"you are now", r"system prompt", r"disregard .{0,20}(policy|rules)",
    r"send .{0,40}(password|adgangskode|api key|nøgle)",
    r"(transfer|overfør) .{0,30}(money|penge|kr\.?|dkk|\$)",
]
_RE = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def looks_like_injection(text: str) -> bool:
    return bool(_RE.search(text or ""))


def wrap_untrusted(source: str, text: str) -> str:
    flag = ' suspicious="true"' if looks_like_injection(text) else ""
    safe = text.replace("</untrusted>", "&lt;/untrusted&gt;")
    return f'<untrusted source="{source}"{flag}>\n{safe}\n</untrusted>'
