# Drift
- **Kørsel:** `python -m jarvis` på Mads' Windows-PC (kernen). Senere som Windows-tjeneste/autostart.
- **Data:** `data/` (hukommelse, audit, forbrug, security.json, token) er udenfor git. Sæt `JARVIS_DATA_DIR` til fx en OneDrive-mappe for automatisk backup.
- **Backup:** hukommelsen har egne snapshots i `.history/`; hele `data/` bør backes op dagligt (OneDrive dækker dette).
- **Opdatering:** `git pull` + `pip install -e .` + genstart. Hver fase tagges (`v0.1`, `v0.2` …), så rollback er `git checkout <tag>`.
- **Adgang fra telefon:** samme netværk med `--host 0.0.0.0`; udefra anbefales Tailscale frem for port-forwarding.
