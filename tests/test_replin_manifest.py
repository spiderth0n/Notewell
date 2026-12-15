import json
from pathlib import Path

from notewell.mcp_server import TOOLS

MANIFEST = Path(__file__).resolve().parent.parent / "replin" / "sample-manifest.json"


def test_manifest_matches_mcp_tools():
    data = json.loads(MANIFEST.read_text())
    assert data["transport"] == "stdio" and data["command"] == "notewell-mcp"
    assert [t["name"] for t in data["tools"]] == [t["name"] for t in TOOLS]
    for tool, spec in zip(data["tools"], TOOLS, strict=True):
        required = {p["name"] for p in tool["parameters"] if p["required"]}
        assert required == set(spec["inputSchema"].get("required", []))
        assert {p["name"] for p in tool["parameters"]} == set(spec["inputSchema"]["properties"])
