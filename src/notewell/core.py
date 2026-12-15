"""Vault model: notes, [[wikilinks]], backlinks, tags, daily notes and the graph."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+)(?:#([^\[\]|]*))?(?:\|([^\[\]]*))?\]\]")
TAG_RE = re.compile(r"(?<![\w&/#])#([A-Za-z][\w/-]*)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.S | re.M)
CODE_SPAN_RE = re.compile(r"`[^`\n]+`")
HEADING_RE = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.M)


class NoteError(Exception):
    """Raised for user-facing vault errors (missing note, duplicate, bad date)."""


def slugify(text: str) -> str:
    """Lowercase, accent-folded, dash-separated identifier used for file names and URLs."""
    folded = unicodedata.normalize("NFKD", text)
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")
    return slug or "note"


def strip_code(text: str) -> str:
    """Remove fenced blocks and inline code so links and tags inside them are ignored."""
    return CODE_SPAN_RE.sub("", FENCE_RE.sub("", text))


def _parse_value(raw: str) -> Any:
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        return [_unquote(p) for p in raw[1:-1].split(",") if p.strip()]
    return _unquote(raw)


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split a tiny YAML subset (key: value, key: [a, b]) from the Markdown body."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    meta: dict[str, Any] = {}
    for line in text[4:end].split("\n"):
        if ":" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition(":")
            meta[key.strip().lower()] = _parse_value(value)
    body = text[end + 4 :].lstrip("\n")
    return meta, body


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    return [p.strip() for p in str(value).split(",") if p.strip()]


def normalize_tag(tag: str) -> str:
    return tag.strip().lstrip("#").lower()


@dataclass
class Note:
    slug: str
    title: str
    path: str  # relative to the vault root, posix style
    body: str
    tags: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    links: list[str] = field(default_factory=list)  # raw wikilink targets, in order
    mtime: float = 0.0

    @property
    def date(self) -> str:
        """Sort key: created/date front matter, else the file modification day."""
        value = self.meta.get("created") or self.meta.get("date")
        if value:
            return str(value)
        return dt.datetime.fromtimestamp(self.mtime, dt.UTC).strftime("%Y-%m-%d")


def parse_note(rel_path: str, text: str, mtime: float = 0.0, slug: str | None = None) -> Note:
    meta, body = parse_frontmatter(text)
    stem = Path(rel_path).stem
    title = str(meta.get("title") or "")
    if not title:
        m = HEADING_RE.search(strip_code(body))
        title = m.group(1) if m else stem.replace("-", " ").replace("_", " ").strip().title()
    clean = strip_code(body)
    tags = [normalize_tag(t) for t in _as_list(meta.get("tags"))]
    tags += [normalize_tag(t) for t in TAG_RE.findall(clean)]
    tags = list(dict.fromkeys(t for t in tags if t))
    links = [m.group(1).strip() for m in WIKILINK_RE.finditer(clean)]
    return Note(
        slug=slug or slugify(stem),
        title=title,
        path=rel_path,
        body=body,
        tags=tags,
        meta=meta,
        links=links,
        mtime=mtime,
    )


class Vault:
    """A folder of Markdown notes (default: <root>/notes)."""

    def __init__(self, root: str | Path = ".", notes_dir: str = "notes") -> None:
        self.root = Path(root).resolve()
        self.notes_dir = self.root / notes_dir

    # -- loading ---------------------------------------------------------
    def notes(self) -> dict[str, Note]:
        found: dict[str, Note] = {}
        if not self.notes_dir.is_dir():
            return found
        for path in sorted(self.notes_dir.rglob("*.md")):
            rel = path.relative_to(self.root).as_posix()
            slug = slugify(path.stem)
            if slug in found:  # same file name in two folders: disambiguate with the path
                slug = slugify(path.relative_to(self.notes_dir).with_suffix("").as_posix())
            text = path.read_text(encoding="utf-8")
            found[slug] = parse_note(rel, text, path.stat().st_mtime, slug)
        return found

    def resolve(self, name: str, notes: dict[str, Note] | None = None) -> str | None:
        """Map a wikilink target, slug or title to a note slug (or None)."""
        notes = notes if notes is not None else self.notes()
        name = name.strip()
        if name.lower().endswith(".md"):
            name = name[:-3]
        slug = slugify(name)
        if slug in notes:
            return slug
        wanted = name.lower()
        for s, n in notes.items():
            if n.title.lower() == wanted:
                return s
        return None

    def get(self, name: str) -> Note:
        notes = self.notes()
        slug = self.resolve(name, notes)
        if slug is None:
            raise NoteError("no such note: " + name)
        return notes[slug]

    # -- relations -------------------------------------------------------
    def outgoing(self, note: Note, notes: dict[str, Note] | None = None) -> list[str]:
        notes = notes if notes is not None else self.notes()
        out = [self.resolve(t, notes) for t in note.links]
        return list(dict.fromkeys(s for s in out if s and s != note.slug))

    def backlink_map(self, notes: dict[str, Note] | None = None) -> dict[str, list[str]]:
        notes = notes if notes is not None else self.notes()
        back: dict[str, list[str]] = {s: [] for s in notes}
        for slug, note in notes.items():
            for target in self.outgoing(note, notes):
                back[target].append(slug)
        return back

    def backlinks(self, name: str) -> list[Note]:
        notes = self.notes()
        slug = self.resolve(name, notes)
        if slug is None:
            raise NoteError("no such note: " + name)
        return [notes[s] for s in self.backlink_map(notes)[slug]]

    def tags(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for slug, note in self.notes().items():
            for tag in note.tags:
                result.setdefault(tag, []).append(slug)
        return dict(sorted(result.items()))

    def graph(self) -> dict[str, Any]:
        notes = self.notes()
        back = self.backlink_map(notes)
        nodes, links = [], []
        unresolved: list[dict[str, str]] = []
        for slug, note in notes.items():
            out = self.outgoing(note, notes)
            nodes.append(
                {
                    "id": slug,
                    "title": note.title,
                    "tags": note.tags,
                    "degree": len(out) + len(back[slug]),
                }
            )
            links += [{"source": slug, "target": t} for t in out]
            for raw in note.links:
                if self.resolve(raw, notes) is None:
                    unresolved.append({"source": slug, "target": raw})
        return {"nodes": nodes, "links": links, "unresolved": unresolved}

    # -- writing ---------------------------------------------------------
    def create(
        self,
        title: str,
        body: str = "",
        tags: list[str] | None = None,
        overwrite: bool = False,
    ) -> Note:
        title = title.strip()
        if not title:
            raise NoteError("title must not be empty")
        slug = slugify(title)
        path = self.notes_dir / (slug + ".md")
        if (path.exists() or slug in self.notes()) and not overwrite:
            raise NoteError("note already exists: " + slug)
        tag_list = list(dict.fromkeys(normalize_tag(t) for t in (tags or []) if normalize_tag(t)))
        head = ["---", "title: " + title.replace("\n", " ")]
        if tag_list:
            head.append("tags: [" + ", ".join(tag_list) + "]")
        head += ["created: " + dt.date.today().isoformat(), "---", ""]
        text = "\n".join(head) + "\n" + (body.strip() + "\n" if body.strip() else "")
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return parse_note(path.relative_to(self.root).as_posix(), text, path.stat().st_mtime)

    def daily(self, date: str | None = None, append: str | None = None) -> Note:
        """Open (creating if needed) the daily note for DATE (YYYY-MM-DD, default today)."""
        try:
            day = dt.date.fromisoformat(date) if date else dt.date.today()
        except ValueError as exc:
            raise NoteError("invalid date, expected YYYY-MM-DD: " + str(date)) from exc
        folder = self.notes_dir / "daily"
        path = folder / (day.isoformat() + ".md")
        if not path.exists():
            folder.mkdir(parents=True, exist_ok=True)
            weekday = day.strftime("%A")
            path.write_text(
                "---\ntitle: " + day.isoformat() + "\ntags: [daily]\ncreated: "
                + day.isoformat() + "\n---\n\n# " + day.isoformat() + " (" + weekday
                + ")\n\n## Log\n\n",
                encoding="utf-8",
            )
        if append and append.strip():
            stamp = dt.datetime.now().strftime("%H:%M")
            with path.open("a", encoding="utf-8") as fh:
                fh.write("- " + stamp + " " + append.strip() + "\n")
        text = path.read_text(encoding="utf-8")
        return parse_note(
            path.relative_to(self.root).as_posix(), text, path.stat().st_mtime, day.isoformat()
        )

    def link(self, src: str, dst: str) -> bool:
        """Append [[dst]] to src unless it already links there. Returns True if changed."""
        notes = self.notes()
        s, d = self.resolve(src, notes), self.resolve(dst, notes)
        if s is None:
            raise NoteError("no such note: " + src)
        if d is None:
            raise NoteError("no such note: " + dst)
        if s == d:
            raise NoteError("a note cannot link to itself")
        note = notes[s]
        if d in self.outgoing(note, notes):
            return False
        path = self.root / note.path
        text = path.read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        text += "\nSee also: [[" + notes[d].title + "]]\n"
        path.write_text(text, encoding="utf-8")
        return True
