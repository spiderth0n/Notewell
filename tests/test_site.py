import json
import struct
from pathlib import Path

from notewell.core import Vault
from notewell.icons import make_png
from notewell.site import build_site


def test_build_site(sample_vault: Vault, tmp_path: Path):
    out = tmp_path / "site"
    stats = build_site(sample_vault, out, "My Wiki")
    assert stats["notes"] == len(sample_vault.notes())
    for name in ("index.html", "app.js", "search.js", "style.css", "sw.js",
                 "manifest.webmanifest", "icon-192.png", "icon-512.png", ".nojekyll"):
        assert (out / name).exists(), name
    assert "My Wiki" in (out / "index.html").read_text()
    manifest = json.loads((out / "manifest.webmanifest").read_text())
    assert manifest["display"] == "standalone" and manifest["start_url"] == "./"
    assert any(i["purpose"] == "maskable" for i in manifest["icons"] if "purpose" in i)

    note = json.loads((out / "data" / "notes" / "wikilinks.json").read_text())
    assert note["title"] == "Wikilinks"
    assert {b["slug"] for b in note["backlinks"]} >= {"welcome", "knowledge-graph"}
    assert 'class="wikilink missing"' in note["html"]
    graph = json.loads((out / "data" / "graph.json").read_text())
    assert graph["links"] and graph["nodes"]
    index = json.loads((out / "data" / "search-index.json").read_text())
    assert len(index["docs"]) == stats["notes"]


def test_service_worker_precache(sample_vault: Vault, tmp_path: Path):
    out = tmp_path / "site"
    build_site(sample_vault, out)
    sw = (out / "sw.js").read_text()
    assert "__PRECACHE__" not in sw and "__CACHE_VERSION__" not in sw
    assert '"data/notes/welcome.json"' in sw and '"data/search-index.json"' in sw
    assert '"./"' in sw and '"app.js"' in sw
    first = sw.split("VERSION = ")[1].split(";")[0]
    build_site(sample_vault, out)
    assert (out / "sw.js").read_text().split("VERSION = ")[1].split(";")[0] == first  # deterministic


def test_png_icon_valid():
    png = make_png(64)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    assert (width, height) == (64, 64)
