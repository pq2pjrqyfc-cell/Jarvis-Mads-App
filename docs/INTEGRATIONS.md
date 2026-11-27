# Integrationer (Q16)

Alle integrationer er værktøjer i `ToolRegistry` med en `category` (bestemmer risiko) og en `integration`
(kan slås fra). Kernen kender ingen konkrete tjenester. Fra fase 3 kan værktøjer også komme fra MCP-servere,
som er blevet den gængse standard (Home Assistant har fx officiel MCP-server og -klient).

| # | Område | Status | Plan |
|---|---|---|---|
| 1 | AI-providers | ✅ Ollama, OpenAI, Anthropic, Gemini, offline | Flere via OpenAI-kompatibelt endpoint |
| 2 | Enheder | ✅ web/PWA på alle enheder | Device-registrering, egne tokens |
| 3 | Computer control | ⏳ | Device agent (Windows) |
| 4 | Internet/browser | ⏳ | Websøgning-værktøj + Playwright |
| 5 | Filer | ⏳ | Sandboxed filværktøjer pr. godkendt mappe |
| 6 | E-mail | ⏳ | Gmail / Microsoft 365 via OAuth |
| 7 | Kalender | ⏳ | Google Calendar / Outlook |
| 8 | Smart home | ✅ Home Assistant REST | MCP-variant |
| 9 | Kamera/vision | ⏳ | Multimodal model |
| 10 | Mikrofon/lyd | ✅ browser (Web Speech) | Lokal wake word + faster-whisper |
| 11 | Taleoutput | ✅ browser-TTS + lip-sync | Udvalgt dansk mandlig stemme |
| 12 | Notifikationer | ✅ i UI (toast) og via iPhone-genvej | Web Push |
| 16 | iMessage/SMS | ✅ iPhone-genveje (triage, forslag, udbakke, auto-svar) | BlueBubbles hvis Mac |
| 13 | Device handoff | ⏳ | Samtale-/UI-state via event-bus |
| 14 | Tredjeparts-API'er | ✅ værktøjsregister | MCP-klient |
| 15 | Sikkerhed/adgang | ✅ policy, PIN, audit, nødstop | Enhedstokens, revokering |
