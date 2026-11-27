# Jarvis – Projektdefinition (Q1–Q16)
**Version:** 1.0  
**Status:** Grill Me – 20 af 20 spørgsmål besvaret

## Formål og vision
Jarvis skal være et fuldt personligt AI-assistentsystem inspireret af Iron Man/Jarvis – ikke blot en chatbot. Systemet skal kunne tale naturligt, forstå personlig kontekst, huske, planlægge, undersøge og udføre opgaver på tværs af tjenester og enheder. Arkitekturen designes samlet fra starten, mens implementeringen foregår trinvist.

## Grill Me-beslutninger

### Q1 – Vision
- Fuldt AI-assistentsystem, ikke kun chatbot.
- Naturlig stemmesamtale, personlig kontekst, hukommelse, kontinuitet og reel opgaveudførelse.
- Flere enheder: desktop, stationær PC, laptop, telefon, tablet/iPad og fremtidige enheder.
- Synkroniseret hukommelse, samtaler, opgaver, indstillinger og præferencer.
- Computer control, internet/research, e-mail, kalender, smart home, kameraer og mikrofoner, efter tilladelser.
- Kan arbejde på flere enheder samtidig.
- Systemarkitektur defineres fuldt fra start; udvikling sker trinvis.

### Q2 – Autonomi og tilladelser
Ønsket autonomi omkring 95 % ved rutineopgaver, med sikkerhedsgrænser:
- **Grøn:** Research, opsummering, organisering, rutineopgaver og forberedelse – autonomt.
- **Gul:** Beskeder, e-mail, kalenderændringer og bookinger – styret af tilladelser.
- **Rød:** Køb/betalinger, irreversible handlinger, sletning af vigtig data, sikkerhed/adgang og systemændringer – kræver godkendelse.
- Tilladelser kan konfigureres og tilpasses, men kritiske sikkerhedsregler må ikke omgås.

### Q3 – Personlighed og kommunikation
- Rolig, intelligent, hurtig til at forstå.
- Tør humor/sarkasme når passende.
- Ikke overdrevent begejstret; undgå gentagne standardfraser.
- Direkte og ærlig; udfordrer dårlige beslutninger og foreslår bedre alternativer.
- Gør tydeligt opmærksom på, når den undersøger eller arbejder.
- Kort eller detaljeret efter behov.
- Dansk som standardsprog; svar på engelsk, når brugeren taler engelsk; håndter blandede sprog.
- Mandlig stemme inspireret af britisk Jarvis, men naturlig på dansk.
- Eksempler: “Hvordan kan jeg hjælpe dig i dag, hr.?”, “Jeg lytter, hr.”, “Et øjeblik, hr. Jeg undersøger det.”, “Selvfølgelig. Jeg tager mig af det.”

### Q4 – AI-arkitektur
- Hybrid lokal + cloud.
- Cloud når det giver bedst intelligens/funktionalitet; lokale modeller/tjenester til privatliv, hastighed, offline og økonomi.
- Model-agnostisk: Jarvis’ identitet, personlighed, hukommelse og skills er uafhængige af leverandør.
- Udbydere kan skiftes uden at miste systemets state.
- Automatisk modelvalg efter opgave.
- Mulige udbydere: OpenAI/ChatGPT, Anthropic/Claude, Google Gemini, lokale modeller og fremtidige udbydere.
- Skel tydeligt mellem API, abonnement, integration og adgangsbegrænsninger; antag ikke, at et almindeligt abonnement giver API-adgang.

### Q5 – Aktivering
- Wake word “Jarvis”, helst lokalt registreret.
- Undgå unødvendig kontinuerlig cloud-streaming af lyd.
- Efter aktivering kan samtalen fortsætte naturligt uden gentagelse af wake word ved hver tur.
- Standby efter samtalen.
- Alternativer: app, knap og push-to-talk.
- Multi-device hvor det er muligt; undersøg især OS-begrænsninger på iOS/Android for baggrundslytning.

### Q6 – Identitet og autentifikation
- Kombination af stemmeidentifikation og personlig stemmeprofil.
- Ekstra verificering ved følsomme handlinger (PIN, biometrisk verificering på telefon m.m.).
- Multi-user-arkitektur fra starten; Mads er indledningsvist administrator med fulde rettigheder.
- Senere separate profiler og tilladelser til familie/andre brugere.
- Stemme alene er ikke tilstrækkelig til kritiske handlinger på grund af spoofing/deepfake-risiko.

