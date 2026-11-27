# Research (2026-11-27)

Første grounding-runde. Uddybes løbende for hver fase.

| Område | Fund | Konsekvens for Jarvis |
|---|---|---|
| Wake word | openWakeWord og nyere livekit-wakeword muliggør lokale, custom wake words trænet på syntetisk tale | Fase 2: lokal "Jarvis"-model, ingen kontinuerlig cloud-lyd (Q5) |
| Dansk STT | CoRal-projektets Røst-modeller og en dansk ASR-leaderboard; flere cloud-udbydere (Soniox, ElevenLabs, Speechmatics) understøtter dansk | Lokal faster-whisper/Røst som standard, cloud som fallback |
| Model-routing | LiteLLM tilbyder router, fallbacks og budget pr. provider; "router pattern" er udbredt praksis | Egen router efter samme mønster (beslutning 3) |
| Integrationer | Home Assistant har officiel MCP-server og -klient; MCP er standard for agent-værktøjer | MCP-klient i fase 3; HA REST nu |
| Jarvis-lignende projekter | Mange open-source agenter (fx OpenClaw-forks, OpenJarvis, Leon) kombinerer chat, værktøjer og hukommelse; få har et separat, deterministisk sikkerhedslag | Inspiration til værktøjsmodel; vores policy-lag er en bevidst forskel |

## Kilder
- https://github.com/livekit/livekit-wakeword
- https://dev.to/buguatec/how-to-get-a-wake-word-model-in-2026-3amo
- https://huggingface.co/collections/CoRal-project/rost-v3
- https://huggingface.co/datasets/RyeAI/danish-asr-leaderboard
- https://docs.litellm.ai/docs/routing
- https://docs.litellm.ai/docs/proxy/budget_fallbacks
- https://www.home-assistant.io/integrations/mcp_server
- https://home-assistant.io/integrations/mcp
- https://raw.githubusercontent.com/leon-ai/leon/HEAD/README.md
- https://github.com/PersonalJarvis/PersonalJarvis
