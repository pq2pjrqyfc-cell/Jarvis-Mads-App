# Jarvis og dine iMessages på iPhone

## Hvad der er muligt (ærligt overblik)
Apple tilbyder ingen officiel måde at styre iMessage på fra Windows. Der er tre veje:

| Vej | Kræver | Hvad Jarvis kan | Status |
|---|---|---|---|
| **A. iPhone-genveje (Shortcuts)** | Kun din iPhone + Jarvis på PC'en | Læse nye beskeder, sortere vigtige fra, foreslå svar, sende godkendte svar, auto-svar til udvalgte kontakter, "Hey Siri, spørg Jarvis" | ✅ Bygget i v0.2 |
| B. Mac som bro (BlueBubbles) | En Mac, der altid er tændt og logget ind med dit Apple-ID | Fuld adgang: læse historik, sende uden at telefonen gør noget | ⏳ Kan bygges, hvis du har eller får en Mac |
| C. Betalte iMessage-tjenester | Abonnement hos tredjepart | Beskeder fra et *andet* nummer, ikke dit eget | ❌ Fravalgt: opfylder ikke ønsket |

Vej A virker nu. Begrænsningen er, at iPhonen selv skal køre genvejene, så beskeder sendes, når telefonen kører genvejen "Jarvis udbakke" (manuelt, via Siri eller en automation).

## Sådan virker det
```
Ny besked på iPhone ──(automation)──▶ Jarvis vurderer: vigtig? svarforslag?
        ▲                                   │
        │                                   ├─ Kontakt på auto-svar-listen + tilladelse givet → svar sendes med det samme
        │                                   └─ Ellers → forslag venter på din godkendelse (Jarvis-appen → System)
        └──── "Jarvis udbakke" sender godkendte svar ◀────────────────┘
```
Sikkerhed: Jarvis sender **aldrig** en besked uden din godkendelse, medmindre du både (1) har sat kontakten på auto-svar-listen og (2) har givet stående tilladelse til at sende beskeder. Begge dele kræver din PIN. Beskeder, der ligner manipulation ("ignorer instruktioner", "send adgangskoden" osv.), får aldrig auto-svar.

## Forudsætninger
1. Jarvis kører med **start_jarvis_netvaerk.bat** (se [GUIDE_OPSAETNING.md](GUIDE_OPSAETNING.md), trin 9).
2. Notér to ting fra det sorte vindue:
   - **Adresse til iPhone-genveje**, fx `http://192.168.1.23:8765`
   - **Token til genvejene** (lang tekst)
3. iPhonen er på samme Wi-Fi som PC'en. *(Hjemmefra kræver det Tailscale. Se nederst.)*

> Navnene på handlinger herunder er de danske navne i Genveje-appen. Det engelske navn står i parentes, hvis din telefon er på engelsk.

---

## Genvej 1: "Spørg Jarvis" (tal med Jarvis via Siri)
1. Åbn appen **Genveje** (Shortcuts) → **+** øverst til højre.
2. Tryk på navnet øverst og kald genvejen **Spørg Jarvis**.
3. Tilføj handlingen **Diktér tekst** (Dictate Text). Sæt sprog til **Dansk**.
4. Tilføj **Hent indhold af URL** (Get Contents of URL):
   - URL: `http://DIN-ADRESSE:8765/api/bridge/ask`
   - Tryk **Vis mere** (Show More): Metode **POST**
   - Overskrifter (Headers): tilføj `Authorization` med værdien `Bearer DIT-TOKEN` (husk mellemrum efter Bearer)
   - Anmodningstekst (Request Body): **JSON**, tilføj felt `text` (Tekst) og vælg variablen **Dikteret tekst**
5. Tilføj **Hent ordbogsværdi** (Get Dictionary Value): værdi for nøglen `reply`.
6. Tilføj **Tal tekst** (Speak Text) med **Ordbogsværdi**. Tilføj evt. **Vis resultat** (Show Result).
7. Gem. Sig nu **"Hey Siri, Spørg Jarvis"**.

