"""Selvudvikling (Q14, Q19): Jarvis kan læse og forbedre sin egen kode, under kontrol.

Sådan fungerer det:
  1. code_read / code_list: Jarvis læser sin egen kode (grøn, ændrer intet).
  2. code_propose: Jarvis skriver et ændringsforslag. Det lægges i en sandkasse-kopi
     (data/selfdev/<id>/sandbox). Ingen af de kørende filer røres, og intet bliver kørt.
  3. code_apply (RØD, kræver godkendelse med PIN): først kører alle tests i sandkassen.
     Kun hvis de består, kopieres ændringen ind, efter at de gamle filer er taget i backup.
  4. code_rollback: gendan de gamle filer fra backup.

Adgang (v0.8, Mads' ønske 27-11-2026): Jarvis må foreslå ændringer i ALLE sine egne kode- og
dokumentfiler, også sikkerhedslaget og testene. Det der beskytter (Q17) er nu, at INTET ændres uden:
  * Mads' godkendelse med PIN (code_apply er altid rød, og det kan Jarvis ikke selv slå fra i den kørende proces),
  * at alle tests består i en sandkasse-kopi først,
  * backup af de gamle filer, så alt kan rulles tilbage.
Følsomme filer (sikkerhedslaget, adgangskontrol, kernen, testene) markeres tydeligt med en advarsel i forslaget.
Aldrig: nøgler (secrets.env), data-mappen, .git og programmer (.exe osv.).
"""
from __future__ import annotations

import asyncio
import difflib
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import uuid
from pathlib import Path

from .tools.registry import Tool, ToolRegistry

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = ("data/", ".git/", "config/secrets", ".venv/", "venv/", "node_modules/", "ui/assets/avatar3d/")
SENSITIVE = ("jarvis/security/", "jarvis/selfdev.py", "jarvis/server/app.py", "jarvis/core/assistant.py",
             "jarvis/core/factory.py", "jarvis/tools/registry.py", "jarvis/config.py", "tests/")
LOCKED = ()   # bevaret for bagudkompatibilitet: intet er længere helt låst (se SENSITIVE)
TEXT_EXT = {".py", ".js", ".css", ".html", ".md", ".json", ".txt", ".yaml", ".yml", ".svg", ".toml", ".bat",
            ".ps1", ".cfg", ".ini", ".sh"}
SKIP_DIRS = {"__pycache__", ".pytest_cache", "data", ".git", "venv", ".venv", "node_modules", "vendor"}
COPY_IGNORE = shutil.ignore_patterns("data", ".git", "__pycache__", "*.pyc", ".pytest_cache", "*.egg-info",
                                     "secrets.env", "venv", ".venv", "node_modules", "*.glb", "avatar3d", "backup*",
                                     "meshy", "*.zip", "*.log")
AUTO_DAILY_LIMIT = 10        # højst så mange automatiske ændringer pr. døgn


def _sandbox_base() -> Path:
    """Sandkassen ligger UDEN FOR OneDrive (lokal temp-mappe): OneDrive låser filer under synkronisering,
    hvilket gav 'WinError 5 Adgang nægtet' (27-11-2026)."""
    base = os.environ.get("LOCALAPPDATA")
    p = Path(base) / "Jarvis" / "sandbox" if base else Path(tempfile.gettempdir()) / "jarvis-sandbox"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _force_rmtree(p: Path) -> None:
    """Slet en mappe, også skrivebeskyttede filer; prøv igen et par gange (Windows/antivirus kan holde filer kort)."""
    def _onerr(func, path, *_):
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except OSError:
            pass
    for i in range(3):
        if not p.exists():
            return
        shutil.rmtree(p, onerror=_onerr)
        if p.exists():
            time.sleep(0.5 * (i + 1))
MAX_FILE = 200_000
TEST_TIMEOUT = 300


def _rel(path: str) -> str:
    p = (path or "").strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    if not p or ".." in p.split("/") or p.startswith("/") or ":" in p:
        raise PermissionError("Ugyldig sti")
    return p


