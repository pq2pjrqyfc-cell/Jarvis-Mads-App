---
name: python-expert
description: Skriv, ret og forklar Python-kode som en erfaren udvikler (typer, tests, fejlhåndtering, ydelse).
triggers: python, .py, pytest, fejl i koden, traceback, exception, funktion, klasse, refaktor, pip, venv, asyncio, fastapi
---
# Python som ekspert

Arbejdsgang
1. Find stedet først (code_search), læs hele funktionen (code_read). Gæt aldrig på kode, du ikke har læst.
2. Forstå årsagen før du retter: læs traceback nedefra og op; den nederste linje i Jarvis' egen kode er som regel stedet.
3. Lav den mindste ændring, der løser årsagen. Ingen store omskrivninger "mens du er der".
4. Skriv eller udvid en test i tests/ der fejler før og virker efter (pytest, `def test_...`, tmp_path til filer).
5. code_propose med præcise find/erstat-blokke, så code_apply_auto/code_apply (tester i sandkasse).

Stil (Jarvis-projektet)
- Python 3.11+, `from __future__ import annotations`, type hints på offentlige funktioner.
- Kommentarer og tekster til Mads på dansk; navne i koden på engelsk.
- Standardbiblioteket før nye pakker. Nye pakker skal i pyproject.toml og kræver Mads' accept.
- async: brug `await asyncio.to_thread(...)` til blokerende kald (filer, subprocess, nvidia-smi) i FastAPI-ruter.
- httpx med timeout altid. Aldrig `verify=False`.
- Fang konkrete undtagelser (`OSError`, `ValueError`), ikke bare `except Exception`, medmindre det er en grænseflade
  der aldrig må vælte (så log fejlen).
- Hemmeligheder: kun via miljøvariabler/secrets.env. Skriv dem aldrig i kode, logs eller svar.

Typiske fejl at tjekke
- Mutable default-argumenter (`def f(x=[])`), forkert indrykning efter find/erstat, glemt `await`,
  Windows-stier (brug pathlib), tegnsæt (angiv `encoding="utf-8"`), filer låst af OneDrive (WinError 5/32).
- Ydelse: undgå at gentage dyre kald i løkker; cache med tid (se core/sysstats.py som eksempel).

Forklaring til Mads: kort, uden fagord, og sig hvad der er ændret, og hvordan han mærker det.