### Q7 – Hukommelse
Lagdelt hukommelse:
- Personlig
- Samtaler
- Viden
- Projekter
- Episodisk
- Proceduremæssig
- Arbejdshukommelse
- Feedback og lærte præferencer

Jarvis skal automatisk gemme relevante oplysninger, beslutninger, projektstatus, præferencer og læring. Brugeren skal kunne søge, se, rette, slette og bede Jarvis om at huske/glemme. Undgå unødigt hukommelsesrod.

**Krav om Markdown-hukommelse:** En central, læsbar fil – foreløbigt `JARVIS_MEMORY.md` – er fundamentet. Vigtige oplysninger, som Jarvis vurderer relevante at huske, skal gemmes i Markdown. Ved aktivering/opgaver hentes den nyeste relevante kontekst.

Foreslåede sektioner: User Profile, Preferences, Personality, Important Decisions, Projects, Ongoing Tasks, Important Relationships, Learned Behaviors, Skills & Workflows, System Configuration, Lessons Learned og Historical Memory.

Undgå at læse enorme filer ukritisk ved hver forespørgsel; byg indeks/retrieval og eventuelt opdelte Markdown-filer med central oversigt. Versionsstyring, backup og brugerens kontrol er nødvendigt.

### Q8 – Privatliv, data og cloud
- Brugeren accepterer relevante persondata, integrationer og cloud-behandling/-lagring, hvor det er nyttigt.
- Ikke et local-only-system.
- Funktionalitet og intelligens prioriteres i hybridarkitektur.
- Sikkerhed: kryptering, adgangskontrol, backups, kontrol over data og integrationer.

### Q9 – Visuel identitet og interface
- Brugerens uploadede referencebillede med cyan/blå holografisk punkt-/partikelansigt på mørk baggrund er den primære visuelle retning.
- Ikke en generisk Iron Man-avatar.
- Avatar skal føles levende med ansigtsanimation og lip-sync til Jarvis’ stemme.
- Animationstilstande: standby, lytter, tænker, taler, arbejder, kræver godkendelse, fejl/opmærksomhed.
- Cyan/blå holografisk identitet og mørk baggrund.
- Undersøg real-time facial animation, lip-sync, voice-to-animation og relevante 2D/3D/particle-teknologier.

Interface:
- Central AI-visualisering.
- Tydelig status til enhver tid.
- Ikoner/funktioner for kalender, e-mail, smart home, computer control, web/research, opgaver, hukommelse, projekter, kamera/vision, systemstatus, AI-modeller og værktøjer.
- Elegant/minimal hovedskærm kombineret med avanceret dashboard for opgaver, kalender, e-mails, smart home, computerstatus, modeller, hukommelse, skills og systemstatus.
- Iron Man/Jarvis-inspireret, men særskilt og moderne design.

### Q10 – Arbejdsmetode
- Kombination af muligheder; baggrundsarbejde som standard.
- Rutineopgaver udføres stille i baggrunden.
- Store opgaver kan vises med status/progress.
- Vigtige fund rapporteres.
- Problemer og uventede situationer rapporteres med forslag.
- Spørg kun, når brugerbeslutning eller godkendelse er nødvendig.
- Langvarige opgaver fortsætter autonomt, hvor teknisk muligt, også når brugeren er inaktiv.
- Kort afslutningsrapport.
- Flere samtidige opgaver spores individuelt.
- Brugeren kan vælge stille/normal/detaljeret status; undgå trivielle opdateringer.

### Q11 – Proaktivitet
**Adaptiv proaktivitet.**
- Lærer vaner og præferencer.
- Overvåger relevante områder, som brugeren tillader.
- Forudser behov og foreslår før problemer opstår.
- Prioriterer information og minimerer afbrydelser.
- Tilpasser sig brugerens tilgængelighed.
- Lærer af reaktioner, f.eks. hvilke alerts brugeren ignorerer.
- Skelner mellem vigtigt og trivielt.
- Tager initiativ inden for tilladelses- og sikkerhedsregler.

### Q12 – Notifikationer og enhedsskift
- Ved vigtige forhold sendes først en notifikation, eksempelvis til telefonen, om at Jarvis har noget vigtigt.
- Brugeren vælger enhed til at åbne/interagere.
- Jarvis giver først kort kontekst.
- Jarvis vurderer, om en anden enhed egner sig bedre, foreslår skift og spørger.
- Samtale, opgave, kontekst og relevant UI-state overføres sømløst mellem enheder.
- Eksempel: kort briefing på telefon; detaljeret kalender, dokument eller research på PC.

