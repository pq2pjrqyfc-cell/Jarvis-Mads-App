"""Selvudvikling (Q14, Q19): Jarvis kan læse og forbedre sin egen kode, under kontrol.

Sådan fungerer det:
  1. code_read / code_list: Jarvis læser sin egen kode (grøn, ændrer intet).
  2. code_propose: Jarvis skriver et ændringsforslag. Det lægges i en sandkasse-kopi
     (data/selfdev/<id>/sandbox). Ingen af de kørende filer røres, og intet bliver kørt.
  3. code_apply (RØD, kræver godkendelse med PIN): først kører alle tests i sandkassen.
     Kun hvis de består, kopieres ændringen ind, efter at de gamle filer er taget i backup.
  4. code_rollback: gendan de gamle filer fra backup.

Sikkerhedslaget er låst (Q17: "Et separat sikkerhedslag skal forhindre, at Jarvis kan omgå sine egne
sikkerhedsregler"). Jarvis kan derfor aldrig ændre: jarvis/security/, denne fil, serverens adgangskontrol,
kernens værktøjskontrol (assistant.py/factory.py), eksisterende tests, nøgler eller data.
"""
from __future__ import annotations

import asyncio
import difflib
import hashlib
import json
import os
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from .tools.registry import Tool, ToolRegistry

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_DIRS = ("jarvis/", "ui/", "tests/", "docs/")
LOCKED = ("jarvis/security/", "jarvis/selfdev.py", "jarvis/server/app.py", "jarvis/core/assistant.py",
          "jarvis/core/factory.py", "jarvis/tools/registry.py", "jarvis/config.py", "tests/conftest.py")
TEXT_EXT = {".py", ".js", ".css", ".html", ".md", ".json", ".txt", ".yaml", ".yml", ".svg"}
COPY_IGNORE = shutil.ignore_patterns("data", ".git", "__pycache__", "*.pyc", ".pytest_cache", "*.egg-info",
                                     "secrets.env", "venv", ".venv", "node_modules")
MAX_FILE = 200_000
TEST_TIMEOUT = 300


def _rel(path: str) -> str:
    p = (path or "").strip().replace("\\", "/").lstrip("./")
    if not p or ".." in p.split("/") or p.startswith("/") or ":" in p:
        raise PermissionError("Ugyldig sti")
    return p


def check_writable(path: str, root: Path = ROOT) -> str:
    rel = _rel(path)
    if not rel.startswith(ALLOWED_DIRS):
        raise PermissionError(f"Jarvis må kun ændre filer i {', '.join(ALLOWED_DIRS)}")
    if any(rel == x or rel.startswith(x) for x in LOCKED):
        raise PermissionError(f"{rel} er en del af det låste sikkerhedslag og kan ikke ændres af Jarvis selv.")
    if Path(rel).suffix.lower() not in TEXT_EXT:
        raise PermissionError("Kun kode- og tekstfiler kan ændres.")
    if rel.startswith("tests/") and (root / rel).exists():
        raise PermissionError("Eksisterende tests må ikke ændres (så de ikke kan svækkes). Tilføj en ny testfil i stedet.")
    return rel


def _sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


