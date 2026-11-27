"""v0.4: web, filer, computer, baggrundsopgaver, påmindelser, notifikationer, backup, integrationer, kalender."""
import asyncio
import datetime as dt
import zipfile
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from jarvis.core.notify import Notifier, Settings
from jarvis.core.scheduler import Reminders, Scheduler, make_backup, parse_when
from jarvis.events import EventBus
from jarvis.server.app import create_app
from jarvis.tools.computer import Computer
from jarvis.tools.files import FileTools
from jarvis.tools.mail_calendar import parse_ics
from jarvis.tools.web import Web, _public_host, html_to_text, parse_ddg

DDG = '''<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa&amp;rut=x">Ex <b>A</b></a>
<a class="result__snippet" href="x">Snippet <b>A</b></a>
<a rel="nofollow" class="result__a" href="https://example.org/b">B</a><a class="result__snippet">Snip B</a>'''


# ---------- web ----------
def test_parse_ddg_and_html():
    r = parse_ddg(DDG)
    assert r[0] == {"title": "Ex A", "url": "https://example.com/a", "snippet": "Snippet A"}
    assert r[1]["url"] == "https://example.org/b"
    title, text = html_to_text("<title>Hej</title><script>evil()</script><p>Linje 1</p><p>Linje&nbsp;2</p>")
    assert title == "Hej" and "evil" not in text and "Linje 1" in text


def test_web_blocks_local_addresses():
    assert not _public_host("http://127.0.0.1:8765/api")
    assert not _public_host("http://192.168.1.1/")
    assert not _public_host("http://localhost/")
    assert not _public_host("file:///etc/passwd")


async def test_web_search_and_read_mocked(monkeypatch):
    def handler(req: httpx.Request):
        if "duckduckgo" in req.url.host:
            return httpx.Response(200, text=DDG)
        return httpx.Response(200, text="<title>T</title><p>Indhold</p>", headers={"content-type": "text/html"})
    monkeypatch.setattr("jarvis.tools.web._public_host", lambda u: True)
    w = Web(httpx.MockTransport(handler))
    s = await w.search("test")
    assert len(s["results"]) == 2
    page = await w.read("example.com")
    assert page["title"] == "T" and "Indhold" in page["text"]


# ---------- filer ----------
def test_files_sandbox(tmp_path):
    root = tmp_path / "Documents"
    root.mkdir()
    (root / "noter.txt").write_text("hej", encoding="utf-8")
    prot = tmp_path / "Documents" / "jarvisdata"
    prot.mkdir()
    ft = FileTools([root], protected=[prot])
    assert ft.read("noter.txt")["text"] == "hej"
    assert ft.search("noter")["files"]
    with pytest.raises(PermissionError):
        ft.read(str(tmp_path / "andet.txt"))
    with pytest.raises(PermissionError):
        ft.read(str(prot / "x.txt"))
    with pytest.raises(PermissionError):
        ft.read(str(root / "..") + "/Documents/../andet.txt")
    with pytest.raises(PermissionError):
        ft.write("secrets.env", "x")
    r = ft.write("noter.txt", "ny")
    assert r["backup"] and Path(r["backup"]).read_text(encoding="utf-8") == "hej"
    assert (root / "noter.txt").read_text(encoding="utf-8") == "ny"
    with pytest.raises(PermissionError):
        ft.write("virus.exe", "x")
    (root / "AppData").mkdir()
    with pytest.raises(PermissionError):
        ft.read("AppData/x.txt")


def test_files_root_inside_appdata_still_works(tmp_path):
    root = tmp_path / "AppData" / "Local" / "Temp" / "docs"  # som pytests tmp-mappe på Windows
    root.mkdir(parents=True)
    (root / "a.txt").write_text("ok", encoding="utf-8")
    assert FileTools([root]).read("a.txt")["text"] == "ok"


# ---------- computer ----------
def test_computer_open_whitelist(tmp_path):
    opened = []
    c = Computer(opener=opened.append)
    assert c.open_url("dr.dk")["opened"] == "https://dr.dk"
    assert c.open_app("Notesblok")["ok"] and opened[-1] == "notepad"
    with pytest.raises(ValueError):
        c.open_app("cmd /c del *")
    with pytest.raises(ValueError):
        c.open_url("javascript:alert(1)")
    with pytest.raises(PermissionError):
        c.open_file(tmp_path / "x.bat")
    info = c.system_info()
    assert info["disk"]["total_gb"] > 0 and info["cpu_cores"]


