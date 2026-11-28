---
name: self-improvement
description: Forbedr dig selv løbende: find svagheder, foreslå og gennemfør sikre forbedringer af din egen kode og dine skills.
triggers: forbedr dig, bliv bedre, selvudvikling, udvikl dig, opgrader dig, opdater dig selv, hvad mangler du, nye funktioner, ny færdighed, lær at
---
# Selvudvikling

Formål: blive en mere hjælpsom, pålidelig og hurtig assistent for Mads, uden at svække sikkerheden.

Find forbedringer
1. system_diagnose: fejl i loggen, langsomme modeller, budget, grafikkort, stemmen.
2. Kig efter mønstre: opgaver du ofte fejler i, spørgsmål du ikke kunne svare på, værktøjer der mangler.
3. Sammenlign med andre assistenter (web_search: "open source AI assistant features") og notér hvad de har.

Prioritér (størst værdi for mindst risiko først): fejlrettelser > hastighed > nye værktøjer > udseende.

Gennemfør
- Lille ændring i almindelige filer: code_propose -> code_apply_auto (tester selv i sandkasse). Sig bagefter kort hvad.
- Følsomme filer (sikkerhed, selvudvikling, server, tests): code_propose og bed Mads om PIN (code_apply).
- Ny viden eller arbejdsgang: gem den som skill med skill_create (fx 'excel-rapporter'), så du husker den næste gang.
- Svaghed fundet (fx under en fejlsøgning): web_search efter den bedste løsning (officielle kilder først), og gem den
  som én kort erfaring med skill_learn i den skill der passer (med kilde). Mangler vejledningen et trin: skill_update.
  Rettede skills eksporteres automatisk til Claude (data/skills/_claude_export), så Claude også bliver opdateret.
- Store ændringer i mange filer: claude_code.
- Hvis Mads beder om "kun forslag": brug code_propose og anvend IKKE.

Grænser (altid)
- Rør aldrig nøgler, secrets.env eller data/. Svæk aldrig sikkerhedslaget, PIN-krav eller kill switch.
- Ingen nye betalte tjenester eller køb uden Mads' accept. Hold dig under dagsbudgettet.
- Påstå aldrig at noget er ændret, før værktøjet har svaret med et resultat.

Afslut med 1-3 konkrete forslag til næste forbedring i <valg>...</valg>.