class SelfDev:
    def __init__(self, data_dir: Path, root: Path = ROOT, python: str = sys.executable) -> None:
        self.root, self.python = Path(root), python
        self.dir = Path(data_dir) / "selfdev"
        self.dir.mkdir(parents=True, exist_ok=True)

    # ---------- læsning ----------
    def list(self, sub: str = "") -> list[str]:
        base = self.root / _rel(sub) if sub else self.root
        out = []
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(self.root).as_posix()
            if p.is_file() and rel.startswith(ALLOWED_DIRS + ("config/jarvis.example.yaml",)) and p.suffix in TEXT_EXT \
                    and "__pycache__" not in rel:
                out.append(rel + (" (låst)" if any(rel.startswith(x) for x in LOCKED) else ""))
        return out[:400]

    def read(self, path: str, start: int = 1, lines: int = 400) -> dict:
        rel = _rel(path)
        p = self.root / rel
        if not rel.startswith(ALLOWED_DIRS) or not p.is_file():
            raise FileNotFoundError(f"Findes ikke eller må ikke læses: {rel}")
        all_lines = p.read_text(encoding="utf-8").splitlines()
        s = max(1, int(start or 1))
        chunk = all_lines[s - 1: s - 1 + max(1, min(800, int(lines or 400)))]
        return {"path": rel, "total_lines": len(all_lines), "from": s,
                "text": "\n".join(f"{i + s:5d}  {l}" for i, l in enumerate(chunk))}

    # ---------- forslag ----------
    def _meta(self, pid: str) -> dict:
        f = self.dir / pid / "proposal.json"
        if not f.exists():
            raise KeyError(f"Forslaget {pid} findes ikke")
        return json.loads(f.read_text(encoding="utf-8"))

    def _save(self, meta: dict) -> None:
        (self.dir / meta["id"] / "proposal.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    def proposals(self) -> list[dict]:
        out = []
        for f in sorted(self.dir.glob("*/proposal.json"), key=lambda f: f.stat().st_mtime, reverse=True)[:30]:
            m = json.loads(f.read_text(encoding="utf-8"))
            out.append({k: m[k] for k in ("id", "summary", "status", "files", "created", "tests") if k in m})
        return out

    def propose(self, summary: str, changes: list[dict]) -> dict:
        if not summary or not changes:
            raise ValueError("Angiv summary og mindst én ændring")
        pid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        new: dict[str, str] = {}
        for ch in changes:
            rel = check_writable(ch.get("path", ""), self.root)
            cur = new.get(rel)
            if cur is None:
                cur = (self.root / rel).read_text(encoding="utf-8") if (self.root / rel).exists() else ""
            if "content" in ch:
                cur = ch["content"]
            elif "find" in ch:
                if ch["find"] not in cur:
                    raise ValueError(f"Teksten der skal erstattes blev ikke fundet i {rel}. Læs filen igen med code_read.")
                if cur.count(ch["find"]) > 1:
                    raise ValueError(f"Teksten findes flere steder i {rel}. Tag mere kontekst med i 'find'.")
                cur = cur.replace(ch["find"], ch.get("replace", ""), 1)
            else:
                raise ValueError("Hver ændring skal have enten 'content' (hel fil) eller 'find' + 'replace'")
            if len(cur) > MAX_FILE:
                raise ValueError(f"{rel} bliver for stor")
            new[rel] = cur
        d = self.dir / pid
        files_dir = d / "files"
        diff = []
        for rel, txt in new.items():
            old = (self.root / rel).read_text(encoding="utf-8").splitlines(True) if (self.root / rel).exists() else []
            diff += difflib.unified_diff(old, txt.splitlines(True), f"a/{rel}", f"b/{rel}")
            (files_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            (files_dir / rel).write_text(txt, encoding="utf-8")
        (d / "diff.patch").write_text("".join(diff), encoding="utf-8")
        meta = {"id": pid, "summary": summary[:500], "status": "proposed", "created": time.time(),
                "files": sorted(new), "base_sha": {rel: _sha(self.root / rel) for rel in new}, "tests": None}
        self._save(meta)
        return {"id": pid, "summary": meta["summary"], "files": meta["files"],
                "diff_preview": "".join(diff)[:3000],
                "next": "Bed om godkendelse med code_apply (kræver PIN). Testene køres i en sandkasse før noget ændres."}

    def diff(self, pid: str) -> str:
        self._meta(pid)
        return (self.dir / pid / "diff.patch").read_text(encoding="utf-8")

    async def _run_tests(self, pid: str) -> dict:
        d = self.dir / pid
        sb = d / "sandbox"
        if sb.exists():
            shutil.rmtree(sb)
        shutil.copytree(self.root, sb, ignore=COPY_IGNORE)
        for f in (d / "files").rglob("*"):
            if f.is_file():
                tgt = sb / f.relative_to(d / "files")
                tgt.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, tgt)
        env = {**os.environ, "JARVIS_DATA_DIR": str(d / "sandbox-data"), "PYTHONDONTWRITEBYTECODE": "1"}
        for k in list(env):  # sandkassen får ingen nøgler
            if k.endswith(("_API_KEY", "_TOKEN", "_PASSWORD")) or k in ("HA_URL", "CALENDAR_ICS_URL"):
                env.pop(k)
        proc = await asyncio.create_subprocess_exec(self.python, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                                                    cwd=str(sb), env=env, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), TEST_TIMEOUT)
        except asyncio.TimeoutError:
            proc.kill()
            return {"passed": False, "summary": f"Testene tog over {TEST_TIMEOUT} sekunder og blev stoppet."}
        text = out.decode("utf-8", "replace")
        last = [l for l in text.strip().splitlines() if l.strip()][-1:] or [""]
        return {"passed": proc.returncode == 0, "summary": last[0][:300], "output_tail": text[-2500:]}

    async def apply(self, pid: str) -> dict:
        meta = self._meta(pid)
        if meta["status"] not in ("proposed", "tests_failed"):
            raise RuntimeError(f"Forslaget kan ikke anvendes (status: {meta['status']})")
        for rel, sha in meta["base_sha"].items():
            check_writable(rel, self.root) if not rel.startswith("tests/") or sha is None else None
            if _sha(self.root / rel) != sha:
                meta["status"] = "outdated"
                self._save(meta)
                raise RuntimeError(f"{rel} er ændret siden forslaget blev lavet. Lav et nyt forslag.")
        res = await self._run_tests(pid)
        meta["tests"] = res
        if not res["passed"]:
            meta["status"] = "tests_failed"
            self._save(meta)
            return {"ok": False, "id": pid, "tests": res,
                    "message": "Testene fejlede i sandkassen. Intet er ændret i den kørende Jarvis."}
        backup = self.dir / pid / "backup"
        for rel in meta["files"]:
            src = self.root / rel
            if src.exists():
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, backup / rel)
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.dir / pid / "files" / rel, src)
        shutil.rmtree(self.dir / pid / "sandbox", ignore_errors=True)
        meta["status"], meta["applied"] = "applied", time.time()
        self._save(meta)
        needs_restart = any(r.endswith(".py") for r in meta["files"])
        return {"ok": True, "id": pid, "files": meta["files"], "tests": res["summary"],
                "message": "Ændringen er lagt ind." + (" Genstart Jarvis (luk vinduet og kør start_jarvis.bat), "
                                                      "så den Python-kode bliver brugt." if needs_restart
                                                      else " Genindlæs siden for at se den.")}

    def rollback(self, pid: str) -> dict:
        meta = self._meta(pid)
        if meta["status"] != "applied":
            raise RuntimeError("Kun anvendte ændringer kan rulles tilbage")
        backup = self.dir / pid / "backup"
        for rel in meta["files"]:
            if (backup / rel).exists():
                shutil.copy2(backup / rel, self.root / rel)
            elif (self.root / rel).exists():
                (self.root / rel).unlink()  # filen var ny i forslaget
        meta["status"] = "rolled_back"
        self._save(meta)
        return {"ok": True, "id": pid, "message": "De gamle filer er gendannet. Genstart Jarvis."}