async def test_open_app_needs_approval(jarvis):
    r = await jarvis.assistant.run_tool("open_app", {"name": "notesblok"})
    assert type(r).__name__ == "PendingApproval"
    assert not isinstance(await jarvis.assistant.run_tool("system_info", {}), type(r))


# ---------- påmindelser, notifikationer, briefing, backup ----------
def test_parse_when():
    now = dt.datetime(2026, 11, 27, 17, 0)
    assert parse_when("om 20 minutter", now) == dt.datetime(2026, 11, 27, 17, 20)
    assert parse_when("in 2 hours", now) == dt.datetime(2026, 11, 27, 19, 0)
    assert parse_when("18:30", now) == dt.datetime(2026, 11, 27, 18, 30)
    assert parse_when("kl. 8", now) == dt.datetime(2026, 11, 28, 8, 0)  # forbi i dag -> i morgen
    assert parse_when("i morgen kl 7.15", now) == dt.datetime(2026, 11, 28, 7, 15)
    assert parse_when("2026-12-24 18:00", now) == dt.datetime(2026, 12, 24, 18, 0)
    with pytest.raises(ValueError):
        parse_when("engang", now)


def test_notifier_levels_and_reminders(tmp_path):
    bus, st = EventBus(), Settings(tmp_path)
    q = bus.subscribe()
    n = Notifier(tmp_path, bus, st)
    st.update(status_level="stille")
    assert n.notify("lille ting", "normal") is None
    assert n.notify("vigtigt", "important")
    st.update(status_level="detaljeret")
    assert n.notify("trin 2", "detail")
    assert [i["text"] for i in n.recent()] == ["trin 2", "vigtigt"] and q.qsize() == 2
    with pytest.raises(ValueError):
        st.update(status_level="høj")

    rem = Reminders(tmp_path)
    r = rem.add("om 1 minut", "Ring til mor")
    sch = Scheduler(tmp_path, rem, n, st, briefing=lambda: "Godmorgen")
    sch.tick(dt.datetime.now() + dt.timedelta(minutes=2))
    assert any("Ring til mor" in i["text"] for i in n.recent())
    assert not rem.upcoming() and r["id"]
    st.update(briefing_time="08:00")
    sch.tick(dt.datetime.now().replace(hour=8, minute=5))
    assert any(i["text"] == "Godmorgen" for i in n.recent())
    before = len(n.recent(100))
    sch.tick(dt.datetime.now().replace(hour=8, minute=6))  # kun én briefing om dagen
    assert len(n.recent(100)) == before
    assert list((tmp_path / "backups").glob("*.zip"))


def test_backup_contents_and_rotation(tmp_path):
    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / "x.md").write_text("m", encoding="utf-8")
    (tmp_path / "jarvis.log").write_text("log", encoding="utf-8")
    p = make_backup(tmp_path)
    names = zipfile.ZipFile(p).namelist()
    assert "memory/x.md" in names and "jarvis.log" not in names
    for i in range(3):
        (tmp_path / "backups" / f"jarvis-2020-01-0{i+1}-0000.zip").write_bytes(b"x")
    make_backup(tmp_path, keep=2)
    assert len(list((tmp_path / "backups").glob("*.zip"))) == 2


# ---------- baggrundsopgaver ----------
async def test_background_task_runs_and_checkpoints(jarvis, providers):
    for p in providers.values():
        if hasattr(p, "script"):
            p.script = ['<tool>{"name": "current_time", "args": {}}</tool>', "Rapport: klokken er tjekket."]
    t = jarvis.tasks.start("Tjek klokken")
    for _ in range(50):
        await asyncio.sleep(0.01)
        if jarvis.tasks.tasks[t["id"]]["status"] == "done":
            break
    done = jarvis.tasks.tasks[t["id"]]
    assert done["status"] == "done" and done["result"].startswith("Rapport")
    assert done["steps"][0]["tool"] == "current_time"
    assert any("Færdig" in n["text"] for n in jarvis.notifier.recent())


