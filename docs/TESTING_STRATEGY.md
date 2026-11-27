# Teststrategi
- **Enhedstests** (`tests/`): policy, PIN, audit-kæde, injection, hukommelse, router, orkestrator, API. Kør `pytest`.
- **Fake providers** gør modeltests deterministiske og gratis; ingen test kalder rigtige API'er.
- **Fejlscenarier:** provider-fejl → fallback, alle providers nede → offline, budget overskredet → kun gratis modeller, forkert PIN, manipuleret audit-log, nødstop.
- **UI-røgtest:** Playwright starter serveren, sender beskeder, tjekker konsolfejl og tager screenshot.
- Regel: en funktion markeres ✅ i dokumentationen først når den er dækket af test eller verificeret i kørsel.
