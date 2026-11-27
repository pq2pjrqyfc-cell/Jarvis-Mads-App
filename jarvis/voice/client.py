"""Forbindelse fra Jarvis-kernen til den lokale stemmeserver (jarvis/voice/server.py)."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


def voice_python() -> Path | None:
    """Stemmeserverens eget Python-miljø (installeres separat, fordi PyTorch er stort)."""
    if os.environ.get("JARVIS_VOICE_PYTHON"):
        p = Path(os.environ["JARVIS_VOICE_PYTHON"])
        return p if p.exists() else None
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Jarvis" / "voice-venv"
    for p in (base / "Scripts" / "python.exe", base / "bin" / "python"):
        if p.exists():
            return p
    return None


def _stop_old_server(data_dir: Path) -> None:
    """En stemmeserver fra en tidligere Jarvis-kørsel kan stadig køre og optage grafikkortet. Luk den."""
    base = f"http://127.0.0.1:{os.environ.get('JARVIS_VOICE_PORT', '47801')}"
    try:
        if httpx.get(f"{base}/health", timeout=1).status_code != 200:
            return
    except Exception:
        return
    try:
        token = (Path(data_dir) / "api_token").read_text(encoding="utf-8").strip()
        httpx.post(f"{base}/shutdown", headers={"Authorization": f"Bearer {token}"}, timeout=3)
    except Exception:
        pass
    for _ in range(30):                       # vent til porten er fri (op til 6 sek.)
        time.sleep(0.2)
        try:
            httpx.get(f"{base}/health", timeout=0.5)
        except Exception:
            return


def start_voice_server(data_dir: Path) -> subprocess.Popen | None:
    py = voice_python()
    if not py:
        return None
    _stop_old_server(data_dir)
    env = {**os.environ, "JARVIS_DATA_DIR": str(data_dir), "PYTHONIOENCODING": "utf-8",
           "JARVIS_PARENT_PID": str(os.getpid())}
    for k in list(env):  # stemmeserveren behøver ingen nøgler
        if k.endswith(("_API_KEY", "_PASSWORD")) or k in ("HA_TOKEN", "CALENDAR_ICS_URL"):
            env.pop(k)
    log = open(Path(data_dir) / "voice_server.log", "a", encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen([str(py), str(ROOT / "jarvis" / "voice" / "server.py")], env=env, cwd=str(ROOT),
                            stdout=log, stderr=log, creationflags=flags)


class VoiceClient:
    def __init__(self, token: str, port: int = int(os.environ.get("JARVIS_VOICE_PORT", "47801"))) -> None:
        self.base, self.token = f"http://127.0.0.1:{port}", token
        self._health: dict | None = None
        self._checked = 0.0

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    async def health(self, fresh: bool = False) -> dict | None:
        if not fresh and time.time() - self._checked < 10:
            return self._health
        self._checked = time.time()
        try:
            async with httpx.AsyncClient(timeout=1.5) as c:
                r = await c.get(f"{self.base}/health")
            self._health = r.json() if r.status_code == 200 else None
        except Exception:
            self._health = None
        return self._health

    async def ready(self, part: str) -> bool:
        h = await self.health()
        return bool(h and str(h.get(part, "")).startswith("klar"))

    async def tts(self, text: str) -> bytes:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(f"{self.base}/tts", headers=self._h(), json={"text": text})
        r.raise_for_status()
        return r.content

    async def _post(self, path: str, data: bytes, timeout: float = 60) -> dict:
        async with httpx.AsyncClient(timeout=timeout) as c:
            r = await c.post(f"{self.base}{path}", headers=self._h(), content=data)
        out = r.json()
        if r.status_code != 200:
            raise RuntimeError(out.get("error", f"HTTP {r.status_code}"))
        return out

    async def stt(self, audio: bytes) -> dict:
        return await self._post("/stt", audio)

    async def enroll(self, audio: bytes, reset: bool = False) -> dict:
        return await self._post("/voiceid/enroll" + ("?reset=1" if reset else ""), audio)

    async def voice_finish(self) -> dict:
        return await self._post("/voiceid/finish", b"")

    async def voice_test(self, audio: bytes) -> dict:
        return await self._post("/voiceid/test", audio)

    async def reset_voice(self) -> dict:
        return await self._post("/voiceid/reset", b"")
