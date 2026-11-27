"""Claude Code som Jarvis' "storebror": store opgaver (ret/byg/diagnosticér i Jarvis' egen kode) gives videre
til Claude Code-programmet på PC'en, der kører på Mads' eget Claude-abonnement (ingen API-nøgle, intet API-forbrug).

Sikkerhed:
- Kategori "claude_code" er gul: Mads godkender hver opgave (kan gives stående tilladelse under System).
- Arbejder kun i Jarvis-mappen; må redigere filer og køre testene, men ikke vilkårlige kommandoer.
- ANTHROPIC_API_KEY m.fl. fjernes fra miljøet, så den bruger abonnementet og aldrig ser nøgler.
- Der tages en zip-backup af koden før hver opgave (data/claude_code/backup-*.zip).
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

from .registry import Tool, ToolRegistry

ALLOWED_TOOLS = "Read,Edit,Write,Glob,Grep,Bash(python -m pytest:*),Bash(pytest:*)"
TIMEOUT = 20 * 60
BACKUP_DIRS = ("jarvis", "ui", "tests", "docs", "scripts", "config")


def find_claude() -> str | None:
    exe = shutil.which("claude")
    if exe:
        return exe
    if sys.platform.startswith("win"):
        for p in (Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd",
                  Path(os.environ.get("USERPROFILE", "")) / ".local" / "bin" / "claude.exe"):
            if p.exists():
                return str(p)
    return None


def backup(root: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    z = dest / f"backup-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for d in BACKUP_DIRS:
            for f in (root / d).rglob("*"):
                rel = f.relative_to(root).as_posix()
                if f.is_file() and "__pycache__" not in rel and "secrets" not in rel and "avatar3d" not in rel \
                        and f.stat().st_size < 5_000_000:
                    zf.write(f, rel)
        for f in root.glob("*.*"):
            if f.is_file() and f.suffix in (".md", ".toml", ".bat", ".txt"):
                zf.write(f, f.name)
    return z


def clean_env() -> dict:
    env = dict(os.environ)
    for k in list(env):
        if k.endswith(("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD")) or k.startswith("ANTHROPIC"):
            env.pop(k)
    return env


class ClaudeCode:
    def __init__(self, root: Path, data_dir: Path) -> None:
        self.root, self.dir = Path(root), Path(data_dir) / "claude_code"
        self.jobs: dict[str, dict] = {}
        self.notify = None    # sættes af factory: callable(text)

    async def _run(self, jid: str, task: str, exe: str) -> None:
        job = self.jobs[jid]
        prompt = ("Du arbejder for Jarvis (Mads' personlige assistent) i dens egen kodemappe. Svar og skriv på dansk. "
                  "Rør aldrig data/, config/secrets.env eller nøgler. Kør testene (python -m pytest -q) efter ændringer, "
                  "og ret dem hvis de fejler. Afslut med et kort resumé af hvad du ændrede.\n\nOpgave: " + task)
        try:
            proc = await asyncio.create_subprocess_exec(
                exe, "-p", prompt, "--output-format", "json", "--permission-mode", "acceptEdits",
                "--allowedTools", ALLOWED_TOOLS, "--max-turns", "40", cwd=str(self.root), env=clean_env(),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT)
            text = out.decode("utf-8", "replace")
            try:
                d = json.loads(text)
                job["result"] = str(d.get("result", ""))[:6000]
                job["ok"] = not d.get("is_error", False)
            except json.JSONDecodeError:
                job["result"], job["ok"] = (text or err.decode("utf-8", "replace"))[-4000:], proc.returncode == 0
        except asyncio.TimeoutError:
            job["result"], job["ok"] = f"Stoppet efter {TIMEOUT // 60} minutter.", False
        except Exception as e:
            job["result"], job["ok"] = f"{type(e).__name__}: {e}", False
        job["status"] = "done" if job.get("ok") else "failed"
        job["finished"] = time.time()
        if self.notify:
            try:
                self.notify(f"Claude Code er færdig med: {task[:80]}\n\n{job['result'][:800]}"
                            "\n\nGenstart Jarvis, hvis Python-kode er ændret.")
            except Exception:
                pass

    async def start(self, task: str) -> dict:
        task = (task or "").strip()
        if not task:
            return {"error": "Beskriv opgaven."}
        exe = find_claude()
        if not exe:
            return {"error": "Claude Code er ikke installeret på PC'en.",
                    "how": "Mads: åbn PowerShell og kør 'npm install -g @anthropic-ai/claude-code', kør derefter "
                           "'claude' én gang og log ind med din Claude-konto."}
        if any(j["status"] == "running" for j in self.jobs.values()):
            return {"error": "Claude Code arbejder allerede på en opgave. Vent til den er færdig."}
        b = await asyncio.to_thread(backup, self.root, self.dir)
        jid = time.strftime("cc-%H%M%S")
        self.jobs[jid] = {"id": jid, "task": task, "status": "running", "started": time.time(), "backup": b.name}
        asyncio.get_running_loop().create_task(self._run(jid, task, exe))
        return {"ok": True, "id": jid, "backup": b.name,
                "message": "Claude Code arbejder på det i baggrunden. Mads får besked, når det er færdigt."}


def register(reg: ToolRegistry, cc: ClaudeCode) -> None:
    async def start(a):
        return await cc.start(str(a.get("task", "")))

    async def status(a):
        return list(cc.jobs.values())[-5:] or {"message": "Ingen opgaver endnu."}

    reg.register(Tool("claude_code",
                      "Giv en STOR opgave i Jarvis' egen kode videre til Claude Code (byg ny funktion, find og ret en "
                      "svær fejl, omskriv flere filer). Kører i baggrunden på Mads' Claude-abonnement. Beskriv opgaven "
                      "præcist og fuldstændigt", "claude_code", start, integration="claude_code",
                      params={"task": "str"}))
    reg.register(Tool("claude_code_status", "Se status/resultat for Claude Code-opgaver", "status", status,
                      integration="claude_code"))
