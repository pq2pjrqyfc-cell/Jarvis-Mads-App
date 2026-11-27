---
name: app-development
description: Planlæg og byg applikationer (skrivebord, web, mobil/PWA) fra idé til installérbar app.
triggers: app, applikation, program, skrivebordsapp, desktop, exe, installer, pwa, mobilapp, iphone-app, byg en, lav en app
---
# Applikationsudvikling

1. Afklar målet med ÉT spørgsmål hvis uklart: hvem bruger den, på hvilken enhed, og hvad er det vigtigste den skal kunne.
   Giv 2-4 konkrete forslag i <valg>...</valg>.
2. Vælg den enkleste teknologi der dækker behovet:
   - Python-backend + web-UI (det Jarvis selv er bygget med): FastAPI + HTML/CSS/JS.
   - Skrivebord på Windows: pywebview (WebView2) + PyInstaller -> .exe, Inno Setup -> installationsprogram.
     (Electron er tungt, Tauri kræver Rust.) Jarvis.exe er bygget sådan (jarvis/desktopapp, scripts/build_desktop.bat).
   - Telefon: PWA (manifest.json + service worker) før en "rigtig" app; virker på iPhone via Safari > Del > Føj til hjemmeskærm.
   - Små værktøjer: ét Python-script med en .bat-genvej.
3. Byg i små skridt, der hver kan testes: data/model -> API -> UI -> pakning. Kør tests efter hvert skridt.
4. Brugervenlighed: én tydelig hovedhandling pr. skærm, store klikflader, dansk tekst, fejlbeskeder der siger hvad man gør.
5. Sikkerhed fra start: ingen nøgler i koden, token/login på alt netværk, valider al input, mindst mulige rettigheder.
6. Levering: README med "sådan starter du" i klik-for-klik, versionsnummer + CHANGELOG, og en måde at opdatere på.

Til større kodeopgaver (mange filer) kan du give opgaven til claude_code og følge med med claude_code_status.
