"""Filer og dokumenter (Q13, Q16 punkt 5).

Jarvis må kun arbejde i tilladte mapper (standard: Dokumenter, Skrivebord, Overførsler,
Billeder, Musik, Videoer og OneDrive i din brugermappe). Følsomme steder er altid spærret:
Jarvis' egne data og nøgler, .ssh, AppData, Windows og programmapper.

Læsning er grøn. Skrivning er gul (kræver godkendelse eller stående tilladelse),
og en eksisterende fil kopieres altid til en .bak-fil før den overskrives.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .registry import Tool, ToolRegistry

TEXT_EXT = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".py", ".js", ".ts", ".html", ".css", ".xml",
            ".ini", ".cfg", ".log", ".bat", ".ps1", ".sql", ".tsv", ".env.example"}
MAX_READ = 20000
BLOCKED_PARTS = {".ssh", ".gnupg", "appdata", "windows", "program files", "program files (x86)",
                 "programdata", "$recycle.bin", "system volume information"}
BLOCKED_NAMES = {"secrets.env", "api_token", "security.json", "hue.json", ".env"}


def default_roots() -> list[Path]:
    home = Path.home()
    names = ["Documents", "Dokumenter", "Desktop", "Skrivebord", "Downloads", "Overførsler",
             "Pictures", "Billeder", "Music", "Musik", "Videos", "Videoer", "OneDrive"]
    roots = [home / n for n in names if (home / n).is_dir()]
    return roots or [home]



DOC_EXT = {".pdf", ".docx", ".xlsx", ".xlsm"}


def read_document(p: Path) -> str:
    """PDF, Word og Excel -> ren tekst (Q16.5). Kræver pypdf / python-docx / openpyxl (gratis)."""
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(str(p))
            return "\n\n".join(f"[side {i + 1}]\n{(pg.extract_text() or '').strip()}" for i, pg in enumerate(r.pages[:60]))
        if ext == ".docx":
            import docx
            d = docx.Document(str(p))
            parts = [para.text for para in d.paragraphs if para.text.strip()]
            for t in d.tables:
                parts += [" | ".join(c.text.strip() for c in row.cells) for row in t.rows]
            return "\n".join(parts)
        import openpyxl
        wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets[:10]:
            out.append(f"[ark: {ws.title}]")
            for row in ws.iter_rows(values_only=True, max_row=500):
                if any(v is not None for v in row):
                    out.append("\t".join("" if v is None else str(v) for v in row))
        return "\n".join(out)
    except ImportError as e:
        raise RuntimeError(f"Mangler et gratis læse-modul ({e.name}). Kør: pip install pypdf python-docx openpyxl") from e

class FileTools:
    def __init__(self, roots: list[Path] | None = None, protected: list[Path] | None = None) -> None:
        self.roots = [Path(r).resolve() for r in (roots or default_roots())]
        self.protected = [Path(p).resolve() for p in (protected or [])]

    # ---------- sikkerhed ----------
    def resolve(self, path: str) -> Path:
        raw = (path or "").strip().strip('"')
        if not raw:
            raise ValueError("Angiv en sti")
        p = Path(os.path.expandvars(os.path.expanduser(raw)))
        if not p.is_absolute():
            p = self.roots[0] / p
        p = p.resolve()
        root = next((r for r in self.roots if p == r or r in p.parents), None)
        if root is None:
            raise PermissionError(f"Jarvis må kun arbejde i: {', '.join(str(r) for r in self.roots)}")
        if any(p == x or x in p.parents for x in self.protected):
            raise PermissionError("Den mappe er beskyttet (Jarvis' egne data).")
        low = [s.lower() for s in p.relative_to(root).parts]  # kun delen inde i den tilladte mappe
        if any(b in low for b in BLOCKED_PARTS) or p.name.lower() in BLOCKED_NAMES:
            raise PermissionError("Den sti er spærret af sikkerhedshensyn.")
        return p

    # ---------- handlinger ----------
    def list(self, path: str = "") -> dict:
        if not path:
            return {"roots": [str(r) for r in self.roots]}
        p = self.resolve(path)
        if not p.is_dir():
            raise FileNotFoundError(f"Mappen findes ikke: {p}")
        items = []
        for c in sorted(p.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))[:200]:
            try:
                items.append({"name": c.name, "dir": c.is_dir(), "size": None if c.is_dir() else c.stat().st_size})
            except OSError:
                continue
        return {"path": str(p), "items": items}

    def search(self, query: str, path: str = "", limit: int = 30) -> dict:
        q = (query or "").lower().strip()
        if not q:
            raise ValueError("Tom søgning")
        bases = [self.resolve(path)] if path else self.roots
        hits: list[str] = []
        for base in bases:
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d.lower() not in BLOCKED_PARTS and not d.startswith(".")]
                for f in filenames:
                    if q in f.lower() and f.lower() not in BLOCKED_NAMES:
                        hits.append(str(Path(dirpath) / f))
                        if len(hits) >= limit:
                            return {"query": query, "files": hits, "more": True}
        return {"query": query, "files": hits}

    def read(self, path: str) -> dict:  # noqa: D401
        p = self.resolve(path)
        if not p.is_file():
            raise FileNotFoundError(f"Filen findes ikke: {p}")
        if p.suffix.lower() in DOC_EXT:
            text = read_document(p)
        elif p.suffix.lower() not in TEXT_EXT:
            return {"path": str(p), "error": f"Jarvis kan ikke læse {p.suffix or 'denne type'} endnu."}
        else:
            text = p.read_text(encoding="utf-8", errors="replace")
        return {"path": str(p), "text": text[:MAX_READ], "truncated": len(text) > MAX_READ}

    def write(self, path: str, content: str, append: bool = False) -> dict:
        p = self.resolve(path)
        if p.suffix.lower() not in TEXT_EXT:
            raise PermissionError("Jarvis skriver kun tekstfiler (fx .txt, .md, .csv).")
        p.parent.mkdir(parents=True, exist_ok=True)
        backup = None
        if p.exists() and not append:
            backup = p.with_name(p.name + ".bak")
            shutil.copy2(p, backup)
        with p.open("a" if append else "w", encoding="utf-8") as f:
            f.write(content or "")
        return {"ok": True, "path": str(p), "backup": str(backup) if backup else None}


def register(reg: ToolRegistry, ft: FileTools) -> None:
    async def lst(a):
        return ft.list(a.get("path") or "")

    async def search(a):
        return ft.search(a.get("query", ""), a.get("path") or "")

    async def read(a):
        return ft.read(a.get("path", ""))

    async def write(a):
        return ft.write(a.get("path", ""), a.get("content", ""), bool(a.get("append")))

    reg.register(Tool("files_list", "Vis indholdet af en mappe (tom sti = vis tilladte mapper)", "read_file", lst,
                      integration="files", params={"path": "str?"}))
    reg.register(Tool("files_search", "Find filer efter navn i dine mapper", "read_file", search,
                      integration="files", params={"query": "str", "path": "str?"}))
    reg.register(Tool("files_read", "Læs en tekstfil", "read_file", read, integration="files", params={"path": "str"}))
    reg.register(Tool("files_write", "Opret eller skriv en tekstfil (eksisterende fil gemmes som .bak først)",
                      "write_file", write, integration="files",
                      params={"path": "str", "content": "str", "append": "bool?"}))
