import pytest

from notewell.core import NoteError, Vault, parse_frontmatter, slugify


def test_slugify():
    assert slugify("Hello, Wörld!  2026") == "hello-world-2026"
    assert slugify("???") == "note"


def test_frontmatter():
    meta, body = parse_frontmatter("---\ntitle: 'X y'\ntags: [a, b]\n---\nbody\n")
    assert meta == {"title": "X y", "tags": ["a", "b"]}
    assert body == "body\n"
    assert parse_frontmatter("no front matter") == ({}, "no front matter")


def test_parse_tags_titles_links(vault: Vault):
    notes = vault.notes()
    assert set(notes) == {"alpha", "beta", "gamma"}
    alpha = notes["alpha"]
    assert alpha.title == "Alpha"
    assert alpha.tags == ["one", "two", "inline", "notatag"]
    assert "ignored" not in alpha.links  # inside code
    assert alpha.links == ["Beta", "Gamma"]
    assert notes["beta"].title == "Beta"  # from heading
    assert notes["gamma"].title == "Gamma"  # from file name


def test_code_hides_tags_and_links(vault: Vault):
    alpha = vault.get("alpha")
    assert "ignored" not in alpha.links
    assert "inline" in alpha.tags


def test_resolve_and_backlinks(vault: Vault):
    assert vault.resolve("ALPHA") == "alpha"
    assert vault.resolve("the-third") is None
    assert vault.resolve("Gamma") == "gamma"
    assert [n.slug for n in vault.backlinks("alpha")] == ["beta", "gamma"]
    assert [n.slug for n in vault.backlinks("Beta")] == ["alpha"]
    with pytest.raises(NoteError):
        vault.backlinks("nope")


def test_graph(vault: Vault):
    g = vault.graph()
    assert {n["id"] for n in g["nodes"]} == {"alpha", "beta", "gamma"}
    assert {"source": "alpha", "target": "beta"} in g["links"]
    assert g["unresolved"] == []


def test_create_and_duplicate(vault: Vault):
    note = vault.create("My New Note", "Hello [[Alpha]]", ["Idea", "idea", "x"])
    assert note.slug == "my-new-note"
    assert note.tags == ["idea", "x"]
    assert (vault.root / "notes" / "my-new-note.md").exists()
    with pytest.raises(NoteError):
        vault.create("My New Note")
    with pytest.raises(NoteError):
        vault.create("   ")
    assert "my-new-note" in [n.slug for n in vault.backlinks("alpha")]


def test_create_cannot_escape_notes_dir(vault: Vault):
    note = vault.create("../../evil")
    assert (vault.root / note.path).resolve().parent == vault.notes_dir.resolve()


def test_daily(vault: Vault):
    note = vault.daily("2026-12-15", "hello world")
    assert note.slug == "2026-12-15"
    assert "daily" in note.tags
    assert "hello world" in note.body
    again = vault.daily("2026-12-15", "second")
    assert again.body.count("- ") == 2
    with pytest.raises(NoteError):
        vault.daily("15/12/2026")


def test_link(vault: Vault):
    assert vault.link("beta", "gamma") is True
    assert vault.link("beta", "gamma") is False
    assert [n.slug for n in vault.backlinks("gamma")] == ["alpha", "beta"]
    with pytest.raises(NoteError):
        vault.link("beta", "beta")
    with pytest.raises(NoteError):
        vault.link("beta", "missing")


def test_sample_notes(sample_vault: Vault):
    notes = sample_vault.notes()
    assert len(notes) >= 8
    assert "2026-12-15" in notes
    assert {n.slug for n in sample_vault.backlinks("Wikilinks")} >= {"welcome", "knowledge-graph"}
    assert any(u["target"] == "Future idea" for u in sample_vault.graph()["unresolved"])
