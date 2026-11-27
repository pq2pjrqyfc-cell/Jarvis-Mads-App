# Beslutningslog

| # | Dato | Beslutning | Begrundelse | Alternativer |
|---|---|---|---|---|
| 1 | 2026-11-27 | Python-kerne (FastAPI) på Mads' Windows-PC | Bedste økosystem for AI, lyd (whisper, openWakeWord) og automatisering; PC er altid tilgængelig | Node/TypeScript-kerne; cloud-server (dyrere, mindre privat) |
| 2 | 2026-11-27 | Web/PWA-UI for alle enheder | Én kodebase til PC, telefon og iPad; ingen app-store; native apps kan komme senere for baggrundslytning | Electron, Flutter, native iOS/Android |
| 3 | 2026-11-27 | Egen tynd router frem for LiteLLM som afhængighed | Fuld kontrol over billigste-først-logik, budget og fallback med få linjer; LiteLLM kan indsættes som provider senere | LiteLLM Router/Proxy, OpenRouter |
| 4 | 2026-11-27 | Sikkerhedspolicy som deterministisk kode, ikke prompt | Q17: AI må ikke kunne omgå sine egne regler | LLM-baseret vurdering (kan manipuleres) |
| 5 | 2026-11-27 | Markdown-filer som hukommelsens kilde + søgeindeks ovenpå | Q7-krav, læsbar og redigerbar, git-/OneDrive-venlig | Ren vektor-DB (uigennemsigtig), graf-DB (kompleks) |
| 6 | 2026-11-27 | Avatar som canvas-partikelsystem samplet fra referencebilledet | Bevarer Mads' egen identitet præcist, kører på alle enheder uden GPU-krav | Three.js 3D-mesh (senere), video-avatar |
| 7 | 2026-11-27 | Browserens Web Speech API som midlertidig stemme | Giver tale nu uden installation. Afviger midlertidigt fra Q5 (lokal wake word), da Chrome sender lyd til Google, og er derfor slået fra som standard | Lokal openWakeWord + faster-whisper (fase 2) |
| 8 | 2026-11-27 | Tool-kald via `<tool>{json}</tool>`-konvention | Virker ens på tværs af alle providers inkl. lokale modeller | Native function calling pr. provider (kan tilføjes som optimering) |
| 9 | 2026-11-27 | Modelnavne i config er udgangspunkt og skal verificeres mod udbydernes aktuelle modellister ved opsætning | Modelnavne skifter hurtigt | – |
| 10 | 2026-11-27 | iMessage via iPhone-genveje (Shortcuts) frem for Mac-bro | Mads har Windows; Apple har intet iMessage-API; genveje kører på hans egen iPhone og sender fra hans eget nummer. BlueBubbles (kræver Mac) kan tilføjes som alternativ transport bag samme API | BlueBubbles + Mac, betalte iMessage-API'er (andet nummer) |
| 11 | 2026-11-27 | Svar til kontakter uden for auto-listen kræver altid godkendelse, også med stående tilladelse | Indgående beskeder er utroværdige; et fejlagtigt auto-svar er en ekstern handling, der ikke kan fortrydes | – |
| 12 | 2026-11-27 | Nøgler i `config/secrets.env` (gitignoreret) som alternativ til miljøvariabler | Mads er ikke udvikler; Notesblok er lettere end `setx` | Windows Credential Manager (planlagt senere) |
| 13 | 2026-11-27 | Python-venv i `%LOCALAPPDATA%\Jarvis` | Projektmappen ligger i OneDrive; tusindvis af venv-filer bør ikke synkroniseres | – |