def check_writable(path: str, root: Path = ROOT) -> str:
    rel = _rel(path)
    low = rel.lower()
    if low.startswith(FORBIDDEN) or "secret" in low or low.endswith(".env") or "/.env" in low:
        raise PermissionError(f"{rel} må Jarvis aldrig ændre (nøgler, data eller systemfiler).")
    if Path(rel).suffix.lower() not in TEXT_EXT:
        raise PermissionError("Kun kode- og tekstfiler kan ændres.")
    return rel


def is_sensitive(rel: str) -> bool:
    return any(rel == x or rel.startswith(x) for x in SENSITIVE)


def _readable(rel: str) -> bool:
    low = rel.lower()
    return not (low.startswith(FORBIDDEN) or "secret" in low or low.endswith(".env"))


def _sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


class SelfDev:
    def __init__(self, data_dir: Path, root: Path = ROOT, python: str = sys.executable) -> None:
        self.auto_enabled = None   # sættes af factory: lambda -> bool (indstillingen selfdev_auto)
        self.on_auto_apply = None  # sættes af factory: besked til Mads, når Jarvis selv har ændret noget
        self.root, self.python = Path(root), python
        self.dir = Path(data_dir) / "selfdev"
        self.dir.mkdir(parents=True, exist_ok=True)

    # ---------- læsning ----------
    def list(self, sub: str = "") -> list[str]:
        base = self.root / _rel(sub) if sub else self.root
        out = []
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(self.root).as_posix()
            if p.is_file() and p.suffix.lower() in TEXT_EXT and not (set(rel.split("/")[:-1]) & SKIP_DIRS) \
                    and _readable(rel):
                out.append(rel + (" (følsom: ekstra omhu)" if is_sensitive(rel) else ""))
        return out[:600]

    def search(self, text: str, folder: str = "") -> list[str]:
        """Find hvor noget står i koden (fx et funktionsnavn eller en tekst), så Jarvis ved hvilken fil den skal læse."""
        import re as _re
        if not text:
            raise ValueError("Angiv hvad der skal søges efter")
        try:
            rx = _re.compile(text, _re.I)
        except _re.error:
            rx = _re.compile(_re.escape(text), _re.I)
        hits = []
        for rel in self.list(folder):
            rel = rel.split(" (")[0]
            try:
                for i, line in enumerate((self.root / rel).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{rel}:{i}: {line.strip()[:160]}")
                        if len(hits) >= 80:
                            return hits
            except OSError:
                continue
        return hits

    def read(self, path: str, start: int = 1, lines: int = 400) -> dict:
        rel = _rel(path)
        p = self.root / rel
        if not _readable(rel) or not p.is_file():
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
            out.append({k: m[k] for k in ("id", "summary", "status", "files", "created", "tests", "sensitive", "auto", "applied") if k in m})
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
                cur = _replace_once(cur, _strip_linenos(ch["find"]), ch.get("replace", ""), rel)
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
        sens = sorted(r for r in new if is_sensitive(r))
        meta = {"id": pid, "summary": summary[:500], "status": "proposed", "created": time.time(),
                "files": sorted(new), "base_sha": {rel: _sha(self.root / rel) for rel in new}, "tests": None,
                "sensitive": sens}
        self._save(meta)
        return {"id": pid, "summary": meta["summary"], "files": meta["files"], "sensitive": sens,
                "warning": ("Følsomme filer ændres (sikkerhed/kerne/tests): læs ændringen grundigt før du godkender."
                            if sens else ""),
                "diff_preview": "".join(diff)[:3000],
                "next": ("Følsomme filer: brug code_apply (Mads godkender med PIN)." if sens else
                         "Almindelige filer: brug code_apply_auto og læg det selv ind, hvis du mener det er rigtigt "
                         "(tests køres i sandkasse først). Ellers code_apply med PIN.")}

    def diff(self, pid: str) -> str:
        self._meta(pid)
        return (self.dir / pid / "diff.patch").read_text(encoding="utf-8")

    async def _run_tests(self, pid: str) -> dict:
        d = self.dir / pid
        sb = _sandbox_base() / f"{pid}-{uuid.uuid4().hex[:6]}"   # ny mappe hver gang: aldrig en låst gammel
        try:
            return await self._run_tests_in(d, sb)
        finally:
            _force_rmtree(sb)

    async def _run_tests_in(self, d: Path, sb: Path) -> dict:
        shutil.copytree(self.root, sb, ignore=COPY_IGNORE)
        for f in (d / "files").rglob("*"):
            if f.is_file():
                tgt = sb / f.relative_to(d / "files")
                tgt.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, tgt)
        env = {**os.environ, "JARVIS_DATA_DIR": str(sb.parent / (sb.name + "-data")), "PYTHONDONTWRITEBYTECODE": "1"}
        env["JARVIS_VOICE_PORT"] = str(_free_port())   # sandkassen må ikke se den kørende stemmeserver (27-11-2026)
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
            check_writable(rel, self.root)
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
        _force_rmtree(self.dir / pid / "sandbox")   # rester fra ældre versioner
        meta["status"], meta["applied"] = "applied", time.time()
        self._save(meta)
        needs_restart = any(r.endswith(".py") for r in meta["files"])
        return {"ok": True, "id": pid, "files": meta["files"], "tests": res["summary"],
                "message": "Ændringen er lagt ind." + (" Genstart Jarvis (luk vinduet og kør start_jarvis.bat), "
                                                      "så den Python-kode bliver brugt." if needs_restart
                                                      else " Genindlæs siden for at se den.")}

    def discard(self, pid: str) -> dict:
        """Kassér et forslag, der ikke er anvendt (ændrer ingen filer, så ingen PIN)."""
        meta = self._meta(pid)
        if meta["status"] not in ("proposed", "tests_failed", "outdated"):
            raise RuntimeError("Kun forslag, der ikke er anvendt, kan kasseres")
        meta["status"] = "discarded"
        self._save(meta)
        return {"ok": True, "id": pid, "message": "Forslaget er kasseret."}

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


