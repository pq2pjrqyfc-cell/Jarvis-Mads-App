# Research og plan efter v0.6 (2026-11-27)

## Hvad der blev bygget i v0.6 ud fra researchen
| Område | Hvad vi gjorde | Kilde/inspiration |
|---|---|---|
| Læbesynk | Hele lydklippet analyseres før afspilning (FFT hver 10 ms). F1 styrer kæbeåbning, F2 bred/rund, diskant giver s/f, korte pauser giver lukkede læber (m/b/p). Munden starter 60 ms før lyden (som en rigtig mund). | wLipSync (MFCC-visemer i browseren), HeadAudio/TalkingHead (visem-styring af ansigt) |
| Mund uden lyd | Browserens stemme giver ingen lyd at analysere, så munden følger bogstaverne i det ord der siges (dansk tekst -> visem). | Klassisk "text-to-viseme" |
| Ansigt | Alle prikker fra billedet aflæses i fuld opløsning (2.300) + 1.200 ekstra prikker efter billedets lysstyrke. Inderlæber og tænder tegnes kun når munden åbner. | |
| Stemme | Piper: lidt langsommere tempo og pauser. Browser: varm bund, klar top, kompressor og svag rumklang ("Jarvis-klang"). Valgfri britisk stemme (Piper en_GB-alan) bruges automatisk til engelske svar, hvis den lægges i piper\voices. | rhasspy/piper-voices |
| Sikkerhed | PIN låses efter 5 forkerte forsøg, adresser med mange forkerte tokens spærres og du får besked, sikkerheds-headere, at hæve budget kræver PIN. | OWASP-anbefalinger |
| Billeder | Kamera/foto-knap i appen. Billedet sendes til en model der kan se. | |
| Dokumenter | Jarvis kan læse PDF, Word og Excel. | pypdf, python-docx, openpyxl |
| Modeller | Ollama Cloud (OLLAMA_API_KEY) som gratis/abonnements-udbyder. | docs.ollama.com/cloud |

Vi kopierer bevidst ikke filmens Jarvis-stemme. Det ville kræve en kloning af en rigtig skuespillers stemme.

## Gennemgang af installerede skills og plugins
De skills og plugins, der er installeret i Claude (small-business, marketing, Meshy, Unreal, Higgsfield, Gmail, Google Drive, Google Calendar, Microsoft 365 og Wispr Flow), virker inde i Claude, ikke inde i Jarvis' egen kerne. De kan dog bruges sådan:
- **Gmail / Google Kalender / Microsoft 365:** Jarvis har allerede e-mail (IMAP) og kalender (ICS). Næste skridt er Google Calendar API, så Jarvis også kan oprette aftaler (gratis, kræver at du giver adgang én gang).
- **iMessage-plugin:** kræver en Mac (Bun-runtime). Det fejler på din PC, så iPhone-genvejen (Shortcuts-broen) er stadig vejen.
- **Meshy (3D):** kan lave en 3D-model af dit hoved ud fra billedet. Det kan give en rigtig 3D-avatar, men koster credits, så det er ikke slået til.
- **Wispr Flow:** god diktering på PC'en, men ikke nødvendig, da Jarvis har sin egen tale.
- **small-business / marketing:** ikke relevante for Jarvis' kerne.

## Næste skridt (gratis)
1. Lokal talegenkendelse og wake word (faster-whisper + openWakeWord) på dit RTX 4070. Så sendes lyd ikke længere til Google (Q5/Q15).
2. Push-notifikationer til en låst iPhone via Web Push (gratis, virker over Tailscale HTTPS) (Q12).
3. Google Calendar API: opret og flyt aftaler med godkendelse (Q16.7).
4. Mus og tastatur-agent i et isoleret lag med skærmbilleder (Q13), bag godkendelse.
5. Stemme-ID (Q6) når lokal lyd er på plads.
