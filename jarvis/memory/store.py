"""Markdown-hukommelse (Q7).

Struktur:
  data/memory/JARVIS_MEMORY.md        central oversigt (genereres automatisk, læsbar for mennesker)
  data/memory/sections/<sektion>.md    én fil pr. sektion med punkter
  data/memory/.history/                tidsstemplede snapshots før hver ændring (versionering/rollback)

Hvert punkt: `- [id] YYYY-MM-DD tekst #tag1 #tag2`
Retrieval: BM25-lignende nøgleordsscore, så kun relevante punkter hentes ind i konteksten.
Arkitekturen tillader senere at tilføje vektor-/graf-indeks oven på de samme Markdown-filer.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import secrets
import shutil
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

SECTIONS = [
    "User Profile", "Preferences", "Personality", "Important Decisions", "Projects",
    "Ongoing Tasks", "Important Relationships", "Learned Behaviors", "Skills & Workflows",
    "System Configuration", "Lessons Learned", "Historical Memory",
]
_ENTRY_RE = re.compile(r"^- \[(?P<id>[A-Za-z0-9_-]+)\] (?P<date>\d{4}-\d{2}-\d{2}) (?P<text>.*?)(?P<tags>(?: #[\wæøåÆØÅ-]+)*)\s*$")
_TOKEN_RE = re.compile(r"[\wæøåÆØÅ]+", re.UNICODE)
_STOP = {"og", "i", "at", "det", "en", "et", "er", "til", "på", "med", "for", "the", "a", "an", "is",
         "of", "to", "and", "jeg", "du", "han", "hun", "vi", "de", "som", "har", "kan", "min", "mit"}


def slug(section: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", section.lower()).strip("-")


def tokens(text: str) -> list[str]:
    return [t for t in (w.lower() for w in _TOKEN_RE.findall(text)) if t not in _STOP and len(t) > 1]


@dataclass
class Entry:
    id: str
    date: str
    text: str
    section: str
    tags: list[str] = field(default_factory=list)

    def to_line(self) -> str:
        tags = "".join(f" #{t}" for t in self.tags)
        return f"- [{self.id}] {self.date} {self.text}{tags}"


class MemoryStore:
    def __init__(self, root: Path, keep_history: int = 50) -> None:
        self.root = root
        self.sections_dir = root / "sections"
        self.history_dir = root / ".history"
        self.keep_history = keep_history
        self._lock = threading.RLock()
        self.sections_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)
        for s in SECTIONS:
            p = self._path(s)
            if not p.exists():
                p.write_text(f"# {s}\n\n", encoding="utf-8")
        self._rebuild_index()

    # ---------- filer ----------
    def _path(self, section: str) -> Path:
        return self.sections_dir / f"{slug(section)}.md"

    def _section_name(self, section: str) -> str:
        for s in SECTIONS:
            if slug(s) == slug(section):
                return s
        raise KeyError(f"Ukendt hukommelsessektion: {section}")

    def _read(self, section: str) -> list[Entry]:
        out = []
        for line in self._path(section).read_text(encoding="utf-8").splitlines():
            m = _ENTRY_RE.match(line)
            if m:
                tags = [t.strip()[1:] for t in m["tags"].split() if t.strip()]
                out.append(Entry(m["id"], m["date"], m["text"].strip(), section, tags))
        return out

    def _write(self, section: str, entries: list[Entry]) -> None:
        self._snapshot()
        body = f"# {section}\n\n" + "\n".join(e.to_line() for e in entries) + ("\n" if entries else "")
        tmp = self._path(section).with_suffix(".tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(self._path(section))  # atomisk
        self._rebuild_index()

    def _snapshot(self) -> None:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dest = self.history_dir / stamp
        shutil.copytree(self.sections_dir, dest)
        snaps = sorted(self.history_dir.iterdir())
        for old in snaps[: max(0, len(snaps) - self.keep_history)]:
            shutil.rmtree(old, ignore_errors=True)

    def _rebuild_index(self) -> None:
        lines = ["# JARVIS_MEMORY", "",
                 "Central oversigt over Jarvis' hukommelse. Redigér gerne sektionsfilerne direkte.", ""]
        for s in SECTIONS:
            entries = self._read(s)
            lines.append(f"## {s} ({len(entries)})")
            lines.append(f"Fil: `sections/{slug(s)}.md`")
            for e in entries[-5:]:
                lines.append(e.to_line())
            lines.append("")
        (self.root / "JARVIS_MEMORY.md").write_text("\n".join(lines), encoding="utf-8")

    # ---------- offentlig API ----------
    def all(self) -> list[Entry]:
        with self._lock:
            return [e for s in SECTIONS for e in self._read(s)]

    def remember(self, text: str, section: str = "Historical Memory", tags: list[str] | None = None) -> Entry:
        text = " ".join(text.split())
        if not text:
            raise ValueError("Tom hukommelse.")
        with self._lock:
            section = self._section_name(section)
            entries = self._read(section)
            norm = text.lower()
            for e in entries:  # undgå dubletter / hukommelsesrod
                if e.text.lower() == norm:
                    return e
            e = Entry(secrets.token_hex(4), dt.date.today().isoformat(), text, section,
                      [re.sub(r"\s+", "-", t) for t in (tags or [])])
            entries.append(e)
            self._write(section, entries)
            return e

    def update(self, entry_id: str, text: str) -> Entry:
        with self._lock:
            for s in SECTIONS:
                entries = self._read(s)
                for e in entries:
                    if e.id == entry_id:
                        e.text = " ".join(text.split())
                        self._write(s, entries)
                        return e
        raise KeyError(entry_id)

    def forget(self, entry_id: str) -> bool:
        with self._lock:
            for s in SECTIONS:
                entries = self._read(s)
                kept = [e for e in entries if e.id != entry_id]
                if len(kept) != len(entries):
                    self._write(s, kept)
                    return True
        return False

    def search(self, query: str, k: int = 8, min_score: float = 0.01) -> list[tuple[float, Entry]]:
        docs = self.all()
        if not docs:
            return []
        q = tokens(query)
        if not q:
            return []
        doc_toks = [tokens(e.text + " " + " ".join(e.tags) + " " + e.section) for e in docs]
        n = len(docs)
        avgdl = sum(len(t) for t in doc_toks) / n or 1
        df = Counter(t for toks in doc_toks for t in set(toks))
        scored = []
        for e, toks in zip(docs, doc_toks):
            tf = Counter(toks)
            s = 0.0
            for term in q:
                # prefiks-match giver delvis score (dansk bøjning: "kaffe" ~ "kaffen")
                f = tf.get(term, 0) or 0.5 * sum(c for t, c in tf.items() if t.startswith(term[:5]) and len(term) >= 4)
                if not f:
                    continue
                idf = math.log(1 + (n - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
                s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(toks) / avgdl))
            if s > min_score:
                scored.append((s, e))
        scored.sort(key=lambda x: -x[0])
        return scored[:k]

    def context_for(self, query: str, k: int = 8) -> str:
        """Kompakt kontekst til modellen: altid brugerprofil/præferencer + relevante søgetræf."""
        with self._lock:
            core = self._read("User Profile")[-5:] + self._read("Preferences")[-5:]
        hits = [e for _, e in self.search(query, k)]
        seen, lines = set(), []
        for e in core + hits:
            if e.id not in seen:
                seen.add(e.id)
                lines.append(f"[{e.section}] {e.text}")
        return "\n".join(lines)

    def log_conversation(self, who: str, text: str, device: str = "") -> None:
        """Episodisk log: én Markdown-fil pr. dag i conversations/. Indgår ikke i prompten."""
        d = self.root / "conversations"
        d.mkdir(exist_ok=True)
        now = dt.datetime.now()
        f = d / f"{now:%Y-%m-%d}.md"
        head = "" if f.exists() else f"# Samtaler {now:%Y-%m-%d}\n\n"
        with self._lock, f.open("a", encoding="utf-8") as fh:
            fh.write(f"{head}**{now:%H:%M} {who}**{f' ({device})' if device else ''}: {text.strip()}\n\n")

    def history(self) -> list[str]:
        return sorted(p.name for p in self.history_dir.iterdir())

    def restore(self, snapshot: str) -> None:
        src = self.history_dir / snapshot
        if not src.is_dir():
            raise KeyError(snapshot)
        with self._lock:
            self._snapshot()
            for f in src.iterdir():
                shutil.copy2(f, self.sections_dir / f.name)
            self._rebuild_index()
