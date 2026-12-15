# Notewell

**A personal knowledge base and wiki made of plain Markdown notes in a repo.**
Write notes, link them with [[wikilinks]], see backlinks, tag them, keep daily notes, explore the
graph, and publish everything as an installable offline-first web app (PWA) on GitHub Pages.
It also ships an MCP server so AI assistants can read and write your notes.

- Zero runtime dependencies (Python 3.11+ standard library only)
- Responsive PWA: works at 360px wide on phones and on desktop, installable, works offline
- Client-side search from a prebuilt lunr-style JSON index (no search server)
- CLI: `notewell new / link / build / search` (plus `daily`, `backlinks`, `graph`, `serve`, `mcp`)
- MCP tools: `create_note`, `search_notes`, `get_note`, `backlinks`, `daily_note`
- Packageable for Claude Desktop, generic MCP clients, Android and iOS with [Replin](https://github.com/spiderth0n/Replin)

## Quick start

```bash
git clone https://github.com/spiderth0n/Notewell && cd Notewell
make install          # venv + pip install -e ".[dev]"
make test             # pytest (30 tests, offline)
make run              # build the sample notes and serve http://127.0.0.1:8080
make demo             # build, search, backlinks and an MCP handshake
```

Or use the CLI directly (after `pip install -e .`):

```bash
notewell new "Spaced repetition" --tags learning,memory --body "Related to [[Zettelkasten]]"
notewell link "Spaced repetition" "Knowledge graph"   # appends "See also: [[Knowledge graph]]"
notewell daily --append "read a paper"                # notes/daily/<today>.md
notewell search "offline pwa"
notewell backlinks Wikilinks
notewell graph > graph.json
notewell build --out dist/site                         # static PWA
```

Notes live in `notes/*.md` (sub-folders allowed). Use `--root` or `NOTEWELL_ROOT` to point at another vault.

### Note format

```markdown
---
title: Zettelkasten
tags: [method, productivity]
created: 2026-12-05
---
# Zettelkasten
Link with [[Wikilinks]] or [[Wikilinks|custom label]]. Inline #tags work too.
```

Links resolve by title or file name (case-insensitive). Links and tags inside code are ignored.
A link to a note that does not exist is shown as "missing" and listed under `unresolved` in the graph export.

## Desktop and mobile usage

| Where | How |
|-------|-----|
| Desktop browser | `make run`, or open your GitHub Pages URL. Use the install icon in Chrome/Edge to install the app. |
| Android | Open the Pages URL in Chrome, menu, "Install app" / "Add to Home screen". Works offline afterwards. |
| iOS | Open the Pages URL in Safari, Share, "Add to Home Screen". |
| AI assistants | Run the MCP server (below) in Claude Desktop or any MCP client. |
| Native Android/iOS plugin | Package the MCP server with Replin (below). |

The service worker only registers over HTTPS or on localhost, as browsers require.

### Publish with GitHub Pages

The workflow in `.github/workflows/pages.yml` builds the site and deploys it on every push to `main`.
Enable it once in **Settings, Pages, Source: GitHub Actions**. The site uses only relative URLs, so it works under
`https://<user>.github.io/Notewell/`.

## MCP server

```json
{
  "mcpServers": {
    "notewell": {
      "command": "notewell-mcp",
      "env": { "NOTEWELL_ROOT": "/path/to/your/vault" }
    }
  }
}
```

Transport: stdio, newline-delimited JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`, `ping`).

| Tool | Arguments | What it does |
|------|-----------|--------------|
| `create_note` | `title`, `body?`, `tags?` | Create `notes/<slug>.md` (fails if it exists) |
| `search_notes` | `query`, `limit?` | Ranked full-text search |
| `get_note` | `name` | Body, tags, outgoing links and backlinks |
| `backlinks` | `name` | Notes that link to a note |
| `daily_note` | `date?`, `append?` | Open or create a daily note, optionally log a line |

## Replin: package as a desktop or mobile plugin

[Replin](https://github.com/spiderth0n/Replin) converts MCP servers into plugins for Claude Desktop, generic MCP clients, Android and iOS.
A ready manifest is in [`replin/sample-manifest.json`](replin/sample-manifest.json).

```bash
pip install git+https://github.com/spiderth0n/Replin
replin convert replin/sample-manifest.json claude_desktop --out dist/replin
replin convert replin/sample-manifest.json generic_mcp    --out dist/replin
replin convert replin/sample-manifest.json android_shell  --out dist/replin
replin convert replin/sample-manifest.json ios_shell      --out dist/replin
# bundle the Python server into the mobile payload:
replin convert replin/sample-manifest.json android_shell --bundle python --project . --out dist/replin-android
# or let Replin detect the device and clone this repo itself:
replin convert https://github.com/spiderth0n/Notewell --out dist/replin
```

The Android and iOS outputs are host-app starter code (foreground service / app extension plus bridge); a host app must include them.
Check `replin convert --help` for the exact target names in your Replin version.

## Architecture

```
 notes/*.md ──► core.py (front matter, wikilinks, tags, backlinks, graph, daily notes)
                  │
     ┌────────────┼──────────────────────────┬───────────────────┐
     ▼            ▼                          ▼                   ▼
  render.py    search.py                  cli.py            mcp_server.py
  Markdown→    lunr-style JSON index      new/link/build/   stdio JSON-RPC
  safe HTML    (Python ⇄ web/search.js)   search/daily/...  5 tools
     │            │
     └─────► site.py ──► dist/site: index.html, app.js, search.js, sw.js,
                          manifest.webmanifest, icons, data/{notes/*.json,
                          search-index.json, graph.json, notes.json}
```

- **Search index**: `{"docs": [...], "index": {term: [idf, [[doc, weight], ...]]}}`. Title hits weigh 5x, tags 3x, body 1x; all terms must match (AND) and the last term also matches by prefix. `web/search.js` mirrors `search.py` and a test checks both return the same results.
- **Offline**: `sw.js` precaches every file with a content-hashed cache name, so each build refreshes the cache.
- **Graph**: `notewell graph` and `data/graph.json` contain `nodes` (id, title, tags, degree), `links` and `unresolved`.

## Project layout

```
src/notewell/    core, render, search, site, icons, cli, mcp_server, web/ (PWA assets)
notes/           sample notes (including notes/daily/)
replin/          sample-manifest.json for Replin
tests/           pytest suite
.github/workflows/  ci.yml (tests + lint), pages.yml (GitHub Pages deploy)
```

## License and EULA

- [LICENSE](LICENSE): MIT, covers the source code.
- [EULA.md](EULA.md): end user agreement for packaged or hosted builds (for example plugins produced with Replin). It is a template, not legal advice.
