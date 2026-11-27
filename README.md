# Jarvis

Personligt AI-assistentsystem for Mads. Rolig, dansktalende, med hukommelse, sikkerhedslag,
økonomisk model-routing og en holografisk partikel-avatar bygget fra Mads' eget referencebillede.

**Status: v0.1 (fundament).** Se [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) for faser.

## Hvad virker nu (testet)
- Web-UI (PC, telefon, tablet) med animeret partikel-avatar og 7 tilstande (standby, lytter, tænker, taler, arbejder, godkendelse, fejl)
- Tale i browser: push-to-talk, valgfri "Jarvis"-wake word, oplæsning med mundbevægelse (Chrome/Edge)
- Markdown-hukommelse (`data/memory/JARVIS_MEMORY.md` + sektionsfiler), søgning, glem, versionering og gendannelse
- Model-router: billigste egnede model, fallback ved fejl, dag/uge/måned-budget, offline-tilstand
- Providers: Ollama (lokal), OpenAI, Anthropic, Google Gemini (kræver API-nøgler)
- Sikkerhedslag uafhængigt af AI'en: grøn/gul/rød, PIN til røde handlinger, nødstop, hash-kædet audit-log
- Smart home via Home Assistant (når `HA_URL` og `HA_TOKEN` er sat)

## Kom i gang (Windows)
```powershell
git clone https://github.com/pq2pjrqyfc-cell/Jarvis-Mads-App.git
cd Jarvis-Mads-App
py -m venv .venv; .venv\Scripts\activate
pip install -e .[dev]
python -m jarvis            # åbner browseren automatisk
```
Eller dobbeltklik `start_jarvis.bat`.

Tilføj mindst én AI-model (ellers kører Jarvis i offline-tilstand):
```powershell
setx GEMINI_API_KEY "..."      # billigst til hverdagschat
setx ANTHROPIC_API_KEY "..."   # stærkere opgaver
# eller gratis/lokalt: installer Ollama og kør `ollama pull llama3.2`
```
Et almindeligt ChatGPT/Claude/Gemini-abonnement giver **ikke** API-adgang; nøgler oprettes i
udbydernes developer-konsoller og afregnes efter forbrug.

Fra telefonen på samme netværk: `python -m jarvis --host 0.0.0.0` og åbn linket med din PC's IP.

## Tests
```
pip install -e .[dev]
pytest
```

## Dokumentation
| Dokument | Indhold |
|---|---|
| [PROJECT_DEFINITION](docs/PROJECT_DEFINITION.md) | Mads' krav Q1–Q20 (autoritativ) |
| [PROJECT_BLUEPRINT](docs/PROJECT_BLUEPRINT.md) | Samlet arkitektur, komponenter, dataflow |
| [DEVELOPMENT_PLAN](docs/DEVELOPMENT_PLAN.md) | Faser og checkpoints |
| [SECURITY](docs/SECURITY.md) | Sikkerhedsmodel |
| [MEMORY_ARCHITECTURE](docs/MEMORY_ARCHITECTURE.md) | Hukommelse |
| [INTEGRATIONS](docs/INTEGRATIONS.md) | Integrationslag og prioritering |
| [TESTING_STRATEGY](docs/TESTING_STRATEGY.md) | Test |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | Drift, backup, opdatering |
| [DECISION_LOG](docs/DECISION_LOG.md) | Tekniske beslutninger og begrundelser |
| [RESEARCH](docs/RESEARCH.md) | Research og kilder |
