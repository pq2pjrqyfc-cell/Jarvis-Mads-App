# Status: projektdefinition Q1–Q20 mod Jarvis v0.4

Gennemgået 27-11-2026. Hvert krav i projektdefinitionen er tjekket mod koden.

**Forklaring:**
- ✅ **Udført:** findes i Jarvis og er testet.
- 🟡 **Delvist:** grundlaget findes, men der mangler noget.
- ⏳ **Mangler:** næste fase.
- 🔒 **Kræver dig:** virker, når du selv indsætter login eller nøgle.
- 🚫 **Platformgrænse:** kan ikke løses med nuværende teknik.

Tests: 69 automatiske tests, alle bestået. Afsnit 2 viser, hvad v0.4 tilføjede i denne gennemgang.

## 1. Status pr. beslutning

| Q | Krav | Status | Hvor / hvad |
|---|------|--------|-------------|
| **Q1** | Fuldt assistentsystem, ikke kun chatbot | ✅ | Hukommelse, værktøjer, baggrundsopgaver, research, filer, smart home |
| Q1 | Flere enheder (PC, telefon, iPad) | 🟡 | Web-app/PWA på alle enheder i hjemmenettet. Uden for hjemmet kræver det Tailscale (ikke installeret endnu) |
| Q1 | Synkroniseret hukommelse, samtaler, opgaver, indstillinger | ✅ | Alt ligger centralt på PC'en, så alle enheder ser det samme |
| Q1 | Computer control, internet, e-mail, kalender, smart home | 🟡 | Se Q13 og Q16. Kameraer mangler |
| **Q2** | Grøn/gul/rød autonomi | ✅ | `security/policy.py`. Separat lag uden for AI'en |
| Q2 | Tilladelser kan tilpasses, kritiske regler kan ikke omgås | ✅ | Stående tilladelser (med PIN) kun for gule kategorier. Røde kan aldrig frigives |
| **Q3** | Personlighed: rolig, tør humor, direkte, "hr." | ✅ | `personality.py` |
| Q3 | Dansk som standard, engelsk når du taler engelsk | ✅ | Systemprompt |
| Q3 | Mandlig, naturlig dansk stemme | 🟡 | Piper `da_DK-talesyntese` (lokal mandestemme). En mere "britisk Jarvis"-klang kræver en betalt stemme (fx ElevenLabs) |
| **Q4** | Hybrid lokal + cloud, model-agnostisk, automatisk modelvalg | ✅ | Gemma 3 lokalt + Gemini, Claude og OpenAI. Router med fallback |
| Q4 | Abonnement ≠ API | ✅ | Dokumenteret. Nøglerne er sat i `secrets.env` |
| **Q5** | Wake word "Jarvis" | 🟡 | Virker i browseren (Chrome/Edge), men browserens talegenkendelse sender lyd til Google. Lokalt wake word (openWakeWord) er næste fase |
| Q5 | Fortsat samtale uden wake word, standby bagefter | ✅ | 20 sekunders opfølgningsvindue |
| Q5 | Push-to-talk / knap | ✅ | Mikrofonknappen |
| Q5 | Baggrundslytning på iPhone/Android | 🚫 | iOS tillader ikke, at en app eller hjemmeside lytter i baggrunden. Brug "Hey Siri → Spørg Jarvis" via Genveje i stedet (iPhone-guiden) |
| **Q6** | PIN ved følsomme handlinger | ✅ | PBKDF2-hash, kræves ved røde handlinger og ændring af tilladelser |
| Q6 | Stemmeidentifikation | ⏳ | Næste fase (kræver lokal lydbehandling, se Q5) |
| Q6 | Multi-user-arkitektur | 🟡 | Ejer + PIN. Separate profiler for familien er ikke bygget |
| **Q7** | Markdown-hukommelse `JARVIS_MEMORY.md` + 12 sektioner | ✅ | `data/memory/` med opdelte filer og et samlet overblik |
| Q7 | Automatisk læring, søg, se, ret, slet, husk/glem | ✅ | Fanen "Hukommelse", kommandoerne "husk …" og "glem …" |
| Q7 | Indeks/retrieval i stedet for at læse alt | ✅ | Søgning, kun relevant kontekst sendes med |
| Q7 | Versionsstyring og backup | ✅ | Historik pr. ændring + **ny daglig backup (v0.4)** |
| **Q8** | Hybrid, adgangskontrol, backups | ✅ | Token-adgang, kun hjemmenetværk, daglig backup |
| Q8 | Kryptering af data på disken | 🟡 | Ikke krypteret endnu. Anbefaling: slå BitLocker til på PC'en (Windows 11 Home har "Enhedskryptering") |
| **Q9** | Cyan partikelansigt fra dit referencebillede | ✅ | `ui/avatar.js` |
| Q9 | Lip-sync og 7 animationstilstande | ✅ | Mund styret af stemmens lydstyrke |
| Q9 | Dashboard: opgaver, smart home, modeller, hukommelse, system | ✅ | Fanerne Samtale, **Opgaver (ny)**, Hukommelse og System |
| Q9 | Kalender- og e-mail-paneler | 🟡 | Kan bruges via chat. Egne paneler mangler |
| **Q10** | Baggrundsarbejde, flere opgaver spores hver for sig | ✅ | **Nyt:** baggrundsopgaver (op til 3 ad gangen) |
| Q10 | Afslutningsrapport, problemer rapporteres | ✅ | **Nyt:** notifikation med rapport |
| Q10 | Stille/normal/detaljeret status | ✅ | **Nyt:** under System → Indstillinger |
| **Q11** | Adaptiv proaktivitet | 🟡 | **Nyt:** påmindelser og morgenbriefing. Jarvis lærer endnu ikke, hvilke beskeder du ignorerer |
| **Q12** | Notifikationer på tværs af enheder | 🟡 | **Nyt:** vises på alle åbne enheder og som skrivebordsnotifikation på PC'en. Push til en lukket telefon kræver HTTPS (Tailscale), næste fase |
| Q12 | Enhedsskift (handoff) | 🟡 | Samtale og opgaver ligger centralt, så du kan fortsætte på en anden enhed. Jarvis foreslår ikke selv at skifte |
| **Q13** | Programmer: åbne | ✅ | **Nyt:** `open_app`, `open_url`, `open_file` (gul: kræver godkendelse) |
| Q13 | Filer: finde, læse, oprette, redigere | ✅ | **Nyt:** kun i dine egne mapper, med .bak-kopi før overskrivning |
| Q13 | Browser og research | ✅ | **Nyt:** websøgning og læsning af sider |
| Q13 | Fuld mus/tastatur-styring af programmer og formularer | ⏳ | Næste fase: et separat, isoleret agent-lag med skærmbilleder (bevidst ikke bygget uden ekstra sikkerhed) |
| Q13 | Systemadministration og installationer | 🟡 | `system_info` (læs). Installationer gør Jarvis ikke selv |
| **Q14** | Modulære værktøjer og integrationer | ✅ | Hver integration er sit eget modul og kan slås fra |
| Q14 | Selvudvidelse (opdage, researche, foreslå værktøjer) | ✅ | v0.5: Jarvis kan læse og ændre sin egen kode via forslag, sandkasse-tests og din PIN. Installerer ikke pakker selv (bevidst) |
| **Q15** | Billigste model først, eskalering efter opgave | ✅ | Router: lokal → billig → stærk |
| Q15 | Budgetter dag/uge/måned, alarmer, fallback | ✅ | $1/$5/$15. Kun gratis modeller over budget |
| Q15 | Forbrug pr. model | ✅ | **Nyt:** vises under System |
| Q15 | STT/TTS-specialmodeller | 🟡 | TTS lokal (Piper). STT er browserens |
| **Q16.1** | AI-udbydere | ✅ | 4 udbydere + lokal |
| Q16.2 | Enheder | 🟡 | Se Q1 |
| Q16.3 | Computer control | 🟡 | Se Q13 |
| Q16.4 | Internet og browser | ✅ | **Nyt** |
| Q16.5 | Filer og dokumenter | ✅ | v0.6: tekst, PDF, Word og Excel kan læses |
| Q16.6 | E-mail | 🔒 | **Nyt:** læs indbakke + send (med godkendelse). Kræver `EMAIL_ADDRESS` og `EMAIL_APP_PASSWORD` i `secrets.env` |
| Q16.7 | Kalender | 🔒 | **Nyt:** læs aftaler. Kræver `CALENDAR_ICS_URL` i `secrets.env`. Oprettelse af aftaler er næste fase |
| Q16.8 | Smart home | ✅ | Philips Hue direkte + Home Assistant (🔒 URL/token) |
| Q16.9 | Kameraer og vision | ✅ | v0.6: kamera/foto-knap i appen, billedet sendes til en model der kan se. Faste kameraer mangler |
| Q16.10 | Mikrofon, wake word, STT, stemme-ID | 🟡 | Se Q5/Q6 |
| Q16.11 | Taleoutput og lip-sync | ✅ | |
| Q16.12 | Notifikationer | 🟡 | Se Q12 |
| Q16.13 | Handoff | 🟡 | Se Q12 |
| Q16.14 | Generisk integrationslag | ✅ | Værktøjsregister. iPhone-bro via Genveje |
| Q16.15 | Sikkerhed: auth, permissions, secrets, audit, revokering | ✅ | **Nyt:** slå hver integration til/fra (til igen kræver PIN) |
| **Q17** | Separat sikkerhedslag, audit-log, nødstop | ✅ | Hash-kædet audit-log, kill switch |
| Q17 | Mistænkelig aktivitet | ✅ | Prompt injection blokeres. v0.6: PIN-lås efter 5 forsøg, spærring + advarsel ved mange forkerte login |
| **Q18** | Fallback til anden model/udbyder | ✅ | **Nyt:** også ved tomme svar |
| Q18 | Genoptag fra checkpoint | ✅ | **Nyt:** baggrundsopgaver gemmes efter hvert trin |
| Q18 | Gendan fra backup | 🟡 | Backups laves dagligt. Gendannelse er manuel (udpak zip-filen) |
| Q18 | Lærer af fejl (lessons learned) | ✅ | v0.6: værktøjsfejl skrives i hukommelsen under 'Lessons Learned' |
| **Q19** | Tests, dokumentation, rollback | ✅ | 80 tests, git-historik, CHANGELOG, rollback af kodeændringer |
| Q19 | Isoleret test af nye skills før brug | ✅ | v0.5: alle tests køres i en sandkasse-kopi, før en kodeændring lægges ind |
| **Q20** | Research, blueprint, autonom faseopdelt implementering | ✅ | `docs/RESEARCH.md`, `PROJECT_BLUEPRINT.md`, `DEVELOPMENT_PLAN.md` |

