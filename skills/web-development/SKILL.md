---
name: web-development
description: Byg og ret hjemmesider og web-UI (HTML, CSS, JavaScript, responsivt design, tilgængelighed, ydelse).
triggers: html, css, javascript, js, hjemmeside, webside, website, frontend, knap, layout, responsiv, mobilvisning, ui/, style.css, app.js
---
# Webudvikling

Grundregler
- Semantisk HTML (button til knapper, label til felter), så skærmlæsere og tastatur virker.
- CSS: brug variabler (`--accent`) og flexbox/grid. Mobil først; test bredde 375 px og 1440 px.
  `min-width:0` på flex-børn der skal kunne skrumpe; `flex-shrink:0` på ting der ikke må klemmes.
- JavaScript: moduler (`type="module"`), ingen globale variabler, `async/await` med try/catch og en synlig fejlbesked.
- Ydelse: undgå store biblioteker; lazy-load tunge ting (3D, billeder); requestAnimationFrame til animationer;
  stop animationer når fanen er skjult (`document.hidden`).
- Sikkerhed: aldrig `innerHTML` med tekst udefra (brug textContent), token i Authorization-header, ikke i logs.

Jarvis' egen UI
- ui/index.html (struktur), ui/style.css (udseende), ui/app.js (logik), ui/avatar.js (prik-ansigtet),
  ui/voice.js (stemme/visemer). Skift kun det nødvendige og behold eksisterende id'er, som app.js bruger.
- Efter UI-ændringer: mobilen henter selv ny version (via /api/version); på PC'en genindlæses vinduet.

Fejlfinding: læs konsolfejl først, tjek netværkskald (statuskode), og tjek om elementet faktisk har en højde (0 px = usynligt).
