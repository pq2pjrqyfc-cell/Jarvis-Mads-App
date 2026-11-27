---
name: hud-design
description: Design og forbedr Jarvis' HUD/AI-interface (prik-ansigt, statuslinjer, farver, animationer) i sci-fi-stil.
triggers: hud, hub, design, interface, udseende, farve, tema, animation, ansigt, avatar, statusbjælke, skærmen, flottere, pænere
---
# HUD-design (Jarvis' interface)

Stil: mørk baggrund (#05080d), cyan/is-blå lys (#7fe3ff / #28bef0), tynde linjer, små versaler med bogstavafstand,
diskrete glød-effekter. Ro og klarhed før effekter. Ansigtet af prikker er centrum; alt andet er sekundært i kanterne.

Principper
1. Hierarki: det vigtigste (svar, ansigt, mikrofon) stort og i midten; status (GPU, CPU, RAM, budget) småt i hjørnerne.
2. Bevægelse med formål: animationer viser tilstand (lytter, tænker, taler, venter på godkendelse). Hold dem under
   ~60 fps-budget og stop dem når vinduet er skjult. Respektér `prefers-reduced-motion`.
3. Kontrast: tekst mindst 4.5:1 mod baggrunden. Farve alene må ikke bære betydning (brug også ikon/tekst).
4. Tilstande med farve: standby cyan, lytter grøn-cyan, tænker blå puls, taler hvid-cyan, godkendelse gul, fejl rød.
5. Konsistens: genbrug CSS-variabler og klasser (.bar, .chip, .hud-br). Ingen nye skrifttyper uden grund.
6. Mobil: alt skal kunne bruges med tommelfingeren; skjul sekundære paneler bag en knap på små skærme.

Fremgangsmåde: beskriv ændringen for Mads i én sætning, lav den i ui/style.css (og ui/app.js/ui/avatar.js hvis nødvendigt)
via code_propose -> code_apply_auto, og foreslå bagefter 2-3 næste designskridt i <valg>.
Ændr aldrig 3D-ansigtets private filer (ui/assets/avatar3d), og behold prik-ansigtet som standard.
