"""Jarvis' lokale stemmeserver (v0.7) - kører på dit grafikkort, helt gratis og uden internet.

  * Tale (TTS):        Røst-v3 (dansk Chatterbox fra CoRal/Alexandra Instituttet) -> naturlig dansk stemme.
  * Talegenkendelse:   faster-whisper (large-v3-turbo) -> ingen lyd sendes til Google.
  * Stemme-ID:         Resemblyzer -> genkender ejerens stemme (Q6).

Kører i sit eget Python-miljø (%LOCALAPPDATA%\\Jarvis\\voice-venv), fordi PyTorch er stort og kræver
bestemte versioner. Jarvis-kernen starter den automatisk og taler med den på 127.0.0.1:47801.
Lytter KUN på 127.0.0.1 og kræver samme token som Jarvis.

Kun standardbiblioteket bruges til selve HTTP-serveren, så der er ingen ekstra afhængigheder.
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("JARVIS_VOICE_PORT", "47801"))
TTS_REPO = os.environ.get("JARVIS_TTS_REPO", "CoRal-project/roest-v3-chatterbox-500m")
STT_MODEL = os.environ.get("JARVIS_STT_MODEL", "large-v3-turbo")
MAX_UPLOAD = 25_000_000

_lock = threading.Lock()   # én GPU-opgave ad gangen
_models: dict = {}
_status: dict = {"tts": "ikke indlæst", "stt": "ikke indlæst", "voiceid": "ikke indlæst"}


def _device() -> str:
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


# ---------------- TTS ----------------
def tts_model():
    if "tts" not in _models:
        from huggingface_hub import snapshot_download
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        _status["tts"] = "henter model (første gang ca. 2 GB)"
        d = snapshot_download(repo_id=TTS_REPO, allow_patterns=["*.safetensors", "*.json", "*.txt", "*.pt", "*.model"])
        m = ChatterboxMultilingualTTS.from_local(d, device=_device())
        dt = os.environ.get("JARVIS_TTS_DTYPE", "fp32").lower()   # bf16/fp16: hurtigere sprogdel (T3) på grafikkortet
        if dt in ("bf16", "fp16") and _device() == "cuda":
            import torch
            try:
                m.t3.to(dtype=torch.bfloat16 if dt == "bf16" else torch.float16)
                m.conds.t3.to(device="cuda")
                with _infer():
                    w = m.generate("Hej.", language_id="da")
                if not torch.isfinite(w).all():
                    raise ValueError("ugyldig lyd")
            except Exception as e:   # tilbage til fp32, hvis det ikke virker
                print(f"TTS {dt} virkede ikke ({e}); bruger fp32", file=sys.stderr, flush=True)
                m.t3.to(dtype=torch.float32); dt = "fp32"
        _models["tts"] = m
        _status["tts"] = f"klar ({_device()}, {dt})"
    return _models["tts"]


def split_sentences(text: str, limit: int = 220) -> list[str]:
    """Røst klarer lange tekster dårligt, så vi læser sætning for sætning."""
    parts, cur = [], ""
    for s in re.split(r"(?<=[.!?;:])\s+", " ".join(text.split())):
        if len(cur) + len(s) < limit:
            cur = f"{cur} {s}".strip()
        else:
            if cur:
                parts.append(cur)
            while len(s) > limit:
                cut = s.rfind(",", 0, limit)
                cut = cut if cut > 40 else limit
                parts.append(s[:cut + 1].strip()); s = s[cut + 1:].strip()
            cur = s
    if cur:
        parts.append(cur)
    return parts


def _infer():
    try:
        import torch
        return torch.inference_mode()
    except Exception:
        import contextlib
        return contextlib.nullcontext()


def synth(text: str, ref: Path | None) -> bytes:
    import numpy as np
    m = tts_model()
    chunks, sr = [], m.sr
    # Referencestemmen forberedes KUN én gang (før skete det for hver sætning, hvilket gav pauser i oplæsningen)
    if ref and ref.exists():
        key = (str(ref), ref.stat().st_mtime)
        if _models.get("ref_key") != key:
            m.prepare_conditionals(str(ref))
            _models["ref_key"] = key
    for sent in split_sentences(text):
        with _infer():
            wav = m.generate(sent, language_id="da")
        a = wav.squeeze().detach().cpu().numpy().astype("float32")
        chunks += [a, np.zeros(int(sr * 0.18), dtype="float32")]
    a = np.concatenate(chunks) if chunks else np.zeros(1, dtype="float32")
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)
    return buf.getvalue()


# ---------------- STT ----------------
def _cuda_dlls() -> None:
    """Windows: lad Whisper (CTranslate2) finde de CUDA/cuDNN-filer, som PyTorch allerede har med."""
    if sys.platform.startswith("win"):
        try:
            import torch
            lib = Path(torch.__file__).parent / "lib"
            os.add_dll_directory(str(lib))
            os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
        except Exception:
            pass


def stt_model():
    if "stt" not in _models:
        _cuda_dlls()
        from faster_whisper import WhisperModel
        dev = _device()
        _status["stt"] = "henter model (første gang ca. 1,5 GB)"
        _models["stt"] = WhisperModel(STT_MODEL, device=dev, compute_type=os.environ.get(
            "JARVIS_STT_COMPUTE", "int8_float16" if dev == "cuda" else "int8"))   # int8: ca. halvt så meget VRAM
        _status["stt"] = f"klar ({dev})"
    return _models["stt"]


def decode16k(data: bytes):
    from faster_whisper.audio import decode_audio
    return decode_audio(io.BytesIO(data), sampling_rate=16000)


def transcribe(audio) -> str:
    segs, _info = stt_model().transcribe(audio, language="da", beam_size=1, vad_filter=True,
                                         initial_prompt="Jarvis, sluk lyset i stuen. Hvad er klokken?")
    return " ".join(s.text.strip() for s in segs).strip()


# ---------------- stemme-ID ----------------
def encoder():
    if "enc" not in _models:
        from resemblyzer import VoiceEncoder
        _models["enc"] = VoiceEncoder(device=_device())
        _status["voiceid"] = "klar"
    return _models["enc"]


def speech_of(audio):
    """Lyden uden stilhed (resemblyzers VAD), 16 kHz."""
    import numpy as np
    from resemblyzer import preprocess_wav
    return preprocess_wav(np.asarray(audio, dtype="float32"), source_sr=16000)


def embed(audio, min_sec: float = 1.0):
    w = speech_of(audio)
    if len(w) < 16000 * min_sec:  # for lidt tale
        return None
    return encoder().embed_utterance(w)


def quality(audio) -> dict:
    """Simpelt kvalitetstjek af en optagelse: tale-længde, lydniveau og overstyring."""
    import numpy as np
    a = np.asarray(audio, dtype="float32")
    w = speech_of(a)
    peak = float(np.max(np.abs(a))) if a.size else 0.0
    rms = float(np.sqrt(np.mean(a ** 2))) if a.size else 0.0
    clip = float(np.mean(np.abs(a) > 0.98)) if a.size else 0.0
    problems = []
    if len(w) < 16000 * 2.0:
        problems.append("For lidt tale (tal mindst 2-3 sekunder)")
    if peak < 0.05 or rms < 0.004:
        problems.append("For lavt lydniveau (tal tættere på mikrofonen)")
    if clip > 0.01:
        problems.append("Lyden overstyrer (tal lidt længere fra mikrofonen)")
    return {"speech_sec": round(len(w) / 16000, 1), "peak": round(peak, 3), "problems": problems}


class VoiceStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self):
        import numpy as np
        return np.load(self.path) if self.path.exists() else None

    def enroll(self, emb, reset: bool = False) -> int:
        import numpy as np
        old = None if reset else self.load()
        allv = np.vstack([old, emb[None]]) if old is not None else emb[None]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.save(self.path, allv[-30:])
        return len(allv[-30:])

    def finish(self) -> dict:
        """Efter en fuld indlæring: fjern optagelser der ikke ligner de andre (støj, en anden person) og
        foreslå en tærskel ud fra hvor ens dine egne optagelser er."""
        import numpy as np
        v = self.load()
        if v is None or len(v) < 3:
            return {"ok": False, "error": "Mindst 3 gode optagelser er nødvendige."}
        n = v / np.linalg.norm(v, axis=1, keepdims=True)
        c = n.mean(0); c /= np.linalg.norm(c)
        sims = n @ c
        keep = sims >= max(0.6, float(np.median(sims)) - 0.12)
        if keep.sum() >= 3:
            n = n[keep]
            np.save(self.path, v[keep])
        c = n.mean(0); c /= np.linalg.norm(c)
        sims = n @ c
        thr = float(np.clip(np.min(sims) - 0.08, 0.62, 0.82))
        return {"ok": True, "samples": int(len(n)), "removed": int((~keep).sum()) if keep.sum() >= 3 else 0,
                "consistency": round(float(np.mean(sims)), 3), "threshold": round(thr, 3)}

    def score(self, emb) -> float | None:
        import numpy as np
        old = self.load()
        if old is None or emb is None:
            return None
        c = old.mean(0); c = c / np.linalg.norm(c)
        return float(np.dot(c, emb / np.linalg.norm(emb)))


# ---------------- HTTP ----------------
def make_handler(token: str, data_dir: Path):
    store = VoiceStore(data_dir / "voice" / "owner_voice.npy")
    ref = data_dir / "voice" / "jarvis_reference.wav"   # valgfri: ~10 sek. lyd, der giver stemmen sin klang

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # ingen tekst/lyd i logs (privatliv)
            pass

        def _json(self, code: int, obj: dict) -> None:
            b = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def _ok(self) -> bool:
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                self._json(403, {"error": "kun lokalt"}); return False
            if self.headers.get("Authorization", "") != f"Bearer {token}":
                self._json(401, {"error": "token"}); return False
            return True

        def _body(self) -> bytes:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_UPLOAD:
                raise ValueError("for stor")
            return self.rfile.read(n)

        def do_GET(self):
            if self.path == "/health":
                return self._json(200, {"ok": True, "pid": os.getpid(), "device": _device(), **_status})
            self._json(404, {})

        def do_POST(self):
            if not self._ok():
                return
            try:
                body = self._body()
                with _lock:
                    if self.path == "/tts":
                        text = json.loads(body)["text"][:2000]
                        wav = synth(text, ref)
                        self.send_response(200); self.send_header("Content-Type", "audio/wav")
                        self.send_header("Content-Length", str(len(wav))); self.end_headers(); self.wfile.write(wav)
                        return
                    if self.path == "/stt":
                        audio = decode16k(body)
                        text = transcribe(audio)
                        score = None
                        try:
                            score = store.score(embed(audio))
                        except Exception:
                            pass
                        return self._json(200, {"text": text, "speaker_score": score})
                    if self.path.startswith("/voiceid/enroll"):
                        audio = decode16k(body)
                        q = quality(audio)
                        e = embed(audio, 1.5)
                        if e is None or q["problems"]:
                            return self._json(400, {"error": "; ".join(q["problems"]) or "For lidt tale", "quality": q})
                        n = store.enroll(e, reset="reset=1" in self.path)
                        return self._json(200, {"ok": True, "samples": n, "quality": q})
                    if self.path == "/voiceid/finish":
                        return self._json(200, store.finish())
                    if self.path == "/voiceid/test":
                        audio = decode16k(body)
                        return self._json(200, {"score": store.score(embed(audio)), "quality": quality(audio)})
                    if self.path == "/shutdown":   # Jarvis lukker en gammel, efterladt stemmeserver
                        self._json(200, {"ok": True, "pid": os.getpid()})
                        threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
                        return
                    if self.path == "/voiceid/reset":
                        store.path.unlink(missing_ok=True)
                        return self._json(200, {"ok": True})
                self._json(404, {})
            except Exception as e:
                self._json(500, {"error": f"{type(e).__name__}: {str(e)[:200]}"})
    return H


class SingleServer(ThreadingHTTPServer):
    """Kun ÉN stemmeserver pr. port. Standarden (allow_reuse_address) lader på Windows to processer dele
    porten, og så sloges to kopier om grafikkortet (målt: 6 GB spildt VRAM og 5-10x langsommere svar)."""
    allow_reuse_address = not sys.platform.startswith("win")   # Linux: ok (TIME_WAIT); Windows: farlig
    daemon_threads = True

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _parent_alive(pid: int) -> bool:
    if sys.platform.startswith("win"):
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102   # WAIT_TIMEOUT = kører stadig
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _watch_parent() -> None:
    """Luk stemmeserveren, når Jarvis lukkes (også hvis vinduet bare krydses ned), så den ikke efterlades."""
    try:
        pid = int(os.environ.get("JARVIS_PARENT_PID") or 0)
    except ValueError:
        return
    if not pid:
        return
    while True:
        time.sleep(3)
        if not _parent_alive(pid):
            print("Jarvis er lukket - stemmeserveren lukker også.", flush=True)
            os._exit(0)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    data_dir = Path(os.environ.get("JARVIS_DATA_DIR") or root / "data")
    token = (data_dir / "api_token").read_text(encoding="utf-8").strip()
    srv = SingleServer(("127.0.0.1", PORT), make_handler(token, data_dir))
    threading.Thread(target=_watch_parent, daemon=True).start()
    print(f"Jarvis stemmeserver på 127.0.0.1:{PORT} ({_device()})", flush=True)

    def warm():  # indlæs modellerne i baggrunden, så første svar er hurtigt
        for f in (stt_model, tts_model, encoder):
            try:
                with _lock:
                    f()
            except Exception as e:
                print(f"Kunne ikke indlæse {f.__name__}: {e}", file=sys.stderr, flush=True)
                key = {"stt_model": "stt", "tts_model": "tts", "encoder": "voiceid"}[f.__name__]
                _status[key] = f"fejl: {type(e).__name__}"
    threading.Thread(target=warm, daemon=True).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
