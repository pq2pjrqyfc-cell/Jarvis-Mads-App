# Udviklingsplan

Intern styringsplan. Hver fase afsluttes med grønne tests og et git-tag som checkpoint.
Mads involveres kun ved credentials, betaling, sikkerhedskritiske valg og milepælsrapporter.

## Fase 1 – Fundament ✅ (v0.1)
Kerne, konfiguration, logging, sikkerhedslag (policy/PIN/audit/nødstop/injection-markering),
Markdown-hukommelse, model-router med budget og fallback, providers, orkestrator med værktøjer
og godkendelser, API, web-UI med partikel-avatar, browser-tale, Home Assistant. 27 tests.

## Fase 1.5 – v0.2 ✅
Test af v0.1 (10 fejl rettet), iPhone/iMessage-bro, secrets.env, selvtest og selvreparation af modelnavne, danske guides. 42 tests.

## Fase 2 – Stemme og baggrundsarbejde
- Lokal wake word "Jarvis" med openWakeWord / livekit-wakeword (træn custom model på syntetisk tale).
- Lokal dansk STT: faster-whisper med CoRal/Røst-model (dansk ASR); cloud-STT som fallback.
- TTS: dansk mandlig stemme. Kandidater: ElevenLabs/Azure (cloud, høj kvalitet) og Piper (lokal). Afprøves mod Q3.
- Lip-sync drevet af TTS-lydens amplitude/visemer i stedet for browserens boundary-events.
- Barge-in (afbryd Jarvis mens han taler).
- Opgavekø med checkpoints, genoptagelse og statusniveauer (stille/normal/detaljeret).

## Fase 3 – Personlige integrationer
- MCP-klient i kernen, så integrationer kan tilsluttes som MCP-servere uden kerneændringer.
- E-mail og kalender (Gmail/Google Calendar og/eller Microsoft 365). Læs = grøn, send/ændr = gul.
- Notifikationer (Web Push til telefon) og device handoff (samtale-id + UI-state synkroniseres via event-bus).
- Vektorindeks oven på Markdown-hukommelsen (lokale embeddings) til bedre semantisk søgning.

## Fase 4 – Computer- og browserstyring, vision
- Device agent på Windows (separat proces) med plan → udfør → verificér-loop, screenshots og tilladelser pr. app.
- Browserautomatisering (Playwright) i isoleret profil.
- Kamera/vision via multimodal model, kun efter eksplicit tilladelse pr. kilde.

## Fase 5 – Identitet, multi-user, selvforbedring
- Stemmeprofil (speaker verification) som ekstra signal; aldrig alene til røde handlinger.
- Flere brugerprofiler med separate tilladelser.
- Udviklingsagent: foreslår/bygger skills i sandbox, kører tests, ruller tilbage ved fejl. Kerneændringer kræver godkendelse.
- Adaptiv proaktivitet (lærer hvilke alerts der ignoreres).

## Afhængigheder af Mads
| Behov | Fase | Hvorfor |
|---|---|---|
| Mindst én AI API-nøgle (fx Gemini + Anthropic) | nu | Uden nøgle kører Jarvis offline |
| Valg af TTS-stemmeudbyder (evt. betalt) | 2 | Kvaliteten af dansk mandlig stemme |
| Home Assistant URL + token (hvis I har HA) | nu | Smart home |
| Google- eller Microsoft-konto til mail/kalender (OAuth) | 3 | E-mail/kalender |