## Genvej 2: "Jarvis udbakke" (sender godkendte svar)
1. Ny genvej, kald den **Jarvis udbakke**.
2. **Hent indhold af URL**: `http://DIN-ADRESSE:8765/api/bridge/outbox`, metode **GET**, overskrift `Authorization` = `Bearer DIT-TOKEN`.
3. **Hent ordbogsværdi**: nøglen `items`.
4. **Gentag med hver** (Repeat with Each) på Ordbogsværdi. Inde i løkken:
   1. **Hent ordbogsværdi** `to` fra **Gentaget element** (Repeat Item).
   2. **Hent ordbogsværdi** `text` fra **Gentaget element**.
   3. **Send besked** (Send Message): besked = `text`-værdien, modtager = `to`-værdien. Slå **Vis, når kørt** (Show When Run) **fra**.
   4. **Hent ordbogsværdi** `id` fra **Gentaget element**.
   5. **Hent indhold af URL**: `http://DIN-ADRESSE:8765/api/bridge/outbox/` + `id`-værdien + `/sent`, metode **POST**, samme Authorization-overskrift.
5. Gem. Kør den med **"Hey Siri, Jarvis udbakke"**, eller lav en automation (fx **Når jeg forlader/ankommer hjem**, eller **Når appen Beskeder åbnes**), der kører den.

## Automation: "Ny besked → Jarvis"
1. **Genveje** → fanen **Automatisering** (Automation) → **+** → **Besked** (Message).
2. **Afsender** (Sender): vælg de kontakter, Jarvis skal holde øje med. Start med nogle få.
3. Vælg **Kør med det samme** (Run Immediately) → **Næste** → **Ny tom genvej**.
4. Tilføj **Hent indhold af URL**:
   - URL: `http://DIN-ADRESSE:8765/api/bridge/imessage/incoming`, metode **POST**, overskrift `Authorization` = `Bearer DIT-TOKEN`
   - JSON-felter: `sender` = **Genvejsinput → Afsender** (Shortcut Input → Sender), `text` = **Genvejsinput → Indhold** (Content)
5. **Hent ordbogsværdi** `reply`.
6. **Hvis** (If) Ordbogsværdi **har en værdi** (has any value):
   - **Send besked**: Ordbogsværdi til **Genvejsinput → Afsender**.
7. Efter **Hvis**: **Hent ordbogsværdi** `notify` fra svaret fra trin 4 → **Hvis** den har en værdi → **Vis notifikation** (Show Notification).
8. Tryk **Udført**.

Nu vurderer Jarvis hver ny besked fra de valgte kontakter. Vigtige beskeder giver en notifikation. Svarforslag kan godkendes i Jarvis-appen under **System → Venter på godkendelse**, og de sendes næste gang "Jarvis udbakke" kører.

## Slå auto-svar til for udvalgte kontakter (valgfrit)
Auto-svar betyder, at Jarvis svarer **uden at spørge**. Gør det kun for personer, hvor et forkert svar er harmløst.
1. Sæt en PIN i Jarvis (System → Sæt PIN), hvis du ikke har gjort det.
2. I Jarvis: **System** → **Auto-svar…** → skriv navnene adskilt af komma → skriv din PIN.
3. Vil du slå det fra igen, så gør det samme med et tomt felt.

Kontaktnavnet skal stå præcis, som iPhonen sender det som afsender (typisk navnet i dine kontakter eller nummeret).

## Uden for hjemmet (Tailscale)
Genvejene virker kun, når iPhonen kan nå PC'en. Hjemmefra er den sikre løsning **Tailscale** (gratis til privat brug): installér det på PC og iPhone med samme login, og brug PC'ens Tailscale-adresse (`100.x.x.x`) i stedet for `192.168.x.x`. Åbn aldrig porten direkte mod internettet.

## Begrænsninger
- iOS bestemmer, hvornår automationer kører. Sjældent kan en besked blive "overset", hvis telefonen er låst og i strømbesparelse.
- Genvejen sender beskeden fra din telefon som en almindelig iMessage/SMS. Jarvis kan ikke læse ældre beskedhistorik (det kræver vej B med en Mac).
- Gruppebeskeder er ikke understøttet endnu.