def register(reg: ToolRegistry, sd: SelfDev) -> None:
    async def lst(a):
        return sd.list(a.get("folder") or "")

    async def read(a):
        return sd.read(a.get("path", ""), a.get("start") or 1, a.get("lines") or 400)

    async def propose(a):
        ch = a.get("changes")
        if isinstance(ch, dict):
            ch = [ch]
        return sd.propose(a.get("summary", ""), ch or [])

    async def apply(a):
        return await sd.apply(a.get("id", ""))

    async def rollback(a):
        return sd.rollback(a.get("id", ""))

    reg.register(Tool("code_list", "Vis Jarvis' egne kodefiler (låste filer er markeret)", "code_read", lst,
                      integration="selfdev", params={"folder": "str?"}))
    reg.register(Tool("code_read", "Læs en af Jarvis' egne kodefiler med linjenumre", "code_read", read,
                      integration="selfdev", params={"path": "str", "start": "int?", "lines": "int?"}))
    reg.register(Tool("code_propose",
                      "Foreslå en ændring af Jarvis' egen kode. changes = liste af {path, find, replace} "
                      "(foretrukket, find skal være unik tekst fra filen) eller {path, content} for nye filer. "
                      "Ændrer intet før code_apply er godkendt", "organize", propose, integration="selfdev",
                      params={"summary": "str", "changes": "list"}))
    reg.register(Tool("code_apply", "Kør tests i sandkasse og anvend et godkendt kodeforslag (kræver PIN)",
                      "self_modify", apply, integration="selfdev", params={"id": "str"}))
    reg.register(Tool("code_rollback", "Rul en anvendt kodeændring tilbage", "system_change", rollback,
                      integration="selfdev", params={"id": "str"}))