### Q13 – Fuld computer control
Jarvis skal kunne fungere som fuld computeragent:
- Programmer: åbne, navigere, betjene og lukke.
- Filer: finde, læse, oprette, redigere, organisere, flytte og håndtere.
- Browser: søge, navigere, bruge hjemmesider, formularer og web-workflows.
- Produktion: dokumenter, regneark, præsentationer, kode, billeder og andre leverancer.
- Systemadministration: fejlsøgning, indstillinger, konfiguration og installationer med tilladelser.
- Generel agent: planlægge og udføre flertrinsopgaver på tværs af apps.
- Planlæg, udfør, verificér, håndtér fejl – ikke blind klikning.
- Risikobaserede tilladelser; installationer, systemændringer, sikkerhedsindstillinger, scripts og irreversible handlinger kræver passende godkendelse.
- Overtagelse/control af computer kræver forudgående tilladelse.

### Q14 – Skills, værktøjer og selvudvidelse
**Adaptiv selvudvidelse.**
- Opdager manglende værktøj, integration eller capability.
- Researcher mulige løsninger.
- Evaluerer kvalitet, sikkerhed, pris, kompatibilitet og vedligeholdelse.
- Anbefaler additions.
- Installation/konfiguration autonomt kun inden for tilladte rammer; ellers anmod om godkendelse.
- Udvikler skills/workflows over tid.
- Informerer om betydelige forbedringer.
- Ingen ukontrolleret installation eller privilege escalation.
- Modulære provider-integrationer; adgang kan ændres uden at Jarvis’ kerne eller hukommelse går tabt.

### Q15 – Modeløkonomi og routing
**Adaptiv økonomi med stærkt fokus på maksimal besparelse.**
- Brug som standard den billigste model, der er tilstrækkelig.
- Undgå dyre modeller uden konkret gevinst.
- Lokale/billige modeller til rutineopgaver, når kvaliteten er acceptabel.
- Eskalér efter kompleksitet, risiko eller kvalitetskrav.
- Router vurderer opgave, kvalitet, pris, hastighed, kontekst, værktøjer og tilgængelighed.
- Eksempler: simple kommandoer → lokal/billig; almindelig chat → økonomisk; kompleks analyse/kritiske beslutninger → stærkere; coding → coding-model; research → web-capable; vision → multimodal; STT/TTS → specialiseret; store dokumenter → passende context-model.
- Overvåg omkostninger, kvoter og grænser, hvor det kan måles.
- Opdeling af forbrug efter provider/model/funktion/tid.
- Daglige, ugentlige og månedlige budgetgrænser.
- Alerts ved usædvanligt/højt forbrug eller nær budget/kvote.
- Fallback-modeller ved rate limits, nedbrud eller kvoter.
- Større, dyre opgaver kan kræve godkendelse.
- Brugeren styrer budget og overrides.
- Research i faktiske adgangsforhold: abonnement vs API; antag ikke programmatisk adgang fra almindelige abonnementer.
- Lærer præferencer adaptivt, men økonomisk routing er default.

### Q16 – Integrationer og forbindelser
**Valg C: komplet, modulær integrationsarkitektur fra starten + prioriteret implementering.**
- Jarvis’ core skal ikke være afhængig af bestemte tjenester eller integrationer.
- Integrationer bygges modulært, så nye forbindelser kan tilføjes uden at ændre core.
- Arkitekturen skal være designet til bred udvidelse, men forbindelser implementeres, testes og prioriteres i faser.
- Jarvis kan selv opdage, undersøge og foreslå integrationsmuligheder, når opgaver eller manglende capabilities kræver dem.
- Evaluér integrationer ud fra sikkerhed, funktionalitet, kvalitet, kompatibilitet, omkostning og vedligeholdelse.
- Installation, tilslutning og ændringer følger tilladelsesmodellen.