## 2. Nyt i v0.4 (bygget i denne gennemgang)
1. **Web-research:** `web_search`, `web_read` (ingen nøgle). Lokale adresser er blokeret.
2. **Filer:** `files_list`, `files_search`, `files_read`, `files_write`. Kun i dine egne mapper, og Jarvis' data er beskyttet.
3. **Computer:** `open_app` (fast liste af programmer), `open_url`, `open_file` og `system_info`.
4. **Baggrundsopgaver:** fanen "Opgaver". Opgaverne har checkpoints og pauser ved godkendelse. De kan genoptages efter genstart.
5. **Påmindelser:** forstår fx "18:30", "i morgen kl 8" og "om 20 minutter".
6. **Morgenbriefing:** standard kl. 08:00, kan ændres under System.
7. **Notifikationer:** alle åbne enheder, skrivebordsnotifikationer på PC'en, og vigtige læses højt.
8. **Statusniveau:** stille, normal eller detaljeret.
9. **Daglig backup:** gemmes i `data/backups`, de 14 nyeste beholdes. Knappen "Lav backup nu".
10. **Integrationer til/fra:** pr. integration. At slå til igen kræver PIN.
11. **E-mail og kalender:** aktiveres, når du har sat oplysningerne (se afsnit 4).
12. **Forbrug pr. model** vises under System.

