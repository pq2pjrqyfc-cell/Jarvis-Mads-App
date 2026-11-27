# Forbind Google Kalender (så Jarvis kan oprette og flytte aftaler)

Det er gratis og tager ca. 10 minutter. Du gør det én gang.

1. Gå til https://console.cloud.google.com og log ind med din Google-konto.
2. Øverst: klik på projektvælgeren og vælg **Nyt projekt**. Navn: `Jarvis`. Klik **Opret**.
3. Søg efter **Google Calendar API** i søgefeltet øverst, og klik **Aktivér**.
4. Gå til **APIs og tjenester → OAuth-samtykkeskærm** (eller "Google Auth Platform"):
   - Brugertype: **Ekstern**. App-navn: `Jarvis`. Din e-mail som support og kontakt.
   - Under **Målgruppe / Testbrugere**: tilføj din egen Gmail-adresse.
5. Gå til **Klienter** (eller "Legitimationsoplysninger") → **Opret klient / Opret OAuth-klient-id**:
   - Programtype: **Webapplikation**. Navn: `Jarvis`.
   - Under **Autoriserede omdirigerings-URI'er** tilføj: `http://127.0.0.1:47800/api/google/callback`
   - Klik **Opret**. Du får et **klient-id** og en **klienthemmelighed**.
6. Åbn `config\secrets.env` i Notesblok og udfyld (uden mellemrum):
   ```
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   ```
   Gem. Del aldrig disse værdier i chatten.
7. Genstart Jarvis. Åbn Jarvis **på PC'en**, gå til **System → Google Kalender → Forbind Google Kalender**.
   Vælg din konto. Google advarer om, at appen "ikke er bekræftet": klik **Fortsæt** (det er din egen app). Godkend.

Herefter kan du sige fx: *"Jarvis, sæt tandlæge i kalenderen på tirsdag kl. 10"*.
Oprettelse og flytning kræver din godkendelse. Sletning kræver PIN.
