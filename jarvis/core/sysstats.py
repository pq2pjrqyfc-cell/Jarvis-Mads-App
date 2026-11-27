"""Systemstatus til HUD'en: grafikkort (alle NVIDIA-kort), CPU, RAM, disk og hvilke AI-modeller der er indlæst.

Kun standardbiblioteket + nvidia-smi (følger med NVIDIA-driveren), så der skal ikke installeres noget.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

_lock = threading.Lock()
_cache: dict = {"t": 0.0, "data": None}
_cpu_prev: tuple[float, float] | None = None


def _run(cmd: list[str], timeout: float = 3) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags).stdout


def gpus() -> list[dict]:
    exe = shutil.which("nvidia-smi") or (r"C:\Windows\System32\nvidia-smi.exe" if sys.platform.startswith("win") else None)
    if not exe or not Path(exe).exists():
        return []
    q = "index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,fan.speed"
    try:
        out = _run([exe, f"--query-gpu={q}", "--format=csv,noheader,nounits"])
    except Exception:
        return []
    res = []
    for line in out.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 6:
            continue
        num = lambda s: float(s) if s.replace(".", "", 1).isdigit() else None  # noqa: E731
        res.append({"index": int(p[0]), "name": p[1].replace("NVIDIA GeForce ", ""), "util": num(p[2]),
                    "mem_used": num(p[3]), "mem_total": num(p[4]), "temp": num(p[5]),
                    "power": num(p[6]) if len(p) > 6 else None, "fan": num(p[7]) if len(p) > 7 else None})
    return res


def _cpu_times() -> tuple[float, float] | None:
    if sys.platform.startswith("win"):
        import ctypes
        from ctypes import wintypes
        idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            return None
        v = lambda f: (f.dwHighDateTime << 32) + f.dwLowDateTime  # noqa: E731
        return float(v(idle)), float(v(kern) + v(user))          # kernetid inkluderer idle
    try:
        f = [float(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
        return f[3] + (f[4] if len(f) > 4 else 0), sum(f)
    except Exception:
        return None


def cpu_percent() -> float | None:
    global _cpu_prev
    cur = _cpu_times()
    if not cur:
        return None
    prev, _cpu_prev = _cpu_prev, cur
    if not prev:
        time.sleep(0.15)
        return cpu_percent()
    d_idle, d_tot = cur[0] - prev[0], cur[1] - prev[1]
    return round(100 * (1 - d_idle / d_tot), 1) if d_tot > 0 else None


def memory() -> dict | None:
    if sys.platform.startswith("win"):
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                        ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
        m = MS(); m.len = ctypes.sizeof(MS)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return {"used_gb": round((m.total - m.avail) / 2**30, 1), "total_gb": round(m.total / 2**30, 1)}
    try:
        info = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines()}
        tot, av = info["MemTotal"] * 1024, info.get("MemAvailable", info["MemFree"]) * 1024
        return {"used_gb": round((tot - av) / 2**30, 1), "total_gb": round(tot / 2**30, 1)}
    except Exception:
        return None


def disk(path: Path) -> dict | None:
    try:
        u = shutil.disk_usage(path)
        return {"used_gb": round(u.used / 2**30), "total_gb": round(u.total / 2**30)}
    except OSError:
        return None


def ollama_loaded() -> list[dict]:
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    try:
        r = httpx.get(f"{base}/api/ps", timeout=1)
        return [{"name": m.get("name"), "vram_gb": round((m.get("size_vram") or 0) / 2**30, 1)}
                for m in r.json().get("models", [])] if r.status_code == 200 else []
    except Exception:
        return []


def stats(root: Path, max_age: float = 2.0) -> dict:
    """Samlet status (caches 2 sek., så flere åbne skærme ikke belaster PC'en)."""
    with _lock:
        if _cache["data"] and time.time() - _cache["t"] < max_age:
            return _cache["data"]
        data = {"time": time.time(), "cpu": cpu_percent(), "ram": memory(), "disk": disk(root), "gpus": gpus(),
                "models": ollama_loaded()}
        _cache.update(t=time.time(), data=data)
        return data
