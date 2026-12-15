"""MCP server (stdio, newline-delimited JSON-RPC 2.0) exposing the vault as tools."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from typing import Any, TextIO

from . import __version__
from .core import Note, NoteError, Vault
from .search import build_index, search

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "create_note",
        "description": "Create a Markdown note. Use [[Title]] in the body to link other notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Note title (becomes the file name)."},
                "body": {"type": "string", "description": "Markdown body."},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "Tags."},
            },
            "required": ["title"],
        },
    },
    {
        "name": "search_notes",
        "description": "Full-text search over titles, tags and bodies; the last term matches by prefix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "description": "Max results.", "default": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_note",
        "description": "Read a note by title or slug, with its tags, links and backlinks.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Title or slug."}},
            "required": ["name"],
        },
    },
    {
        "name": "backlinks",
        "description": "List the notes that link to a note.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Title or slug."}},
            "required": ["name"],
        },
    },
    {
        "name": "daily_note",
        "description": "Open (creating if needed) the daily note; optionally append a log line.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "YYYY-MM-DD, default today."},
                "append": {"type": "string", "description": "Text to add as a timestamped bullet."},
            },
        },
    },
]


def _brief(note: Note) -> dict[str, Any]:
    return {"slug": note.slug, "title": note.title, "path": note.path, "tags": note.tags}


def _require(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise NoteError("missing required string argument: " + key)
    return value


def tool_create_note(vault: Vault, args: dict[str, Any]) -> Any:
    tags = args.get("tags") or []
    if not isinstance(tags, list):
        raise NoteError("tags must be an array of strings")
    note = vault.create(_require(args, "title"), str(args.get("body") or ""), [str(t) for t in tags])
    return _brief(note)


def tool_search_notes(vault: Vault, args: dict[str, Any]) -> Any:
    index = build_index(list(vault.notes().values()))
    limit = int(args.get("limit") or 10)
    return {"results": search(index, _require(args, "query"), limit)}


def tool_get_note(vault: Vault, args: dict[str, Any]) -> Any:
    notes = vault.notes()
    slug = vault.resolve(_require(args, "name"), notes)
    if slug is None:
        raise NoteError("no such note: " + str(args["name"]))
    note = notes[slug]
    back = vault.backlink_map(notes)[slug]
    return {
        **_brief(note),
        "body": note.body,
        "links": vault.outgoing(note, notes),
        "backlinks": back,
    }


def tool_backlinks(vault: Vault, args: dict[str, Any]) -> Any:
    return {"backlinks": [_brief(n) for n in vault.backlinks(_require(args, "name"))]}


def tool_daily_note(vault: Vault, args: dict[str, Any]) -> Any:
    note = vault.daily(args.get("date") or None, args.get("append") or None)
    return {**_brief(note), "body": note.body}


HANDLERS: dict[str, Callable[[Vault, dict[str, Any]], Any]] = {
    "create_note": tool_create_note,
    "search_notes": tool_search_notes,
    "get_note": tool_get_note,
    "backlinks": tool_backlinks,
    "daily_note": tool_daily_note,
}


def _error(rid: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def handle(vault: Vault, message: Any) -> dict[str, Any] | None:
    """Handle one JSON-RPC message; returns the response, or None for notifications."""
    if not isinstance(message, dict) or "method" not in message:
        return _error(None, -32600, "invalid request")
    method = message["method"]
    rid = message.get("id")
    is_notification = "id" not in message
    params = message.get("params") or {}
    if method == "initialize":
        version = params.get("protocolVersion") or PROTOCOL_VERSION
        result: dict[str, Any] = {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "notewell", "version": __version__},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name = params.get("name")
        handler = HANDLERS.get(name) if isinstance(name, str) else None
        if handler is None:
            return _error(rid, -32602, "unknown tool: %s" % name)
        try:
            payload = handler(vault, params.get("arguments") or {})
            result = {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "isError": False,
            }
        except (NoteError, ValueError, TypeError) as exc:
            result = {"content": [{"type": "text", "text": "error: %s" % exc}], "isError": True}
    elif is_notification:
        return None
    else:
        return _error(rid, -32601, "method not found: %s" % method)
    if is_notification:
        return None
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(vault: Vault, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            response = handle(vault, json.loads(line))
        except json.JSONDecodeError:
            response = _error(None, -32700, "parse error")
        if response is not None:
            try:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()
            except BrokenPipeError:  # client went away
                return


def main() -> None:
    serve(Vault(os.environ.get("NOTEWELL_ROOT", ".")))


if __name__ == "__main__":
    main()
