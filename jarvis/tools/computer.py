"""Computer control, første trin (Q13): åbn programmer, links og filer, og læs systemstatus.

Åbning er "computer_control"/"browser_action" (gul): Jarvis spørger først, medmindre du har
givet stående tilladelse. Systemstatus er grøn. Fuld mus/tastatur-styring er næste fase
(se docs/STATUS_Q1_Q20.md), fordi den kræver et separat, isoleret agent-lag.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from .registry import Tool, ToolRegistry

# Kendte programmer -> kommando på Windows. Alt andet afvises (ingen vilkårlige kommandoer).
APPS = {
    "notesblok": "notepad", "notepad": "notepad", "lommeregner": "calc", "calculator": "calc", "calc": "calc",
    "stifinder": "explorer", "explorer": "explorer", "paint": "mspaint", "word": "winword", "excel": "excel",
    "powerpoint": "powerpnt", "outlook": "outlook", "edge": "msedge", "chrome": "chrome", "firefox": "firefox",
    "spotify": "spotify:", "indstillinger": "ms-settings:", "settings": "ms-settings:", "teams": "msteams:",
    "kalender": "outlookcal:", "mail": "outlookmail:", "fotos": "ms-photos:", "ur": "ms-clock:",
    "opgavestyring": "taskmgr", "task manager": "taskmgr", "vscode": "code", "visual studio code": "code",
}


def _default_opener(target: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(target)  # type: ignore[attr-defined]  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def _memory() -> dict:
    if sys.platform.startswith("win"):
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong),
                        ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))  # type: ignore[attr-defined]
        return {"ram_total_gb": round(m.ullTotalPhys / 2**30, 1), "ram_free_gb": round(m.ullAvailPhys / 2**30, 1),
                "ram_used_pct": m.dwMemoryLoad}
    try:
        info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line)
        tot = int(info["MemTotal"].split()[0]) / 2**20
        free = int(info["MemAvailable"].split()[0]) / 2**20
        return {"ram_total_gb": round(tot, 1), "ram_free_gb": round(free, 1), "ram_used_pct": round(100 * (1 - free / tot))}
    except Exception:
        return {}


class Computer:
    def __init__(self, opener: Callable[[str], None] | None = None) -> None:
        self.opener = opener or _default_opener
        self.started = time.time()

    def open_url(self, url: str) -> dict:
        url = (url or "").strip()
        if not re.match(r"^https?://", url):
            if re.match(r"^[\w.-]+\.[a-z]{2,}(/.*)?$", url, re.I):
                url = "https://" + url
            else:
                raise ValueError("Kun http(s)-links kan åbnes.")
        self.opener(url)
        return {"ok": True, "opened": url}

    def open_app(self, name: str) -> dict:
        key = (name or "").strip().lower()
        target = APPS.get(key)
        if not target:
            raise ValueError(f"Ukendt program '{name}'. Kendte: {', '.join(sorted(APPS))}")
        self.opener(target)
        return {"ok": True, "opened": key}

    def open_file(self, path: Path) -> dict:
        if path.suffix.lower() in {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr", ".com", ".lnk", ".reg"}:
            raise PermissionError("Jarvis åbner ikke programfiler eller scripts. Det skal du selv gøre.")
        self.opener(str(path))
        return {"ok": True, "opened": str(path)}

    def system_info(self, data_dir: Path | None = None) -> dict:
        disk_path = Path.home().anchor or "/"
        du = shutil.disk_usage(disk_path)
        return {"os": f"{platform.system()} {platform.release()}", "cpu_cores": os.cpu_count(),
                "disk": {"path": disk_path, "free_gb": round(du.free / 2**30, 1), "total_gb": round(du.total / 2**30, 1)},
                **_memory(), "python": platform.python_version(),
                "jarvis_uptime_min": round((time.time() - self.started) / 60)}


def register(reg: ToolRegistry, comp: Computer, files=None) -> None:
    async def url(a):
        return comp.open_url(a.get("url", ""))

    async def app(a):
        return comp.open_app(a.get("name", ""))

    async def sysinfo(_a):
        return comp.system_info()

    reg.register(Tool("open_url", "Åbn et link i browseren på PC'en", "browser_action", url,
                      integration="computer", params={"url": "str"}))
    reg.register(Tool("open_app", "Åbn et program på PC'en, fx notesblok, spotify, excel, lommeregner", "computer_control",
                      app, integration="computer", params={"name": "str"}))
    reg.register(Tool("system_info", "Vis PC'ens status: diskplads, RAM, CPU, oppetid", "status", sysinfo,
                      integration="computer"))
    if files is not None:
        async def ofile(a):
            return comp.open_file(files.resolve(a.get("path", "")))
        reg.register(Tool("open_file", "Åbn en fil (dokument, billede, PDF) i dens normale program", "computer_control",
                          ofile, integration="computer", params={"path": "str"}))
