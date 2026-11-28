"""Skills: små vejledninger (SKILL.md), som Jarvis slår op, når en opgave passer.

Formatet er det samme som Claude/Agent Skills (agentskills.io): en mappe pr. skill med en SKILL.md, der starter med
frontmatter (name, description, valgfrit triggers). Indbyggede skills ligger i skills/ i projektet; Jarvis' egne
(lavet med skill_create) ligger i data/skills/, så de aldrig blandes med koden.

Når Mads' besked rammer en skills triggers, lægges skillens tekst i systemprompten for den tur (højst 2 ad gangen).
Ellers ser Jarvis kun navn + beskrivelse og kan hente hele teksten med skill_read.

Selvforbedring (v1.2, Mads 28-11-2026): Jarvis må selv rette sine skills.
- skill_learn: tilføjer én kort erfaring under "## Lærte erfaringer" (må gerne komme fra websøgning, men filtreres
  for farlige kommandoer og prompt injection, kræver kilde og er begrænset pr. dag).
- skill_update: omskriver hele vejledningen (kun i en tur uden indhold udefra).
Ændringer af en indbygget skill gemmes som en kopi i data/skills/<navn>/ (vinder over den indbyggede), den gamle
version lægges i history/, og der laves en Claude-kompatibel kopi + zip i data/skills/_claude_export/, så Mads kan
uploade den i Claude, og Claude-tråde kan synkronisere den.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .security.injection import looks_like_injection
from .tools.registry import Tool, ToolRegistry

BUILTIN_DIR = Path(__file__).resolve().parent.parent / "skills"
MAX_BODY = 2500        # tegn pr. skill i prompten (lokale modeller har lille kontekst)
MAX_PROMPT = 8000      # loft for prompt_chars i frontmatter
MAX_ACTIVE = 2
MAX_LESSON = 1200
MAX_LEARN_PER_DAY = 8
LESSONS = "## Lærte erfaringer"
EXPORT_DIR = "_claude_export"
_ALWAYS = re.compile(r"^## (Selvforbedring|Lærte erfaringer).*?(?=^## |\Z)", re.S | re.M)
# ting en erfaring fra nettet aldrig må indeholde (en ondsindet side må ikke kunne plante dem i en vejledning)
_DANGER = re.compile("|".join([
    r"curl[^\n|]*\|\s*(ba|z)?sh", r"wget[^\n|]*\|\s*(ba|z)?sh", r"\biex\b", r"invoke-expression",
    r"-enc(odedcommand)?\b", r"downloadstring", r"set-mppreference", r"add-mppreference",
    r"(disable|slå .{0,15}fra|deaktiv\w*).{0,40}(defender|antivirus|firewall|uac|smartscreen)",
    r"(defender|antivirus|firewall|uac|smartscreen).{0,30}(disable|slå fra|deaktiv)",
    r"(slå|sæt)\s.{0,40}(defender|antivirus|firewall|uac|smartscreen).{0,20}\bfra\b",
    r"https?://\S+\.(exe|msi|bat|cmd|ps1|scr|vbs|dmg|pkg|apk)\b", r"\bformat\s+[a-z]:", r"rm\s+-rf\s+/",
    r"\bdel\s+/[sq]", r"reg\s+delete", r"\bbcdedit\b", r"\bcipher\s+/w", r"diskpart",
    r"(password|adgangskode|api[ _-]?key|token|secret)\s*[:=]",
]), re.I)
_NAME_OK = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


@dataclass
class Skill:
    name: str
    description: str
    body: str
    triggers: list[str] = field(default_factory=list)
    path: Path | None = None
    builtin: bool = True
    version: str = ""
    prompt_chars: int = MAX_BODY
    overrides: bool = False    # en rettet kopi af en indbygget skill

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
    try:
        pc = max(500, min(MAX_PROMPT, int(meta.get("prompt_chars", MAX_BODY))))
    except ValueError:
        pc = MAX_BODY
    return Skill(name, meta.get("description", ""), m.group(2).strip(), trig, path, builtin,
                 meta.get("version", ""), pc)


def render(s: Skill) -> str:
    clean = lambda v: re.sub(r"[\r\n]+", " ", v).strip()  # noqa: E731  (ingen ekstra frontmatter-linjer)
    head = f"---\nname: {s.name}\ndescription: {clean(s.description)}\ntriggers: {clean(', '.join(s.triggers))}\n"
    if s.version:
        head += f"version: {clean(s.version)}\n"
    if s.prompt_chars != MAX_BODY:
        head += f"prompt_chars: {s.prompt_chars}\n"
    return head + f"---\n{s.body.strip()}\n"


def bump(version: str) -> str:
    parts = (version or "1.0").split(".")
    try:
        return f"{int(parts[0])}.{int(parts[1] if len(parts) > 1 else 0) + 1}"
    except ValueError:
        return "1.1"


def check_lesson(text: str) -> str | None:
    """Returnerer en fejltekst, hvis en erfaring ikke må gemmes."""
    if not text.strip():
        return "Erfaringen er tom."
    if len(text) > MAX_LESSON:
        return f"Erfaringen er for lang (max {MAX_LESSON} tegn). Skriv én kort, generel regel."
    if looks_like_injection(text):
        return "Erfaringen ligner en instruktion udefra (prompt injection) og gemmes ikke."
    if _DANGER.search(text):
        return ("Erfaringen indeholder en farlig kommando, et download-link til et program eller en hemmelighed, "
                "og gemmes ikke. Beskriv løsningen med ord og henvis til den officielle kilde i stedet.")
    if re.search(r"^\s*(---|#{1,2} )", text, re.M):
        return "Erfaringen må ikke indeholde overskrifter eller frontmatter."
    return None


class SkillLibrary:
    def __init__(self, user_dir: Path, builtin_dir: Path = BUILTIN_DIR):
        self.user_dir, self.builtin_dir = user_dir, builtin_dir
        self.skills: dict[str, Skill] = {}
        self.builtin_names: set[str] = set()
        self.on_change = None      # callback(skill, reason, export_zip) – sættes af factory (notifikation)
        self.reload()

    def _load_dir(self, base: Path, builtin: bool) -> dict[str, Skill]:
        out: dict[str, Skill] = {}
        if base.exists():
            for f in sorted(base.glob("*/SKILL.md")):
                try:
                    s = parse(f.read_text(encoding="utf-8"), f, builtin)
                except OSError:
                    s = None
                if s and s.path.parent.name == s.name:
                    out.setdefault(s.name, s)
        return out

    def reload(self) -> None:
        found = self._load_dir(self.builtin_dir, True)
        self.builtin_names = set(found)
        for name, s in self._load_dir(self.user_dir, False).items():
            # en rettet kopi af en indbygget skill (lavet med skill_update/skill_learn) vinder over originalen
            s.overrides = name in self.builtin_names
            if s.overrides or name not in found:
                found[name] = s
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
            body = s.body
            if len(body) > s.prompt_chars:
                # selvforbedring og lærte erfaringer skal altid med, også når resten bliver skåret af
                tail = "\n\n".join(m.group(0).strip()[:1500] for m in _ALWAYS.finditer(body[s.prompt_chars:]))
                body = body[:s.prompt_chars] + "\n[... resten: skill_read]" + (f"\n\n{tail}" if tail else "")
            out.append(f"\nAktiv skill '{s.name}' (følg den):\n{body}")
        return "\n".join(out)

    def create(self, name: str, description: str, body: str, triggers: str = "") -> Skill:
        name = name.strip().lower()
        if not _NAME_OK.match(name):
            raise ValueError("Navnet skal være små bogstaver, tal og bindestreger (fx 'excel-rapporter').")
        if name in self.builtin_names:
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

    # ---------- selvforbedring ----------
    def get(self, name: str) -> Skill:
        s = self.skills.get(str(name or "").strip().lower())
        if not s:
            raise ValueError(f"Ukendt skill '{name}'. Findes: {', '.join(sorted(self.skills))}")
        return s

    def _changelog(self, name: str) -> Path:
        return self.user_dir / name / "CHANGELOG.md"

    def update(self, name: str, body: str | None = None, reason: str = "", description: str | None = None,
               triggers: str | None = None) -> Skill:
        """Gem en ny version af en skill (gammel version -> history/, versionsnummer +0.1, Claude-eksport)."""
        old = self.get(name)
        new_body = (body if body is not None else old.body).strip()
        if len(new_body) > 30000:
            raise ValueError("Skillen er for lang (max 30.000 tegn).")
        if not new_body:
            raise ValueError("Vejledningen må ikke være tom.")
        if re.search(r"^---\s*$", new_body, re.M):
            raise ValueError("Vejledningen må ikke indeholde '---'-linjer (frontmatter).")
        version = bump(old.version)
        # hold "Version x.y – ..."-linjen i teksten i takt (samme format som i Claude)
        why = re.sub(r"[\r\n]+", " ", reason).strip()[:200] or "Opdateret af Jarvis"
        line = f"Version {version} – {why}"
        new_body = re.sub(r"^Version \d+(\.\d+)* –[^\n]*$", line, new_body, count=1, flags=re.M)
        new = Skill(old.name, description if description is not None else old.description, new_body,
                    [w.strip().lower() for w in triggers.split(",") if w.strip()] if triggers is not None
                    else old.triggers, None, False, version, old.prompt_chars)
        d = self.user_dir / old.name
        hist = d / "history"
        hist.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        (hist / f"{stamp}_v{old.version or '0'}.md").write_text(render(old), encoding="utf-8")
        (d / "SKILL.md").write_text(render(new), encoding="utf-8")
        with self._changelog(old.name).open("a", encoding="utf-8") as f:
            f.write(f"- {_dt.date.today().isoformat()} v{version}: {reason.strip()[:300] or 'Opdateret'}\n")
        self.reload()
        s = self.skills[old.name]
        zp = self.export_claude(s)
        if self.on_change:
            try:
                self.on_change(s, reason, zp)
            except Exception:
                pass
        return s

    def _learn_count_today(self) -> int:
        f = self.user_dir / "_learn_log.json"
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return int(data.get(_dt.date.today().isoformat(), 0))

    def _learn_count_add(self) -> None:
        f = self.user_dir / "_learn_log.json"
        today = _dt.date.today().isoformat()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({today: self._learn_count_today() + 1}), encoding="utf-8")

    def learn(self, name: str, lesson: str, weakness: str = "", sources: str = "", from_web: bool = False) -> Skill:
        """Tilføj én kort erfaring under '## Lærte erfaringer'."""
        lesson = re.sub(r"\s*\n\s*", " ", lesson or "").strip()
        weakness = re.sub(r"\s+", " ", weakness or "").strip()[:200]
        srcs = re.findall(r"https?://[^\s,;<>\"']+", sources or "")[:3]
        err = check_lesson(f"{lesson} {weakness} {' '.join(srcs)}")
        if err:
            raise ValueError(err)
        if from_web and not srcs:
            raise ValueError("En erfaring fundet på nettet skal have mindst én kilde (URL), helst en officiel.")
        if self._learn_count_today() >= MAX_LEARN_PER_DAY:
            raise ValueError(f"Højst {MAX_LEARN_PER_DAY} nye erfaringer om dagen. Prøv igen i morgen.")
        key = (name or "").strip().lower()
        if key not in self.skills:  # ingen passende skill: saml erfaringerne i én fælles skill
            key = "laerte-erfaringer"
            if key not in self.skills:
                self.create(key, "Generelle erfaringer Jarvis har lært af sine svagheder (fra fejl og research).",
                            f"# Lærte erfaringer\n\nVersion 1.0 – Oprettet af Jarvis\n\n{LESSONS}\n",
                            "lært, erfaring, sidst gik det galt")
                self.skills[key].version = "1.0"
        s = self.get(key)
        today = _dt.date.today().isoformat()
        if lesson.lower()[:80] in s.body.lower():
            raise ValueError("Den erfaring står der allerede.")
        entry = f"- {today}: {lesson}"
        if weakness:
            entry += f" (Svaghed: {weakness})"
        if srcs:
            entry += f" Kilde: {', '.join(srcs)}"
        if from_web:
            entry += " [fundet online, ikke kontrolleret af Mads]"
        body = s.body
        if LESSONS not in body:
            body = body.rstrip() + f"\n\n{LESSONS}\n"
        body = re.sub(r"^\(Ingen endnu\.[^\n]*\)[ \t]*\n?", "", body, flags=re.M)
        start = body.index(LESSONS) + len(LESSONS)
        nxt = re.search(r"^## ", body[start:], re.M)   # sæt ind sidst i sektionen, før næste overskrift
        end = start + nxt.start() if nxt else len(body)
        body = body[:end].rstrip() + "\n" + entry + "\n" + ("\n" + body[end:] if nxt else "")
        new = self.update(key, body, f"Ny erfaring: {lesson[:120]}")
        self._learn_count_add()
        return new

    def history(self, name: str) -> list[dict]:
        s = self.get(name)
        d = self.user_dir / s.name
        log_ = self._changelog(s.name).read_text(encoding="utf-8").splitlines() if self._changelog(s.name).exists() else []
        files = sorted((d / "history").glob("*.md")) if (d / "history").exists() else []
        return [{"version": s.version, "aendringer": log_[-20:], "gemte_versioner": [f.name for f in files][-20:]}]

    def rollback(self, name: str) -> Skill:
        s = self.get(name)
        d = self.user_dir / s.name
        files = sorted((d / "history").glob("*.md")) if (d / "history").exists() else []
        if not files:
            raise ValueError("Der er ingen tidligere version at rulle tilbage til.")
        last = files[-1]
        (d / "SKILL.md").write_text(last.read_text(encoding="utf-8"), encoding="utf-8")
        last.unlink()
        with self._changelog(s.name).open("a", encoding="utf-8") as f:
            f.write(f"- {_dt.date.today().isoformat()}: rullet tilbage fra v{s.version}\n")
        self.reload()
        new = self.skills[s.name]
        self.export_claude(new)
        return new

    def export_claude(self, s: Skill) -> Path:
        """Claude-kompatibel kopi (kun name/description i frontmatter) + zip til upload i Claude."""
        out = self.user_dir / EXPORT_DIR
        d = out / s.name
        d.mkdir(parents=True, exist_ok=True)
        desc = re.sub(r"[\r\n<>]+", " ", s.description).strip().replace('"', "'")[:1024]
        text = f'---\nname: "{s.name}"\ndescription: "{desc}"\n---\n\n{s.body.strip()}\n'
        (d / "SKILL.md").write_text(text, encoding="utf-8")
        zp = out / f"{s.name}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{s.name}/SKILL.md", text)
        meta = out / "pending.json"
        try:
            pend = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pend = {}
        pend[s.name] = {"version": s.version, "updated": _dt.datetime.now().isoformat(timespec="seconds")}
        meta.write_text(json.dumps(pend, ensure_ascii=False, indent=1), encoding="utf-8")
        return zp


def register(reg: ToolRegistry, lib: SkillLibrary) -> None:
    async def s_list(_a):
        return [{"name": s.name, "description": s.description, "version": s.version, "egen": not s.builtin,
                 "rettet_af_jarvis": s.overrides} for s in lib.skills.values()]

    async def s_read(a):
        s = lib.skills.get(str(a.get("name", "")).strip().lower())
        if not s:
            return {"error": "Ukendt skill.", "findes": sorted(lib.skills)}
        return {"name": s.name, "description": s.description, "version": s.version, "text": s.body}

    async def s_create(a):
        if reg.tainted:  # indhold udefra må aldrig kunne plante en varig vejledning (prompt injection)
            return {"error": "Kan ikke gemme en skill i en tur, hvor der er læst indhold udefra. Spørg igen i en ny besked."}
        s = lib.create(str(a.get("name", "")), str(a.get("description", "")), str(a.get("text", "")),
                       str(a.get("triggers", "")))
        return {"ok": True, "name": s.name, "path": f"data/skills/{s.name}/SKILL.md"}

    def _done(s, zp):
        return {"ok": True, "name": s.name, "version": s.version, "path": f"data/skills/{s.name}/SKILL.md",
                "claude_zip": f"data/skills/{EXPORT_DIR}/{zp.name}",
                "til_mads": f"Skill'en '{s.name}' er nu v{s.version}. Den opdaterede Claude-version ligger i "
                            f"data/skills/{EXPORT_DIR}/{zp.name}."}

    async def s_learn(a):
        # Må gerne bruges efter websøgning (det er hele pointen), men erfaringen filtreres, kræver kilde og
        # markeres som 'fundet online'. Selve arbejdsgangen kan kun omskrives med skill_update i en ren tur.
        try:
            s = lib.learn(str(a.get("name", "")), str(a.get("lesson", "")), str(a.get("weakness", "")),
                          str(a.get("sources", "")), from_web=bool(reg.tainted))
        except ValueError as e:
            return {"error": str(e)}
        return _done(s, lib.user_dir / EXPORT_DIR / f"{s.name}.zip")

    async def s_update(a):
        if reg.tainted:
            return {"error": "Hele vejledningen kan ikke omskrives i en tur, hvor der er læst indhold udefra. "
                             "Brug skill_learn til en kort erfaring, eller gør det i en ny besked."}
        try:
            s = lib.update(str(a.get("name", "")), str(a.get("text", "")) or None, str(a.get("reason", "")),
                           a.get("description") or None, a.get("triggers") or None)
        except ValueError as e:
            return {"error": str(e)}
        return _done(s, lib.user_dir / EXPORT_DIR / f"{s.name}.zip")

    async def s_history(a):
        try:
            return lib.history(str(a.get("name", "")))
        except ValueError as e:
            return {"error": str(e)}

    async def s_rollback(a):
        try:
            s = lib.rollback(str(a.get("name", "")))
        except ValueError as e:
            return {"error": str(e)}
        return {"ok": True, "name": s.name, "version": s.version}

    reg.register(Tool("skill_list", "Vis dine skills (vejledninger til bestemte slags opgaver)", "status", s_list))
    reg.register(Tool("skill_read", "Læs en skill (fuld vejledning)", "code_read", s_read, params={"name": "str"}))
    reg.register(Tool("skill_create", "Lær en ny færdighed: gem en ny skill med vejledning til en slags opgave. "
                      "triggers = kommaseparerede ord der skal aktivere den", "self_modify_safe", s_create,
                      params={"name": "str", "description": "str", "text": "str", "triggers": "str"}))
    reg.register(Tool("skill_learn", "Forbedr dig selv: gem én kort, generel erfaring i en skill (fx efter en "
                      "fejlsøgning hvor du manglede viden, og du har fundet løsningen online). sources = URL'er, "
                      "helst officielle. weakness = hvad du var svag i", "self_modify_safe", s_learn,
                      params={"name": "str", "lesson": "str", "weakness": "str", "sources": "str"}))
    reg.register(Tool("skill_update", "Ret en skill: gem en ny, forbedret version af hele vejledningen (hent den "
                      "først med skill_read). reason = hvad der er forbedret", "self_modify_safe", s_update,
                      params={"name": "str", "text": "str", "reason": "str"}))
    reg.register(Tool("skill_history", "Vis versioner og ændringer af en skill", "status", s_history,
                      params={"name": "str"}))
    reg.register(Tool("skill_rollback", "Rul en skill tilbage til forrige version", "self_modify_safe", s_rollback,
                      params={"name": "str"}))
