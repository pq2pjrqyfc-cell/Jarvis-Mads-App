# Jarvis – Projekt-blueprint

Afledt af [PROJECT_DEFINITION.md](PROJECT_DEFINITION.md) (Q1–Q20). Dette er den interne styringsplan.

## 1. Overblik
```
 Enheder (PC, laptop, telefon, iPad)          Jarvis Core (Mads' PC, altid tændt)
 ┌──────────────────────────────┐   HTTPS/WS  ┌──────────────────────────────────────────────┐
 │ Web/PWA-UI + partikel-avatar │ ──────────▶ │ API-gateway (token, enhedsidentitet)         │
 │ Mikrofon / højttaler         │ ◀────────── │ Event-bus (tilstand, notifikationer, handoff)│
 │ Device agent (computer use)  │             │ Orkestrator (Assistant)                      │
 └──────────────────────────────┘             │   ├─ Personlighed                            │
                                              │   ├─ Hukommelse (Markdown + indeks)          │
                                              │   ├─ Model-router + budget + fallback        │
                                              │   ├─ Værktøjsregister / integrationer (MCP)  │
                                              │   └─ Opgavekø (baggrundsarbejde, checkpoints)│
                                              │ Sikkerhedslag (policy, PIN, audit, nødstop)  │
                                              └──────────────────────────────────────────────┘
                                                   │ lokale modeller (Ollama)  │ cloud-API'er
```

## 2. Komponenter og ansvar
| Komponent | Modul | Status |
|---|---|---|
| Konfiguration (YAML + miljø-hemmeligheder) | `jarvis/config.py` | ✅ |
| Logging (JSON, maskering af hemmeligheder) | `jarvis/logging_setup.py` | ✅ |
| Event-bus / avatar-tilstande | `jarvis/events.py` | ✅ |
| Sikkerhedslag: policy, PIN, audit, injection | `jarvis/security/` | ✅ |
| Hukommelse | `jarvis/memory/store.py` | ✅ (nøgleordssøgning; vektorindeks i fase 3) |
| Model-providers + router + forbrugsregnskab | `jarvis/models/` | ✅ |
| Personlighed | `jarvis/personality.py` | ✅ |
| Orkestrator m. værktøjskald og godkendelser | `jarvis/core/assistant.py` | ✅ |
| HTTP/WebSocket API | `jarvis/server/app.py` | ✅ |
| Web-UI, avatar, browser-tale | `ui/` | ✅ |
| Smart home (Home Assistant) | `jarvis/tools/home_assistant.py` | ✅ (kræver HA) |
| Lokal wake word + STT + TTS | `jarvis/voice/` | ⏳ fase 2 |
| Opgavekø, baggrundsarbejde, checkpoints | `jarvis/tasks/` | ⏳ fase 2 |
| E-mail/kalender (Gmail/Outlook/Google Calendar) | `jarvis/tools/` | ⏳ fase 3 |
| Device agent: computer- og browserstyring | `agent/` | ⏳ fase 4 |
| Kamera/vision | `jarvis/tools/vision.py` | ⏳ fase 4 |
| Notifikationer + device handoff | `jarvis/devices/` | ⏳ fase 3 |
| Multi-user + stemmeprofiler | `jarvis/security/identity.py` | ⏳ fase 5 |
| Selvforbedring (sandbox, test, rollback) | `jarvis/devagent/` | ⏳ fase 5 |

## 3. Dataflow for én forespørgsel
1. Input (tekst/tale) → API med enheds-token → audit `user_message`.
2. Lokale kommandoer (husk/glem/status) håndteres uden model (gratis, hurtigt).
3. Ellers: `memory.context_for()` henter profil, præferencer og relevante punkter (ikke hele hukommelsen).
4. `classify()` → opgavetype → router vælger billigste egnede tilgængelige model inden for budget.
5. Modellen svarer eller foreslår `<tool>`-kald. Hvert kald → `Policy.evaluate()`:
   grøn = udfør, gul = stående tilladelse eller godkendelse, rød = godkendelse + PIN.
6. Værktøjsresultater returneres til modellen indpakket som `<untrusted>` data.
7. Svar → UI (tekst + tale + avatar-tilstand). Tydelige fakta/præferencer gemmes automatisk.

## 4. Designprincipper
- **Provider-agnostisk:** identitet, personlighed, hukommelse og skills ligger i Jarvis, ikke hos en udbyder.
- **Sikkerhed uden for AI'en:** modellen foreslår, policy-motoren bestemmer.
- **Økonomi som standard:** billigste tilstrækkelige model; eskalering efter behov.
- **Grundigt fundament, trinvis udrulning:** hver fase har tests og checkpoint (git-tag).
- **Brugerkontrol:** hukommelse er læsbar Markdown; nødstop altid tilgængeligt.
