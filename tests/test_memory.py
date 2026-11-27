from jarvis.memory.store import MemoryStore


def test_remember_search_forget_and_index(tmp_path):
    m = MemoryStore(tmp_path)
    e = m.remember("Mads foretrækker kaffe uden mælk", "Preferences", ["kaffe"])
    m.remember("Jarvis-projektet bruger Python og FastAPI", "Projects")
    assert m.remember("mads foretrækker kaffe uden mælk", "Preferences").id == e.id  # ingen dubletter
    hits = m.search("hvordan drikker Mads sin kaffe")
    assert hits and hits[0][1].id == e.id
    assert "kaffe uden mælk" in (tmp_path / "JARVIS_MEMORY.md").read_text(encoding="utf-8")
    assert "kaffe" in m.context_for("noget helt andet")  # præferencer er altid med
    assert m.forget(e.id) and not m.search("kaffe")


def test_versioning_and_restore(tmp_path):
    m = MemoryStore(tmp_path)
    e = m.remember("vigtig beslutning: brug hybrid AI", "Important Decisions")
    m.forget(e.id)
    assert not m.search("hybrid")
    # snapshot taget lige før sletningen indeholder punktet
    m.restore(m.history()[-1])
    assert m.search("hybrid")


def test_manual_edit_of_markdown_is_respected(tmp_path):
    m = MemoryStore(tmp_path)
    p = tmp_path / "sections" / "user-profile.md"
    p.write_text("# User Profile\n\n- [abc12345] 2026-11-27 Mads bor i Danmark #manuel\n", encoding="utf-8")
    assert m.search("Danmark")[0][1].tags == ["manuel"]