def _strip_linenos(t: str) -> str:
    """Modeller kopierer tit linjenumrene fra code_read med ("   12  tekst"). Fjern dem, hvis ALLE linjer har dem."""
    import re as _re
    lines = (t or "").split("\n")
    if lines and all(_re.match(r"^\s*\d+  ", l) or not l.strip() for l in lines) and any(l.strip() for l in lines):
        return "\n".join(_re.sub(r"^\s*\d+  ", "", l) for l in lines)
    return t


def _replace_once(cur: str, find: str, repl: str, rel: str) -> str:
    """Erstat præcis ét sted. Tåler forskelle i mellemrum for enden af linjer og CRLF/LF (typisk modelfejl)."""
    if not find:
        raise ValueError("'find' er tom")
    n = cur.count(find)
    if n == 1:
        return cur.replace(find, repl, 1)
    if n > 1:
        raise ValueError(f"Teksten findes {n} steder i {rel}. Tag flere linjer med i 'find', så den er unik.")
    # tolerant: sammenlign linje for linje uden mellemrum i enderne
    norm = lambda s: [l.rstrip() for l in s.replace("\r\n", "\n").split("\n")]  # noqa: E731
    cl, fl = norm(cur), norm(find.strip("\n"))
    hits = [i for i in range(len(cl) - len(fl) + 1) if cl[i:i + len(fl)] == fl]
    if len(hits) != 1:
        # sidste forsøg: ignorér også indrykning
        fl2 = [l.strip() for l in fl]
        hits = [i for i in range(len(cl) - len(fl) + 1) if [l.strip() for l in cl[i:i + len(fl)]] == fl2]
    if len(hits) == 1:
        i = hits[0]
        lines = cur.replace("\r\n", "\n").split("\n")
        return "\n".join(lines[:i] + repl.strip("\n").split("\n") + lines[i + len(fl):])
    if len(hits) > 1:
        raise ValueError(f"Teksten findes {len(hits)} steder i {rel}. Tag flere linjer med i 'find'.")
    raise ValueError(f"Teksten der skal erstattes blev ikke fundet i {rel}. Brug code_search eller code_read og "
                     "kopiér teksten præcist (uden linjenumre).")


