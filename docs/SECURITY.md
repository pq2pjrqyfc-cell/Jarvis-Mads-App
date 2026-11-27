# Sikkerhed

## Principper (Q2, Q6, Q13, Q17)
- **Adskilt fra AI'en.** Modellen kan kun foreslå handlinger. `jarvis/security/policy.py` beslutter ud fra faste regler. AI'en har intet værktøj til at ændre regler, tilladelser eller PIN.
- **Risikoniveauer:**
  - Grøn (autonomt): research, opsummering, hukommelse, læsning, status.
  - Gul (stående tilladelse eller godkendelse): e-mail, beskeder, kalender, bookinger, filskrivning, smart home-styring, computer-/browserstyring, kamera.
  - Rød (altid godkendelse + PIN): betaling, køb, sletning af vigtige data, sikkerheds- og tilladelsesændringer, installationer, scripts, systemændringer, irreversible handlinger, deling af private data, adgang til credentials.
- Ukendte kategorier behandles som gule. Irreversible handlinger er altid røde.
- Grønne handlinger over budgetgrænsen (`approval_over_usd`) eskaleres til gul.
- Røde kategorier kan aldrig få stående tilladelse (hårdkodet `HARD_RED`).

## Mekanismer
| Mekanisme | Implementering |
|---|---|
| API-adgang | Token i `data/api_token`; server binder til 127.0.0.1 som standard |
| PIN | PBKDF2-SHA256, 200k iterationer, salt; krævet for røde handlinger og ændring af tilladelser |
| Nødstop | `/api/security/kill`. Aktivering kræver intet; genaktivering kræver PIN |
| Integrationer | Kan deaktiveres enkeltvis (`disabled_integrations`) |
| Audit-log | `data/audit.jsonl`, hash-kæde; manipulation opdages af `verify_chain()` |
| Hemmeligheder | Kun i miljøvariabler; logs og audit maskerer nøgle-mønstre |
| Prompt injection | Eksternt indhold indpakkes som `<untrusted>`; mistænkelige mønstre markeres; policy er uafhængig af modellens begrundelse |
| Grænse for værktøjsløkker | Maks 4 værktøjstrin pr. forespørgsel |

## Kendte begrænsninger (v0.1)
- Ingen TLS ved LAN-adgang endnu. Brug kun `--host 0.0.0.0` på et betroet netværk. Plan: Tailscale eller lokalt certifikat (fase 3).
- Stemmeidentifikation er ikke implementeret; stemme er ikke tilstrækkelig til røde handlinger (Q6).
- Ét fælles API-token; enhedsspecifikke tokens og tilbagekaldelse kommer med device-registrering (fase 3).
