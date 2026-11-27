"""Lokal dansk tale med Piper (Q3/Q5: lokal, gratis, privat).

Finder piper.exe via PIPER_PATH eller %USERPROFILE%\\piper\\piper(.exe), og stemmen via PIPER_VOICE
eller den første .onnx-fil i piper\\voices (fx da_DK-talesyntese-medium.onnx).
Hvis Piper ikke findes, falder UI'et tilbage til browserens stemme.
"""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import tempfile
from pathlib import Path

MAX_CHARS = 1500


class PiperTTS:
    def __init__(self, exe: Path | None = None, voice: Path | None = None) -> None:
        self.exe = exe or self._find_exe()
        self.voice = voice or self._find_voice()

    @staticmethod
    def _home() -> Path:
        return Path(os.environ.get("USERPROFILE") or Path.home())

    def _find_exe(self) -> Path | None:
        if os.environ.get("PIPER_PATH"):
            p = Path(os.environ["PIPER_PATH"])
            return p if p.exists() else None
        for name in ("piper.exe", "piper"):
            p = self._home() / "piper" / name
            if p.exists():
                return p
        return None

    def _find_voice(self) -> Path | None:
        if os.environ.get("PIPER_VOICE"):
            p = Path(os.environ["PIPER_VOICE"])
            return p if p.exists() else None
        base = (self.exe.parent if self.exe else self._home() / "piper") / "voices"
        voices = sorted(base.glob("*.onnx")) if base.exists() else []
        danish = [v for v in voices if v.name.startswith("da_")]
        return (danish or voices or [None])[0]

    @property
    def available(self) -> bool:
        return bool(self.exe and self.voice)

    def info(self) -> dict:
        return {"available": self.available, "voice": self.voice.stem if self.voice else None}

    @staticmethod
    def clean(text: str) -> str:
        text = re.sub(r"```.*?```", " ", text, flags=re.S)          # kodeblokke læses ikke op
        text = re.sub(r"[*_#`>|]", "", text)
        text = re.sub(r"https?://\S+", "linket", text)
        return " ".join(text.split())[:MAX_CHARS]

    def synth_sync(self, text: str) -> bytes:
        if not self.available:
            raise RuntimeError("Piper er ikke fundet")
        text = self.clean(text)
        if not text:
            raise ValueError("Ingen tekst")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out.wav"
            # Teksten sendes via stdin, aldrig som kommandolinje-argument (ingen shell, ingen injection).
            subprocess.run([str(self.exe), "--model", str(self.voice), "--output_file", str(out)],
                           input=text.encode("utf-8"), capture_output=True, timeout=60, check=True,
                           cwd=str(self.exe.parent))
            return out.read_bytes()

    async def synth(self, text: str) -> bytes:
        return await asyncio.to_thread(self.synth_sync, text)