## 3. Næste faser (prioriteret)
1. **Lokal stemme ind:** wake word (openWakeWord) og dansk talegenkendelse (faster-whisper) på PC'en. Så forlader lyd ikke PC'en, og stemme-ID bliver muligt.
2. **Tailscale:** Jarvis uden for hjemmet og rigtige push-notifikationer til telefonen.
3. **Billede og kamera:** upload billeder i chatten og et vision-værktøj.
4. **Computer-agent:** mus og tastatur med skærmbilleder, i et isoleret lag med godkendelse pr. session.
5. **Dokumenter:** læse Word, Excel og PDF. Oprette aftaler i kalenderen.
6. **Adaptiv proaktivitet:** lære af ignorerede notifikationer. Familieprofiler.

## 4. Det du selv kan aktivere (🔒)
Skriv i `config/secrets.env`. Indsæt aldrig nøgler i chatten.
- **Gmail:**
  1. Slå totrinsbekræftelse til på din Google-konto.
  2. Gå til https://myaccount.google.com/apppasswords og opret en app-adgangskode med navnet "Jarvis".
  3. Indsæt adgangskoden i `EMAIL_APP_PASSWORD=`, og skriv din Gmail-adresse i `EMAIL_ADDRESS=`.
- **Google Kalender:**
  1. Åbn kalenderen på PC'en og gå til Indstillinger.
  2. Vælg din kalender og find "Hemmelig adresse i iCal-format".
  3. Kopiér adressen ind i `CALENDAR_ICS_URL=`.
- **Home Assistant:** `HA_URL=` og `HA_TOKEN=` (kun hvis du bruger det; Hue virker uden).