**Integrations-/forbindelsesområder, der allerede er nævnt og skal med i kravspecifikationen:**
1. **AI og modelproviders:** OpenAI/ChatGPT, Anthropic/Claude, Google Gemini, lokale modeller og fremtidige providers; model/API-routing og fallback.
2. **Enheder:** stationær PC, desktop, laptop, smartphone, tablet/iPad og fremtidige enheder; synkroniseret state.
3. **Computer control:** OS, apps, mus/tastatur, browser og workflows.
4. **Internet og browser:** webresearch, websites, online tjenester og webbaserede handlinger.
5. **Filer og dokumenter:** filsystem, dokumenter, regneark, præsentationer, kode og medieproduktion.
6. **E-mail:** læsning, analyse, skrivning, organisering og handlinger efter permissions.
7. **Kalender:** events, møder, planlægning, ændringer og koordinering.
8. **Smart home:** enheder, sensorer, automatiseringer og kontrol.
9. **Kameraer og vision:** kamerakilder, visuel analyse og billedforståelse.
10. **Mikrofoner og lyd:** wake word, STT, stemmeidentifikation, samtale og lydinput.
11. **Taleoutput:** TTS, Jarvis-stemme, lip-sync og audio output.
12. **Notifikationer:** på tværs af enheder, prioritering og brugerens tilgængelighed.
13. **Device handoff:** overførsel af samtale, opgave, kontekst og relevant UI mellem enheder.
14. **API'er og tredjepartstjenester:** generisk integrationslag, connectors, plugins og fremtidige tjenester.
15. **Sikkerhed og adgang:** autentifikation, permissions, secrets, audit/logging og revokering af forbindelser.



### Q17 – Sikkerhed, adgang og kontrol
**Valg D: Adaptiv, lagdelt sikkerhed.**
- Et stærkt sikkerhedssystem bygges ind fra starten.
- Kombination af personlig identifikation/stemmegenkendelse, PIN/biometri ved følsomme handlinger, Zero Trust-principper, permissions pr. app/integration/enhed/handling, kryptering, audit-log over kritiske handlinger, registrering af mistænkelig aktivitet og mulighed for øjeblikkeligt at deaktivere Jarvis eller specifikke integrationer.
- Sikkerhedsniveauet tilpasses handlingens risiko og kontekst.
- Trivielle/lavrisiko handlinger skal kunne gennemføres uden unødige godkendelser; følsomme handlinger kræver stærkere verificering eller godkendelse.
- Et separat sikkerhedslag skal forhindre, at Jarvis kan omgå sine egne sikkerhedsregler.



### Q18 – Fejl, recovery og robusthed
**Valg D: Fuld autonom recovery inden for sikkerhedsgrænser.**
- Jarvis forsøger selv at diagnosticere og løse fejl.
- Finder alternative metoder, skifter model/provider/værktøj ved behov og forsøger igen med passende begrænsninger.
- Genoptager opgaver fra sidste sikre checkpoint, hvor det er muligt.
- Kan genstarte relevante komponenter og gendanne fra backups, når dette er tilladt og sikkert.
- Lærer af fejl og registrerer relevante lessons learned.
- Rapporterer status og løsninger; eskalerer til brugeren ved kritiske fejl, risiko, potentielt datatab, behov for beslutning eller når recovery ikke lykkes.
- Recovery må ikke omgå Q17's sikkerhedsmodel eller udføre risikable/irreversible handlinger uden nødvendig godkendelse.



### Q19 – Udvikling, vedligeholdelse og fremtid
**Valg D – Evoluerende Jarvis, med en grundig initial implementering og minimal bruger-kodning.**
- Første version skal bygges grundigt og med en samlet, gennemtænkt arkitektur fra starten – ikke som en hurtig prototype, der senere skal laves om fra bunden.
- Master-specifikationen skal være komplet, og den første implementering skal omfatte et solidt fundament, de aftalte kernefunktioner, integrationsarkitektur, sikkerhed, hukommelse, permissions, recovery, logging, test, dokumentation og en plan for fremtidig udvikling.
- Brugeren skal ikke selv skrive meget kode. Jarvis-projektets udviklingsagent/AI skal stå for størstedelen af kodning, implementering, test, fejlfinding og dokumentation. Brugeren skal primært tage stilling til valg, godkendelser og feedback.
- Den indledende kodebase skal skrives/implementeres som en samlet, koordineret første version ud fra den fulde plan, men selve udrulningen skal ske i kontrollerede faser/checkpoints, så kvalitet, sikkerhed og verificering sikres.
- Efter første version etableres en kontinuerlig forbedringsproces: monitorering af performance, identificering af ineffektivitet og manglende funktioner, research af nye teknologier, udvikling af skills, optimering af workflows, tests og forslag/implementering af forbedringer.
- Jarvis kan autonomt udvikle og teste skills, værktøjer og ufarlige forbedringer i et isoleret miljø.
- Ændringer testes før deployment; rollback skal være muligt, hvis en ændring fejler.
- Større ændringer i arkitektur, sikkerhed, permissions eller systemfundament kræver brugerens godkendelse.
- Jarvis holder brugeren orienteret om væsentlige forbedringer og vedligeholdelsesbehov, uden at spamme om små ændringer.



