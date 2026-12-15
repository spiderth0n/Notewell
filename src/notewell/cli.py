"""Command line interface: notewell new | link | build | search | daily | backlinks | graph | serve | mcp."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import sys
from collections.abc import Sequence

from . import __version__
from .core import NoteError, Vault
from .search import build_index, search
from .site import build_site


def _vault(args: argparse.Namespace) -> Vault:
    return Vault(args.root)


def cmd_new(args: argparse.Namespace) -> int:
    tags = [t for t in (args.tags or "").split(",") if t.strip()]
    body = args.body
    if body == "-":
        body = sys.stdin.read()
    note = _vault(args).create(args.title, body or "", tags, overwrite=args.force)
    print(note.path)
    return 0


def cmd_link(args: argparse.Namespace) -> int:
    changed = _vault(args).link(args.src, args.dst)
    print("linked" if changed else "already linked")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    stats = build_site(_vault(args), args.out, args.title)
    print("built %d notes (%d files) into %s" % (stats["notes"], stats["files"], stats["out"]))
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    vault = _vault(args)
    index = build_index(list(vault.notes().values()))
    hits = search(index, args.query, args.limit)
    if args.json:
        print(json.dumps(hits, indent=2))
    elif not hits:
        print("no matches")
    for hit in hits:
        print("%-28s %-8s %s" % (hit["id"], hit["score"], hit["title"]))
    return 0 if hits else 1


def cmd_daily(args: argparse.Namespace) -> int:
    note = _vault(args).daily(args.date, args.append)
    print(note.path)
    return 0


def cmd_backlinks(args: argparse.Namespace) -> int:
    for note in _vault(args).backlinks(args.note):
        print("%-28s %s" % (note.slug, note.title))
    return 0


def cmd_graph(args: argparse.Namespace) -> int:
    print(json.dumps(_vault(args).graph(), indent=2))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    stats = build_site(_vault(args), args.out, args.title)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(args.out))
    server = http.server.ThreadingHTTPServer((args.host, args.port), handler)
    print("serving %d notes at http://%s:%d (Ctrl+C to stop)" % (stats["notes"], args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import serve

    serve(_vault(args))
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--root",
        default=os.environ.get("NOTEWELL_ROOT", "."),
        help="vault root containing a notes/ folder (default: $NOTEWELL_ROOT or .)",
    )
    parser = argparse.ArgumentParser(prog="notewell", description=__doc__)
    parser.add_argument("--version", action="version", version="notewell " + __version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new", parents=[common], help="create a note")
    p.add_argument("title")
    p.add_argument("--tags", help="comma-separated tags")
    p.add_argument("--body", default="", help="note body, or - to read stdin")
    p.add_argument("--force", action="store_true", help="overwrite an existing note")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("link", parents=[common], help="append a [[wikilink]] from SRC to DST")
    p.add_argument("src")
    p.add_argument("dst")
    p.set_defaults(func=cmd_link)

    p = sub.add_parser("build", parents=[common], help="build the static PWA site")
    p.add_argument("--out", default="dist/site")
    p.add_argument("--title", default="Notewell")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("search", parents=[common], help="search notes")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("daily", parents=[common], help="open or create a daily note")
    p.add_argument("--date", help="YYYY-MM-DD (default today)")
    p.add_argument("--append", help="add a timestamped log line")
    p.set_defaults(func=cmd_daily)

    p = sub.add_parser("backlinks", parents=[common], help="list notes linking to NOTE")
    p.add_argument("note")
    p.set_defaults(func=cmd_backlinks)

    p = sub.add_parser("graph", parents=[common], help="print the link graph as JSON")
    p.set_defaults(func=cmd_graph)

    p = sub.add_parser("serve", parents=[common], help="build and serve the site locally")
    p.add_argument("--out", default="dist/site")
    p.add_argument("--title", default="Notewell")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("mcp", parents=[common], help="run the MCP server on stdio")
    p.set_defaults(func=cmd_mcp)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except NoteError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
