# Sæt Jarvis op på din PC – trin for trin

Denne guide kræver ingen programmeringserfaring.

> **Status for Mads' PC (Windows 11 Home, RTX 4070):** Claude har allerede lagt filerne i `OneDrive\Jarvis AI APP\Jarvis`, installeret Python og Ollama, hentet den lokale model Gemma 3 (12B) og fundet din danske Piper-stemme. **Du kan springe trin 1 og 2 over og starte ved trin 3**, eller helt ved trin 5, hvis du foreløbig kun vil bruge den gratis lokale AI.

---

## Trin 1 – Installér Python (én gang)
1. Gå til **https://www.python.org/downloads/** og klik den gule knap **Download Python 3.x**.
2. Åbn den hentede fil.
3. **VIGTIGT:** Sæt flueben i **"Add python.exe to PATH"** nederst i vinduet.
4. Klik **Install Now** og vent, til der står *Setup was successful*. Luk vinduet.

## Trin 2 – Hent Jarvis' filer
**Mulighed A (nemmest, hvis Claude allerede har lagt filerne i din OneDrive):**
Åbn Stifinder og gå til `OneDrive\Jarvis AI APP\Jarvis`. Hvis mappen findes, så spring til trin 3.

**Mulighed B (hent fra GitHub):**
1. Gå til **https://github.com/pq2pjrqyfc-cell/Jarvis-Mads-App** og log ind.
2. Klik på branch-menuen øverst til venstre (der står *main* eller *claude/…*) og vælg **claude/project-thread-7laaxy**.
3. Klik den grønne knap **Code** → **Download ZIP**.
4. Højreklik på ZIP-filen i Overførsler → **Udpak alle…** → vælg `OneDrive\Jarvis AI APP` → **Udpak**.
5. Omdøb den udpakkede mappe til `Jarvis`, så du ikke skal huske et langt navn.

