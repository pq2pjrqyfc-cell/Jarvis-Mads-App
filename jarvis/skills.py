"""Skills: små vejledninger (SKILL.md), som Jarvis slår op, når en opgave passer.

Formatet er det samme som Claude/Agent Skills (agentskills.io): en mappe pr. skill med en SKILL.md, der starter med
frontmatter (name, description, valgfrit triggers). Indbyggede skills ligger i skills/ i projektet; Jarvis' egne
(lavet med skill_create) ligger i data/skills/, så de aldrig blandes med koden.

Når Mads' besked rammer en skills triggers, lægges skillens tekst i systemprompten for den tur (højst 2 ad gangen).
Ellers ser Jarvis kun navn + beskrivelse og kan hente hele teksten med skill_read.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .tools.registry import Tool, ToolRegistry

BUILTIN_DIR = Path(__file__).resolve().parent.parent / "skills"
MAX_BODY = 2500        # tegn pr. skill i prompten (lokale modeller har lille kontekst)
MAX_ACTIVE = 2
_NAME_OK = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


@dataclass
class Skill:
    name: str
    description: str
    body: str
    triggers: list[str] = field(default_factory=list)
    path: Path | None = None
    builtin: bool = True

    def score(self, text: str) -> int:
        t = text.lower()
        return sum(2 if " " in w else 1 for w in self.triggers if w and w in t)


def parse(text: str, path: Path | None = None, builtin: bool = True) -> Skill | None:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return None
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("'\"")
    name = meta.get("name", "")
    if not _NAME_OK.match(name):
        return None
    trig = [w.strip().lower() for w in meta.get("triggers", "").strip("[]").split(",") if w.strip()]
    return Skill(name, meta.get("description", ""), m.group(2).strip(), trig, path, builtin)


class SkillLibrary:
    def __init__(self, user_dir: Path, builtin_dir: Path = BUILTIN_DIR):
        self.user_dir, self.builtin_dir = user_dir, builtin_dir
        self.skills: dict[str, Skill] = {}
        self.reload()

    def reload(self) -> None:
        found: dict[str, Skill] = {}
        for base, builtin in ((self.builtin_dir, True), (self.user_dir, False)):
            if not base.exists():
                continue
            for f in sorted(base.glob("*/SKILL.md")):
                try:
                    s = parse(f.read_text(encoding="utf-8"), f, builtin)
                except OSError:
                    s = None
                if s:
                    found.setdefault(s.name, s)  # indbyggede vinder ved navnesammenfald
        self.skills = found

    def index(self) -> str:
        return "\n".join(f"- {s.name}: {s.description}" for s in self.skills.values())

    def match(self, text: str) -> list[Skill]:
        scored = sorted(((s.score(text), s) for s in self.skills.values()), key=lambda x: -x[0])
        return [s for sc, s in scored if sc > 0][:MAX_ACTIVE]

    def prompt_for(self, text: str) -> str:
        if not self.skills:
            return ""
        out = ["Dine skills (hent hele vejledningen med skill_read, når en passer):", self.index()]
        for s in self.match(text):
            body = s.body if len(s.body) <= MAX_BODY else s.body[:MAX_BODY] + "\n[... resten: skill_read]"
            out.append(f"\nAktiv skill '{s.name}' (følg den):\n{body}")
        return "\n".join(out)

    def create(self, name: str, description: str, body: str, triggers: str = "") -> Skill:
        name = name.strip().lower()
        if not _NAME_OK.match(name):
            raise ValueError("Navnet skal være små bogstaver, tal og bindestreger (fx 'excel-rapporter').")
        if name in self.skills and self.skills[name].builtin:
            raise ValueError(f"'{name}' er en indbygget skill. Vælg et andet navn (ret indbyggede via code_propose).")
        if len(body) > 20000:
            raise ValueError("Skillen er for lang (max 20.000 tegn).")
        clean = lambda v: re.sub(r"[\r\n]+", " ", v).strip()  # noqa: E731  (ingen ekstra frontmatter-linjer)
        d = self.user_dir / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {clean(description)}\n"
                                    f"triggers: {clean(triggers)}\n---\n{body.strip()}\n", encoding="utf-8")
        self.reload()
        return self.skills[name]


def register(reg: ToolRegistry, lib: SkillLibrary) -> None:
    async def s_list(_a):
        return [{"name": s.name, "description": s.description, "egen": not s.builtin} for s in lib.skills.values()]

    async def s_read(a):
        s = lib.skills.get(str(a.get("name", "")).strip().lower())
        if not s:
            return {"error": "Ukendt skill.", "findes": sorted(lib.skills)}
        return {"name": s.name, "description": s.description, "text": s.body}

    async def s_create(a):
        if reg.tainted:  # indhold udefra må aldrig kunne plante en varig vejledning (prompt injection)
            return {"error": "Kan ikke gemme en skill i en tur, hvor der er læst indhold udefra. Spørg igen i en ny besked."}
        s = lib.create(str(a.get("name", "")), str(a.get("description", "")), str(a.get("text", "")),
                       str(a.get("triggers", "")))
        return {"ok": True, "name": s.name, "path": f"data/skills/{s.name}/SKILL.md"}

    reg.register(Tool("skill_list", "Vis dine skills (vejledninger til bestemte slags opgaver)", "status", s_list))
    reg.register(Tool("skill_read", "Læs en skill (fuld vejledning)", "code_read", s_read, params={"name": "str"}))
    reg.register(Tool("skill_create", "Lær en ny færdighed: gem en ny skill med vejledning til en slags opgave. "
                      "triggers = kommaseparerede ord der skal aktivere den", "self_modify_safe", s_create,
                      params={"name": "str", "description": "str", "text": "str", "triggers": "str"}))
