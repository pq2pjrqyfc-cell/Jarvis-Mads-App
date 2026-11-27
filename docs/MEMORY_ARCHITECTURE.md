# Hukommelse

## Lag (Q7)
Personlig (User Profile), præferencer, personlighed, beslutninger, projekter, igangværende opgaver,
relationer, lærte vaner, skills/workflows, systemkonfiguration, lessons learned og historisk/episodisk hukommelse.
Arbejdshukommelse = de seneste 40 beskeder i samtalen (i RAM).

## Lagring
```
data/memory/
  JARVIS_MEMORY.md          central oversigt (genereres; viser antal og seneste 5 pr. sektion)
  sections/<sektion>.md     sandheden: ét punkt pr. linje  `- [id] YYYY-MM-DD tekst #tags`
  .history/<tidsstempel>/   snapshot før hver ændring (de seneste 50), kan gendannes
```
Filerne kan redigeres i hånden; ændringer læses straks.

## Retrieval
- `context_for(query)`: altid de seneste profil- og præferencepunkter + top-k relevante søgetræf (BM25-lignende, med prefiks-match for dansk bøjning). Hele hukommelsen læses aldrig ind i prompten.
- Fase 3: lokale embeddings som ekstra indeks (filerne forbliver kilden).

## Skrivning
- Eksplicit: "husk at …", værktøjet `memory_remember`, UI eller API.
- Automatisk: tydelige selvudsagn ("jeg hedder/bor i/foretrækker/kan lide …") gemmes med tag `#auto`.
- Dubletter afvises. Glem via "glem <id>", UI-krydset eller API. Alle ændringer audit-logges.