## Trin 3 – Opret en AI-nøgle
Jarvis skal bruge en "API-nøgle" for at tænke. **Et almindeligt ChatGPT Plus- eller Claude Pro-abonnement giver ikke en nøgle.** Nøglen er en separat konto, hvor du betaler for det, du bruger (typisk få kroner om dagen med Jarvis' sparsomme indstillinger).

### Anbefalet: Google Gemini (billigst til hverdagsbrug)
1. Gå til **https://aistudio.google.com/apikey** og log ind med din Google-konto.
2. Klik **Create API key** (Opret API-nøgle). Vælg eller opret et projekt, hvis du bliver spurgt.
3. Kopiér nøglen. Den starter typisk med `AIza…`.
4. Hvis du vil bruge mere end gratis-kvoten, skal du tilknytte betaling under **Billing** i Google AI Studio.

### Valgfrit: Anthropic Claude (bedre til svære opgaver)
1. Gå til **https://console.anthropic.com**, opret en konto og gå til **API Keys** → **Create Key**.
2. Under **Billing** indbetaler du et lille beløb, fx $5. Kopiér nøglen (starter med `sk-ant-…`).

### Gratis alternativ: Ollama (kører helt lokalt)
1. Hent Ollama fra **https://ollama.com/download** og installér det.
2. Åbn **Kommandoprompt** (tryk Windows-tasten, skriv `cmd`, tryk Enter) og skriv: `ollama pull llama3.2`
3. Ingen nøgle nødvendig. Bemærk: den lokale model er svagere på dansk end Gemini/Claude.

## Trin 4 – Giv nøglen til Jarvis (sikkert)
1. Åbn mappen `Jarvis\config`.
2. Find filen **secrets.example.env**. Højreklik → **Kopiér**, højreklik i mappen → **Sæt ind**.
3. Omdøb kopien til præcis **secrets.env**. Hvis Windows spørger om filtypenavnet, så svar **Ja**.
   *(Kan du ikke se ".env"? Klik i Stifinder på **Vis** → **Vis** → sæt flueben i **Filtypenavne**.)*
4. Højreklik på `secrets.env` → **Åbn med** → **Notesblok**.
5. Indsæt nøglen lige efter lighedstegnet, uden mellemrum:
   ```
   GEMINI_API_KEY=AIzaDinNøgleHer
   ```
6. Gem med **Ctrl+S** og luk Notesblok.

> **Sikkerhed:** `secrets.env` bliver aldrig lagt på GitHub og ligger kun på din PC. Indsæt aldrig nøgler i en chat, en mail eller et skærmbillede. Hvis en nøgle er blevet delt, så slet den hos udbyderen og lav en ny.

## Trin 5 – Start Jarvis
1. Dobbeltklik på **start_jarvis.bat** i `Jarvis`-mappen.
2. Første gang installerer den alt selv. Det tager 2–5 minutter, og der kører meget tekst over skærmen. Det er normalt.
3. Hvis Windows viser *"Windows beskyttede din PC"*, så klik **Flere oplysninger** → **Kør alligevel**. Det sker, fordi filen er hentet fra internettet.
4. Når der står **Jarvis kører**, åbner din browser automatisk med Jarvis.
5. **Lad det sorte vindue stå åbent**, så længe du bruger Jarvis. Lukker du det, slukker Jarvis.

## Jarvis' stemme
Har du Piper med en dansk stemme i `C:\Users\<dig>\piper` (det har du), taler Jarvis automatisk med den: lokalt, gratis og uden at sende tekst til nettet. Munden på avataren følger lyden. Uden Piper bruges browserens stemme.

## Trin 6 – Tjek at nøglen virker
I Jarvis: klik fanen **System** → **Test modeller**.
- ✓ grøn ud for fx *gemini/flash* betyder, at alt virker.
- ✕ "ingen nøgle" betyder, at `secrets.env` ikke er fundet. Tjek navnet i trin 4, og genstart Jarvis.
- ✕ "ugyldig API-nøgle" betyder, at nøglen er kopieret forkert. Kopiér den igen.

Du kan også dobbeltklikke **test_noegler.bat**.

## Trin 7 – Sæt din PIN (vigtigt)
Fanen **System** → **Sæt PIN** → vælg mindst 4 cifre. PIN'en kræves til alle "røde" handlinger, ændring af tilladelser og til at genaktivere Jarvis efter nødstop.

## Trin 8 – Home Assistant (kun hvis du har det)
1. Åbn Home Assistant i browseren. Kopiér adressen, fx `http://homeassistant.local:8123`.
2. Klik på dit navn nederst til venstre → fanen **Sikkerhed** → rul ned til **Langtidsadgangstokens** → **Opret token** → kald det `Jarvis` → kopiér det (det vises kun én gang).
3. Åbn `config\secrets.env` igen og udfyld:
   ```
   HA_URL=http://homeassistant.local:8123
   HA_TOKEN=detLangeTokenDuKopierede
   ```
4. Gem, luk det sorte Jarvis-vindue og start `start_jarvis.bat` igen.
5. Spørg Jarvis: *"Hvilke lys har jeg?"* Han må gerne læse status selv, men spørger om lov, før han tænder og slukker ting.

## Trin 9 – Brug Jarvis fra telefon eller iPad (samme hjemmenetværk)
*Din PC er tilsluttet med kabel. Det er fint: telefonen skal blot være på Wi-Fi fra den samme router derhjemme.*
1. Start **start_jarvis_netvaerk.bat** i stedet for `start_jarvis.bat`.
2. Windows Firewall spørger måske, om Python må bruge netværket. Vælg **Private netværk** → **Tillad**.
3. I det sorte vindue står en linje *"Fra telefon/iPad på samme Wi-Fi: http://192.168.x.x:8765/?token=…"*. Åbn præcis den adresse på telefonen.
4. På iPhone: tryk **Del** → **Føj til hjemmeskærm**, så ligger Jarvis som en app.

## Når noget går galt
| Problem | Løsning |
|---|---|
| "Python er ikke installeret" | Gentag trin 1 og husk fluebenet "Add python.exe to PATH". Genstart PC'en. |
| Installationen fejler | Tag et skærmbillede af det sorte vindue og send det til Claude. |
| Browseren siger "Ugyldigt token" | Brug linket fra det sorte vindue. Det indeholder adgangsnøglen. |
| Jarvis svarer "offline-tilstand" | Ingen nøgle virker. Se trin 6. |
| Telefonen kan ikke forbinde | PC og telefon skal være på samme Wi-Fi, og du skal bruge `start_jarvis_netvaerk.bat`. |
| Efter opdatering af filerne | Dobbeltklik `opdater_jarvis.bat`. |
