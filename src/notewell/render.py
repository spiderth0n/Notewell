"""A small, safe Markdown renderer with [[wikilink]] and #tag support (stdlib only)."""

from __future__ import annotations

import html
import re
from collections.abc import Callable

from .core import WIKILINK_RE, slugify

Resolver = Callable[[str], "str | None"]

_CODE_SPAN = re.compile(r"`([^`\n]+)`")
_MD_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_BOLD = [re.compile(r"\*\*(.+?)\*\*"), re.compile(r"(?<!\w)__(.+?)__(?!\w)")]
_ITALIC = [
    re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])"),
    re.compile(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])"),
]
_TAG = re.compile(r"(?<![\w&/#])#([A-Za-z][\w/-]*)")
_PLACEHOLDER = re.compile(r"\x00(\d+)\x00")
_SAFE_URL = re.compile(r"^(https?:|mailto:|#|/|\.|[^:]*$)", re.I)
_LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def inline(text: str, resolve: Resolver | None = None) -> str:
    """Render inline Markdown to HTML. All user text is escaped."""
    stash: list[str] = []

    def hold(markup: str) -> str:
        stash.append(markup)
        return "\x00%d\x00" % (len(stash) - 1)

    text = text.replace("\x00", "")
    text = _CODE_SPAN.sub(lambda m: hold("<code>" + html.escape(m.group(1)) + "</code>"), text)

    def wikilink(m: re.Match[str]) -> str:
        target = m.group(1).strip()
        label = (m.group(3) or target).strip() or target
        slug = resolve(target) if resolve else None
        cls = "wikilink" if slug else "wikilink missing"
        href = "#/note/" + (slug or slugify(target))
        return hold('<a class="%s" href="%s">%s</a>' % (cls, href, html.escape(label)))

    text = WIKILINK_RE.sub(wikilink, text)

    def mdlink(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        if not _SAFE_URL.match(url):
            return m.group(0)
        external = bool(re.match(r"https?:", url, re.I))
        extra = ' target="_blank" rel="noopener noreferrer"' if external else ""
        return hold('<a href="%s"%s>%s</a>' % (html.escape(url), extra, inline(label, resolve)))

    text = _MD_LINK.sub(mdlink, text)
    text = html.escape(text)
    for rx in _BOLD:
        text = rx.sub(r"<strong>\1</strong>", text)
    for rx in _ITALIC:
        text = rx.sub(r"<em>\1</em>", text)
    text = _TAG.sub(
        lambda m: '<a class="tag" href="#/tag/%s">#%s</a>' % (m.group(1).lower(), m.group(1)), text
    )
    while _PLACEHOLDER.search(text):
        text = _PLACEHOLDER.sub(lambda m: stash[int(m.group(1))], text)
    return text


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def render(markdown: str, resolve: Resolver | None = None) -> str:
    """Render a Markdown document body to an HTML fragment."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            out.append("<p>" + inline("\n".join(para), resolve) + "</p>")
            para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        fence = re.match(r"^\s*(```|~~~)\s*([\w+-]*)", line)
        if fence:
            flush()
            marker, lang = fence.group(1), fence.group(2)
            i += 1
            code: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith(marker):
                code.append(lines[i])
                i += 1
            i += 1
            cls = ' class="language-%s"' % html.escape(lang) if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, html.escape("\n".join(code))))
            continue
        if not line.strip():
            flush()
            i += 1
            continue
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            body = heading.group(2)
            out.append(
                '<h%d id="%s">%s</h%d>' % (level, slugify(body), inline(body, resolve), level)
            )
            i += 1
            continue
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", line):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if line.lstrip().startswith(">"):
            flush()
            quote: list[str] = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append("<blockquote>" + render("\n".join(quote), resolve) + "</blockquote>")
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush()
            head = _cells(line)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            table = "<table><thead><tr>"
            table += "".join("<th>" + inline(c, resolve) + "</th>" for c in head)
            table += "</tr></thead><tbody>"
            for row in rows:
                table += "<tr>" + "".join("<td>" + inline(c, resolve) + "</td>" for c in row)
                table += "</tr>"
            out.append(table + "</tbody></table>")
            continue
        item = _LIST_ITEM.match(line)
        if item:
            flush()
            ordered = item.group(2)[0].isdigit()
            tag = "ol" if ordered else "ul"
            items: list[str] = []
            while i < len(lines):
                m = _LIST_ITEM.match(lines[i])
                if not m or m.group(2)[0].isdigit() != ordered:
                    break
                text = m.group(3)
                box = re.match(r"^\[( |x|X)\]\s+(.*)$", text)
                prefix = ""
                if box:
                    checked = " checked" if box.group(1) != " " else ""
                    prefix = '<input type="checkbox" disabled%s> ' % checked
                    text = box.group(2)
                cls = ' class="indent"' if len(m.group(1).replace("\t", "  ")) >= 2 else ""
                items.append("<li%s>%s%s</li>" % (cls, prefix, inline(text, resolve)))
                i += 1
            out.append("<%s>%s</%s>" % (tag, "".join(items), tag))
            continue
        para.append(line.strip())
        i += 1
    flush()
    return "\n".join(out)
