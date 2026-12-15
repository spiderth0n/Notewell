import io
import json
import os
import subprocess
import sys
from pathlib import Path

from notewell.cli import main
from notewell.core import Vault
from notewell.mcp_server import TOOLS, handle, serve


def test_cli_new_link_search_build(vault: Vault, capsys, tmp_path: Path):
    root = ["--root", str(vault.root)]
    assert main(["new", "Delta", "--tags", "x,y", "--body", "Delta mentions sailing", *root]) == 0
    assert capsys.readouterr().out.strip() == "notes/delta.md"
    assert main(["new", "Delta", *root]) == 2  # duplicate
    assert main(["link", "delta", "alpha", *root]) == 0
    assert "linked" in capsys.readouterr().out
    assert main(["search", "sailing", *root]) == 0
    assert "delta" in capsys.readouterr().out
    assert main(["search", "zzzzqq", *root]) == 1
    capsys.readouterr()
    assert main(["backlinks", "alpha", *root]) == 0
    assert "delta" in capsys.readouterr().out
    out = tmp_path / "site"
    assert main(["build", "--out", str(out), *root]) == 0
    assert (out / "index.html").exists()
    assert main(["daily", "--date", "2026-01-02", "--append", "hi", *root]) == 0
    assert main(["graph", *root]) == 0


def call(vault: Vault, tool: str, **args):
    resp = handle(vault, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": tool, "arguments": args}})
    assert resp is not None
    result = resp["result"]
    text = result["content"][0]["text"]
    return result["isError"], (text if result["isError"] else json.loads(text))


def test_mcp_tools_list():
    names = [t["name"] for t in TOOLS]
    assert names == ["create_note", "search_notes", "get_note", "backlinks", "daily_note"]
    resp = handle(Vault("."), {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert resp and len(resp["result"]["tools"]) == 5


def test_mcp_tool_calls(vault: Vault):
    err, created = call(vault, "create_note", title="Epsilon", body="links [[Alpha]]", tags=["t"])
    assert not err and created["slug"] == "epsilon"
    err, found = call(vault, "search_notes", query="epsilon")
    assert not err and found["results"][0]["id"] == "epsilon"
    err, note = call(vault, "get_note", name="Alpha")
    assert not err and note["links"] == ["beta", "gamma"] and "epsilon" in note["backlinks"]
    err, back = call(vault, "backlinks", name="alpha")
    assert not err and {b["slug"] for b in back["backlinks"]} == {"beta", "gamma", "epsilon"}
    err, day = call(vault, "daily_note", date="2026-12-15", append="from mcp")
    assert not err and "from mcp" in day["body"]


def test_mcp_errors(vault: Vault):
    err, text = call(vault, "get_note", name="missing")
    assert err and "no such note" in text
    err, text = call(vault, "create_note")
    assert err and "title" in text
    err, text = call(vault, "daily_note", date="nope")
    assert err
    bad = handle(vault, {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "zip"}})
    assert bad and bad["error"]["code"] == -32602
    unknown = handle(vault, {"jsonrpc": "2.0", "id": 9, "method": "nope"})
    assert unknown and unknown["error"]["code"] == -32601
    assert handle(vault, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_serve_loop(vault: Vault):
    stdin = io.StringIO(
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}}\n'
        "not json\n\n"
        '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        '{"jsonrpc":"2.0","id":2,"method":"ping"}\n'
    )
    stdout = io.StringIO()
    serve(vault, stdin, stdout)
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert lines[0]["result"]["serverInfo"]["name"] == "notewell"
    assert lines[0]["result"]["protocolVersion"] == "2025-03-26"
    assert lines[1]["error"]["code"] == -32700
    assert lines[2] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_mcp_subprocess_handshake(vault: Vault):
    msgs = (
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
    )
    env = {**os.environ, "NOTEWELL_ROOT": str(vault.root)}
    proc = subprocess.run([sys.executable, "-m", "notewell.mcp_server"], input=msgs,
                          capture_output=True, text=True, env=env, timeout=30, check=True)
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(replies[1]["result"]["tools"]) == 5