def register(reg: ToolRegistry, sd: SelfDev) -> None:
    async def lst(a):
        return sd.list(a.get("folder") or "")

    async def search(a):
        return sd.search(str(a.get("text", "")), a.get("folder") or "")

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

    reg.register(Tool("code_list", "Vis alle Jarvis' egne kode- og dokumentfiler (følsomme er markeret)", "code_read", lst,
                      integration="selfdev", params={"folder": "str?"}))
    reg.register(Tool("code_search", "Søg i Jarvis' egen kode og dokumenter efter tekst/regex -> fil:linje", "code_read",
                      search, integration="selfdev", params={"text": "str", "folder": "str?"}))
    reg.register(Tool("code_read", "Læs en af Jarvis' egne kodefiler med linjenumre", "code_read", read,
                      integration="selfdev", params={"path": "str", "start": "int?", "lines": "int?"}))
    reg.register(Tool("code_propose",
                      "Foreslå en ændring af Jarvis' egen kode. changes = liste af {path, find, replace} "
                      "(foretrukket, find skal være unik tekst fra filen) eller {path, content} for nye filer. "
                      "Ændrer intet før code_apply er godkendt", "organize", propose, integration="selfdev",
                      params={"summary": "str", "changes": "list"}))
    reg.register(Tool("code_apply", "Kør tests i sandkasse og anvend et godkendt kodeforslag (kræver PIN)",
                      "self_modify", apply, integration="selfdev", params={"id": "str"}))
    async def apply_auto(a):
        pid = a.get("id", "")
        meta = sd._meta(pid)
        if not (sd.auto_enabled and sd.auto_enabled()):
            return {"error": "Automatisk selvudvikling er slået fra. Brug code_apply (kræver Mads' PIN)."}
        sens = [f for f in meta["files"] if is_sensitive(f)]
        if sens:
            return {"error": "Forslaget ændrer følsomme filer (" + ", ".join(sens) + "). Brug code_apply, så "
                             "Mads godkender med PIN."}
        if getattr(reg, "no_auto", False):
            return {"error": "Mads bad kun om et forslag. Læg det ikke ind; fortæl ham at det ligger klar under "
                             "System → Selvudvikling."}
        if getattr(reg, "tainted", False):
            return {"error": "Der er læst indhold udefra (web/mail/filer) i denne samtale. Af sikkerhedshensyn skal "
                             "denne ændring godkendes med code_apply (PIN)."}
        today = time.strftime("%Y-%m-%d")
        n = sum(1 for p in sd.proposals() if p.get("auto") and time.strftime("%Y-%m-%d",
                time.localtime(p.get("applied") or 0)) == today)
        if n >= AUTO_DAILY_LIMIT:
            return {"error": f"Grænsen på {AUTO_DAILY_LIMIT} automatiske ændringer i dag er nået. Brug code_apply."}
        res = await sd.apply(pid)
        if res.get("ok"):
            m = sd._meta(pid)
            m["auto"] = True
            sd._save(m)
            res["message"] = ("Jeg har selv lagt ændringen ind (tests bestået, backup taget). Den kan rulles tilbage "
                              f"under System → Selvudvikling. " + res["message"])
            if sd.on_auto_apply:
                try:
                    sd.on_auto_apply(m, res)
                except Exception:
                    pass
        return res

    reg.register(Tool("code_apply_auto",
                      "Anvend SELV et kodeforslag uden at spørge (kun almindelige filer; tests i sandkasse + backup). "
                      "Følsomme filer kræver code_apply med PIN", "self_modify_safe", apply_auto, integration="selfdev",
                      params={"id": "str"}))
    reg.register(Tool("code_rollback", "Rul en anvendt kodeændring tilbage", "system_change", rollback,
                      integration="selfdev", params={"id": "str"}))
