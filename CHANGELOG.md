# Ændringslog

## v1.2.0 – Fejlsøgnings-skill og selvforbedrende skills
- Ny indbygget skill teknisk-fejlsoegning (Mads' Claude-skill, v1.1): trin-for-trin fejlsøgning med sikkerhedstjek,
  hypoteser med status og verifikation. Aktiveres af fx "virker ikke", printer, wifi, bluescreen, driver.
- Selvforbedring: efter en fejlsøgning vurderer Jarvis sine svagheder, finder den bedste løsning online
  (officielle kilder først) og gemmer den med det nye værktøj skill_learn under "Lærte erfaringer".
  skill_update omskriver hele vejledningen (kun i en tur uden indhold udefra), skill_history og skill_rollback.
- Sikkerhed: erfaringer fra nettet skal have en kilde, filtreres for prompt injection, farlige kommandoer,
  download-links til programmer og hemmeligheder, højst 8 pr. dag, og markeres "fundet online".
- Rettede skills gemmes i data/skills/<navn>/ (originalen røres ikke), gammel version i history/, ændringslog.
- Synk til Claude: hver ændring laver data/skills/_claude_export/<navn>.zip til upload i Claude, og Jarvis giver besked.

## v1.1.0 – Opgaver rettet, skills, flere værktøjer og modeller
- FEJL RETTET: "Start" i Opgaver-fanen fejlede altid ("There is no current event loop") og efterlod en opgave,
  der stod som "arbejder" for evigt (og efter 3 af dem kunne ingen nye opgaver startes). Opgaver startes nu på
  serverens løkke, og hængende opgaver vises som "afbrudt" med Genoptag.
- Opgaver-fanen: statusmærke, tid, model, antal fejlede trin, "Vis trin", Kør igen, Slet, "Ryd færdige",
  opdaterer selv mens noget kører, og forklarer hvad der venter på godkendelse.
- Skills (agentskills/SKILL.md-format, som OpenJarvis/Claude): skills/ med python-expert, app-development,
  web-development, self-improvement, hud-design og deep-research. Den passende skill lægges automatisk i prompten.
  Nye værktøjer skill_list, skill_read, skill_create (Jarvis kan selv lære nye færdigheder; blokeret efter indhold udefra).
- 16 nye værktøjer: calculate, unit_convert, date_calc, weather, currency_convert, wikipedia, news_headlines,
  clipboard_read/write, system_stats, process_list, password_generate, random_pick, text_stats, qr_code, python_run.
- 9 nye modeller: lokale qwen3:8b, qwen2.5-coder:7b, deepseek-r1:8b, llama3.2:3b (bruges kun hvis hentet),
  gemini flash-lite, gpt-5-nano, samt stærke reserver gemini pro, gpt-5 og Claude Opus (tier 3, inden for budgettet).
  Nye modeller fra eksempelfilen kommer automatisk med i config/jarvis.yaml (slå fra med auto_add_models: false).

## v1.0.0 – Jarvis som skrivebordsprogram
- Ny `Jarvis.exe` (jarvis/desktopapp): eget vindue (Edge WebView2 via pywebview), ikon i proceslinjen og ved uret (pystray).
  Krydset skjuler vinduet, Jarvis kører videre (telefonen virker). Bakkemenu: Åbn, Åbn i browser, Genstart, Luk vinduet, Afslut helt.
- Starter selv Jarvis-kernen usynligt (venv pythonw) eller kobler på en, der allerede kører. Kun én app ad gangen.
- Indstillinger og mikrofontilladelse huskes (fast WebView2-profil i %LOCALAPPDATA%\Jarvis\webview).
- Nyt endpoint POST /api/system/shutdown (kræver token, logges i audit) så kernen kan stoppes pænt.
- scripts\build_desktop.bat bygger Jarvis.exe (PyInstaller) og Jarvis-Setup.exe (Inno Setup, uden administrator)
  med genvej i Start-menuen, på skrivebordet og valgfri autostart. Nyt ikon ui/assets/jarvis.ico.

## v0.7 (2026-11-27): lokal stemme på grafikkortet, push, Google Kalender, mus/tastatur-agent
- Stemmeserver (eget miljø, scripts/install_voice.bat): Røst-v3 (dansk Chatterbox, CoRal) som stemme,
  faster-whisper som lokal talegenkendelse, Resemblyzer som stemme-ID. Falder tilbage til Piper/browser.
- Wake word "Jarvis" og push-to-talk med lokal Whisper (også iPhone), ingen lyd til Google.
- Stemme-ID: "Lær min stemme" + "Kun min stemme må styre ting" (ukendt stemme = kun grønne handlinger).
- Web Push til låst iPhone/PC (RFC 8291/8292, krypteret), service worker, token-indtastning på hjemmeskærm-app.
- Google Kalender: opret/flyt (godkendelse), slet (PIN). Guide: docs/GUIDE_GOOGLE_KALENDER.md.
- Mus og tastatur-agent med skærmbilleder (rød + PIN hver gang, maks 20 trin, ingen koder/betalinger).

## v0.6 (2026-11-27): rigtigt ansigt, talende mund, budget 0,50 $, hukommelse i opgaver
- Dagsbudget 0,50 $ samlet for alle modeller. Betalte modeller springes over, hvis et svar kan sprænge loftet. At hæve loftet kræver PIN.
- "Start en baggrundsopgave" bruger det, du lige har bedt om. For mange trin fortsætter automatisk i baggrunden, og samtalen huskes.
- Ollama Cloud (OLLAMA_API_KEY) som ny udbyder (gemma4, gpt-oss) til 0 $ i budgettet.
- Avatar: 3.500 prikker aflæst fra billedet, mindre svæv, inderlæber/tænder/mundhule, 6 visemer fra lydanalyse.
- Stemme: Jarvis-klang, roligere Piper-tempo, valgfri britisk stemme til engelske svar.
- Billeder fra kamera/foto, læsning af PDF/Word/Excel, "lessons learned" ved fejl.
- Sikkerhed: PIN-lås efter 5 forsøg, spærring ved mange forkerte tokens, sikkerheds-headere.
- iPhone: appen henter altid nyeste version og genindlæser selv efter en opdatering.

## v0.5 (2026-11-27): Hue-fejl, nyt Jarvis-udseende, selvudvikling
- Hue: lyskommandoer ("sluk stuelyset", "tænd lyset i stuen") udføres nu direkte uden AI-model, så den lokale model
  ikke kan påstå at have slukket uden at gøre det. Bedre rum-genkendelse ("stuelyset" -> "Stue lys").
- Jarvis påstår aldrig at have udført en handling uden et rigtigt værktøjsresultat.
- Avatar: hver prik svæver for sig selv; munden har over-/underlæbe, kæbe og mundvige og formes efter lyden.
- HUD-udseende (ringe, ur, hjørner, Orbitron-skrift). Passer på iPhone 15 Pro Max uden at scrolle.
- Selvudvikling: code_list, code_read, code_propose (grøn), code_apply (rød + PIN, tests i sandkasse først),
  code_rollback. Sikkerhedslaget, kernens værktøjskontrol og eksisterende tests er låst (Q17). Ny sektion under System.

## v0.4 (2026-11-27): gennemgang af Q1-Q20
Se `docs/STATUS_Q1_Q20.md` for status pr. krav.
- Web-research (web_search, web_read) uden nøgle; lokale adresser blokeret.
- Filer (list/søg/læs/skriv) kun i brugerens mapper, .bak før overskrivning, Jarvis' data beskyttet.
- Computer: open_app (fast liste), open_url, open_file, system_info.
- Baggrundsopgaver med checkpoints, pause ved godkendelse, genoptag efter genstart (fanen "Opgaver").
- Påmindelser, morgenbriefing, notifikationer (alle enheder + skrivebord), statusniveau stille/normal/detaljeret.
- Daglig backup (14 gemmes), integrationer kan slås til/fra (til igen kræver PIN), forbrug pr. model.
- E-mail (IMAP/SMTP) og kalender (iCal) aktiveres via secrets.env.
- Fælles agent-løkke for chat og baggrundsopgaver; aktuel tid i systemprompten.

## v0.3 (2026-11-27)
- Philips Hue direkte via Hue Bridge (uden Home Assistant): "Forbind Hue" under System, parring med knaptryk,
  værktøjerne hue_status, hue_light (rum/lampe/alle, tænd/sluk, lysstyrke, farve) og hue_scene.
- Ny risikokategori "lights" (grøn): lys kan altid ændres tilbage, så det kræver ikke godkendelse hver gang.
- OpenAI gpt-5/o-modeller: ekstra plads til reasoning-tokens (tomt svar i testen på Mads' PC).
- Routeren behandler et tomt modelsvar som en fejl og går videre til næste model.

## v0.2.1 – 2026-11-27
- Lokal dansk stemme via Piper (`da_DK-talesyntese-medium`), med mundbevægelse styret af lydens styrke. Browserens stemme bruges kun som reserve.
- Lokal AI som standard til hverdagschat: Gemma 3 12B via Ollama (gratis, passer til RTX 4070). Cloud-modeller bruges kun til tunge opgaver.
- Guide tilpasset Mads' PC (kabelnetværk, forudinstalleret software).

## v0.2 – 2026-11-27
### Rettede fejl (fundet ved test af v0.1)
1. **Sikkerhed:** Nødstop stoppede ikke lokale kommandoer ("husk …" virkede stadig). Nu blokerer nødstop alt.
2. **Sikkerhed:** Godkendelser udløb aldrig. Nu udløber de efter 15 minutter.
3. Tom besked blev sendt til AI-modellen (spild af penge). Afvises nu lokalt.
4. Ubegrænset beskedlængde kunne give dyre kald. Grænse på 8.000 tegn.
5. "husk at" uden indhold gemte ordet "at" i hukommelsen.
6. Automatisk læring gemte hele spørgsmål ("Mads bor i Aarhus, kan du huske det…"). Nu kun selve faktummet.
7. Ugyldig hukommelsessektion eller tom tekst via API gav serverfejl 500. Nu 400 med forklaring.
8. Ollama blev kun opdaget ved opstart. Nu tjekkes hvert 30. sekund.
9. WebSocket virkede ikke uden ekstra pakke (`uvicorn[standard]` mangler). Rettet i afhængighederne.
10. `start_jarvis.bat` kunne efterlade en halv installation, og `.venv` i OneDrive ville synkronisere tusindvis af filer. Nu ligger den i `%LOCALAPPDATA%\Jarvis` og tjekker for Python.

### Forbedringer
- iPhone-bro til iMessage via Genveje: triage af indgående beskeder, svarforslag med godkendelse, udbakke, auto-svar til udvalgte kontakter (kræver PIN), "Spørg Jarvis" via Siri.
- `config/secrets.env` til nøgler (nemmere end miljøvariabler, aldrig i git).
- Selvtest af modeller: `test_noegler.bat`, `python -m jarvis --check` og knap i UI'et.
- Forståelige fejlbeskeder fra udbydere (ugyldig nøgle, kvote, ukendt model).
- Selvreparation: udgået modelnavn (404) → Jarvis finder nyeste model i samme familie og husker den.
- Opdaterede standardmodeller (`gemini-flash-latest`, `gpt-5-mini`, Claude 5.5-familien).
- Samtalelog som Markdown pr. dag (episodisk hukommelse).
- Budgetadvarsel ved 80 % forbrug, vist som notifikation.
- UI: notifikationer, liste over ventende godkendelser, iPhone-status, modeltest.
- `--host 0.0.0.0` viser adresse og token til telefon og genveje.
- Trin-for-trin guides på dansk.
- 42 automatiske tests (før 27).

## v0.1 – 2026-11-27
Fundament: kerne, sikkerhedslag, Markdown-hukommelse, model-router, partikel-avatar, browser-tale, Home Assistant.
