import json
import shutil
import subprocess
from pathlib import Path

import pytest

from notewell.core import Vault
from notewell.search import build_index, search, stem, tokenize

NODE = shutil.which("node")


def test_tokenize_and_stem():
    assert tokenize("The Searching of Notes, indexed!") == ["search", "note", "index"]
    assert stem("class") == "class"
    assert tokenize("Café déjà") == ["cafe", "deja"]


def test_search_ranking_and_prefix(vault: Vault):
    index = build_index(list(vault.notes().values()))
    hits = search(index, "search", 5)
    assert [h["id"] for h in hits] == ["beta"]
    assert search(index, "alph")[0]["id"] == "alpha"  # prefix on last term
    assert {h["id"] for h in search(index, "alpha beta")} == {"alpha", "beta"}
    assert search(index, "alpha zzzz") == []
    assert search(index, "the of") == []
    # title and tag hits outrank body hits
    assert search(index, "one")[0]["id"] == "alpha"


def test_index_is_json_serialisable(sample_vault: Vault):
    index = build_index(list(sample_vault.notes().values()))
    data = json.loads(json.dumps(index))
    assert data["version"] == 1 and len(data["docs"]) == len(sample_vault.notes())
    assert search(data, "offline")[0]["id"] == "offline-pwa"


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_search_matches_python(sample_vault: Vault, tmp_path: Path):
    index = build_index(list(sample_vault.notes().values()))
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index))
    queries = ["offline", "graph links", "wikilink", "zettel", "mcp tools", "caf", "nothingmatches"]
    js = (
        "const s=require(process.argv[1]);const idx=require(process.argv[2]);"
        "console.log(JSON.stringify(JSON.parse(process.argv[3]).map(q=>s.search(idx,q,10))));"
    )
    web = Path(__file__).resolve().parent.parent / "src" / "notewell" / "web" / "search.js"
    out = subprocess.run(
        [NODE, "-e", js, str(web), str(path), json.dumps(queries)],
        capture_output=True, text=True, check=True,
    ).stdout
    for query, js_hits in zip(queries, json.loads(out), strict=True):
        py_hits = search(index, query, 10)
        assert [h["id"] for h in js_hits] == [h["id"] for h in py_hits], query
        for a, b in zip(js_hits, py_hits, strict=True):
            assert abs(a["score"] - b["score"]) < 1e-3
