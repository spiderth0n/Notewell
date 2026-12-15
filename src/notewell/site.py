"""Static site builder: PWA shell + prebuilt JSON data (notes, search index, graph)."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from .core import Vault
from .icons import SVG, make_png
from .render import render
from .search import build_index

WEB_DIR = Path(__file__).parent / "web"
STATIC_FILES = ["index.html", "app.js", "search.js", "style.css"]


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def build_site(vault: Vault, out: str | Path, title: str = "Notewell") -> dict[str, Any]:
    """Build the site into OUT (wiped first). Returns simple statistics."""
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    notes = vault.notes()
    back = vault.backlink_map(notes)

    def resolver(name: str) -> str | None:
        return vault.resolve(name, notes)

    summaries = []
    for slug, note in notes.items():
        backlinks = [{"slug": s, "title": notes[s].title} for s in back[slug]]
        outgoing = [{"slug": s, "title": notes[s].title} for s in vault.outgoing(note, notes)]
        _write_json(
            out / "data" / "notes" / (slug + ".json"),
            {
                "slug": slug,
                "title": note.title,
                "tags": note.tags,
                "date": note.date,
                "html": render(note.body, resolver),
                "backlinks": backlinks,
                "links": outgoing,
            },
        )
        summaries.append({"slug": slug, "title": note.title, "tags": note.tags, "date": note.date})
    summaries.sort(key=lambda s: (s["date"], s["slug"]), reverse=True)
    _write_json(out / "data" / "notes.json", {"title": title, "notes": summaries})
    _write_json(out / "data" / "search-index.json", build_index(list(notes.values())))
    _write_json(out / "data" / "graph.json", vault.graph())

    for name in STATIC_FILES:
        text = (WEB_DIR / name).read_text(encoding="utf-8").replace("__SITE_TITLE__", title)
        (out / name).write_text(text, encoding="utf-8")
    (out / "icon.svg").write_text(SVG, encoding="utf-8")
    for size in (192, 512):
        (out / ("icon-%d.png" % size)).write_bytes(make_png(size))
    _write_json(
        out / "manifest.webmanifest",
        {
            "name": title,
            "short_name": title[:12],
            "description": "A personal knowledge base of linked Markdown notes.",
            "start_url": "./",
            "scope": "./",
            "display": "standalone",
            "background_color": "#ffffff",
            "theme_color": "#4f46e5",
            "icons": [
                {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
                {
                    "src": "icon-512.png",
                    "sizes": "512x512",
                    "type": "image/png",
                    "purpose": "maskable",
                },
                {"src": "icon.svg", "sizes": "any", "type": "image/svg+xml"},
            ],
        },
    )
    (out / ".nojekyll").write_text("", encoding="utf-8")

    precache = ["./"] + sorted(
        p.relative_to(out).as_posix()
        for p in out.rglob("*")
        if p.is_file() and p.name not in (".nojekyll", "sw.js")
    )
    digest = hashlib.sha1()
    for rel in precache[1:]:
        digest.update(rel.encode() + (out / rel).read_bytes())
    sw = (WEB_DIR / "sw.js").read_text(encoding="utf-8")
    sw = sw.replace("__CACHE_VERSION__", "notewell-" + digest.hexdigest()[:10])
    sw = sw.replace("__PRECACHE__", json.dumps(precache, indent=2))
    (out / "sw.js").write_text(sw, encoding="utf-8")
    return {"notes": len(notes), "files": len(precache) + 1, "out": str(out)}