async def test_background_task_pauses_for_approval_and_resumes(jarvis, providers):
    for p in providers.values():
        if hasattr(p, "script"):
            p.script = ['<tool>{"name": "open_app", "args": {"name": "notesblok"}}</tool>', "Åbnede notesblok."]
    opened = []
    from jarvis.tools import computer
    t = jarvis.tasks.start("Åbn notesblok")
    for _ in range(50):
        await asyncio.sleep(0.01)
        if jarvis.tasks.tasks[t["id"]]["status"] == "waiting_approval":
            break
    task = jarvis.tasks.tasks[t["id"]]
    assert task["status"] == "waiting_approval"
    monkey = computer.Computer(opener=opened.append)
    jarvis.assistant.tools.get("open_app").handler = lambda a: asyncio.sleep(0, result=monkey.open_app(a["name"]))
    await jarvis.assistant.resolve_approval(task["awaiting"], True)
    for _ in range(50):
        await asyncio.sleep(0.01)
        if task["status"] == "done":
            break
    assert task["status"] == "done" and opened == ["notepad"]


def test_interrupted_task_marked_on_restart(tmp_path, providers):
    from jarvis.core.factory import build
    from tests.conftest import make_cfg
    j = build(make_cfg(tmp_path), providers)
    j.tasks.tasks["abc"] = {"id": "abc", "goal": "x", "status": "running", "created": 1, "updated": 1,
                            "steps": [], "result": None, "model": None, "awaiting": None, "messages": []}
    j.tasks._save()
    j2 = build(make_cfg(tmp_path), providers)
    assert j2.tasks.tasks["abc"]["status"] == "interrupted"


# ---------- API ----------
def test_v04_api(jarvis):
    c = TestClient(create_app(jarvis))
    h = {"Authorization": f"Bearer {jarvis.token}"}
    assert c.post("/api/reminders", json={"when": "om 5 minutter", "text": "Te"}, headers=h).status_code == 200
    assert c.get("/api/reminders", headers=h).json()[0]["text"] == "Te"
    assert c.post("/api/reminders", json={"when": "aldrig", "text": "x"}, headers=h).status_code == 400
    assert c.post("/api/settings", json={"status_level": "stille"}, headers=h).json()["status_level"] == "stille"
    assert c.post("/api/settings", json={"status_level": "høj"}, headers=h).status_code == 400
    assert c.post("/api/backups", headers=h).json()["ok"]
    integ = {i["name"]: i for i in c.get("/api/integrations", headers=h).json()}
    assert {"web", "files", "computer", "hue"} <= set(integ)
    c.post("/api/security/integration", json={"name": "web", "enabled": False}, headers=h)
    assert "web" in jarvis.assistant.policy.disabled_integrations
    c.post("/api/security/pin", json={"new_pin": "1234"}, headers=h)
    assert c.post("/api/security/integration", json={"name": "web", "enabled": True, "pin": "0000"}, headers=h).status_code == 403
    assert c.post("/api/security/integration", json={"name": "web", "enabled": True, "pin": "1234"}, headers=h).status_code == 200
    assert c.get("/api/notifications", headers=h).json()["unread"] >= 0
    assert c.get("/api/tasks").status_code == 401


# ---------- kalender ----------
def test_parse_ics_with_recurrence():
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "BEGIN:VEVENT", "SUMMARY:Tandlæge", "DTSTART:20261128T090000", "DTEND:20261128T093000",
        "END:VEVENT", "BEGIN:VEVENT", "SUMMARY:Fodbold", "DTSTART;TZID=Europe/Copenhagen:20261103T180000",
        "DTEND;TZID=Europe/Copenhagen:20261103T193000", "RRULE:FREQ=WEEKLY;BYDAY=TU", "END:VEVENT",
        "BEGIN:VEVENT", "SUMMARY:Gammelt", "DTSTART:20200101T100000", "END:VEVENT", "END:VCALENDAR"])
    ev = parse_ics(ics, dt.datetime(2026, 11, 27), dt.datetime(2026, 12, 6))
    titles = [e["title"] for e in ev]
    assert titles == ["Tandlæge", "Fodbold"] and ev[1]["start"].startswith("Tue 01-12 18:00")