### Q20 – Projektstart og implementeringsmetode
**Valg D – Komplet blueprint + intelligent, autonom, faseopdelt implementering (95 % autonomi).**
- Claude skal overtage cirka 95 % af projektets praktiske arbejde: research, arkitektur, projektledelse, kodning, implementering, tests, fejlfinding, dokumentation og løbende forbedringer.
- Før arbejdet påbegyndes, skal Claude grounde sig i den aktuelle teknologiske virkelighed ved at gå online og undersøge de nyeste Jarvis-lignende projekter, open-source repositories, GitHub-projekter, agentarkitekturer, modeller, API'er, voice/wake-word, memory, computer-use, multimodalitet, smart home og relevante integrationer.
- Research skal være kritisk og kildebaseret: prioritér primære kilder, officiel dokumentation, aktive/vedligeholdte repositories og verificér at løsninger stadig er relevante. Sammenlign muligheder og identificér både inspiration, begrænsninger, risici og gode løsninger.
- Claude skal bruge research til at forbedre projektets arkitektur og tekniske valg – ikke blot kopiere en eksisterende løsning eller følge brugerens oprindelige idé ukritisk.
- Udarbejd et komplet, sammenhængende blueprint for hele Jarvis-systemet, inklusive arkitektur, komponenter, dataflows, integrationer, sikkerhed, permissions, memory, model-routing, UI, multi-device, recovery, test, deployment, backup og vedligeholdelse.
- Planen skal fungere som en intern styringsplan, ikke som en sekventiel godkendelsesliste for brugeren.
- Når de nødvendige forudsætninger og adgangsforhold er afklaret, skal Claude gå i gang med implementeringen og fortsætte autonomt gennem planlagte faser og checkpoints. Han må ikke stoppe efter planlægning for at bede om godkendelse af hvert modul, hvert valg, hver fil eller hvert trin.
- Claude skal selv træffe almindelige tekniske beslutninger ud fra krav, research, kvalitet, sikkerhed, kompatibilitet, vedligeholdelse og omkostning. Dokumentér større valg og rationale, men undgå at belaste brugeren med unødvendige beslutninger.
- Implementér modulært, test løbende, verificér resultater, håndtér fejl og fortsæt automatisk, når det er sikkert. Brug checkpoints, så progression og rollback er mulige.
- Brugeren skal primært fungere som ejer, strategisk beslutningstager og supervisor – ikke som manuel projektkoordinator, kodeforfatter eller person, der konstant kopierer filer, kommandoer og outputs mellem trin.
- Stop og spørg kun brugeren, når der er en reel blocker, manglende nødvendig adgang/credential, en kritisk beslutning der ikke kan træffes forsvarligt, eller en handling der ifølge sikkerhedsmodellen kræver eksplicit godkendelse (f.eks. betaling, irreversible handlinger, kritiske system-/sikkerhedsændringer eller risikable installationer).
- Hvis noget kan løses sikkert gennem research, en alternativ løsning, fallback, lokal test eller autonom recovery, skal Claude gøre dette i stedet for at afbryde og spørge.
- Rapportér samlet status ved milepæle og væsentlige problemer; hold løbende detaljer i projektlog, så brugeren ikke får unødige statusbeskeder.
- Målet er, at Claude reelt driver Jarvis-projektet fra vision/specifikation til en fungerende, testet og dokumenteret første version – med omkring 95 % autonomi, men inden for de aftalte sikkerheds- og godkendelsesgrænser.

## Overordnede krav og designprincipper
- Arkitektur, sikkerhed, dataflow og integrationsstrategi skal planlægges samlet før implementering.
- Implementér i faser med tydelige milepæle, tests, checkpoints og godkendelsesporte.
- Research aktuelle teknologier, modeller, open-source-projekter, platformbegrænsninger og primære kilder, når det er relevant.
- Vær kritisk, dokumentér usikkerheder og sammenlign alternativer.
- Brugeren skal godkende installationer, konfigurationer og ændringer, der påvirker miljøet, medmindre der er givet en eksplicit tilladelse.
- Systemet skal være modulært, provider-agnostisk, skalerbart og vedligeholdelsesvenligt.
- Ingen ukontrolleret privilege escalation eller irreversible handlinger.

## Grill Me-status
- Besvaret: Q1–Q20
- Grill Me: Afsluttet
- Metode: ét spørgsmål ad gangen; svar og beslutninger indarbejdes løbende i projektdefinitionen.
