"""Offline tests for the Astor MCP server handlers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from astor.mcp_server import TOOLS, handle  # noqa: E402


def test_tools_listed():
    names = {t["name"] for t in TOOLS}
    assert names == {
        "browser_navigate", "browser_snapshot", "browser_click",
        "browser_fill", "browser_evaluate", "browser_compare_prices",
    }


def test_initialize_handshake():
    resp = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert resp["result"]["serverInfo"]["name"] == "astor"


def test_tools_list_method():
    resp = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert len(resp["result"]["tools"]) == 6


def test_evaluate_reports_missing_engine():
    resp = handle({
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "browser_evaluate", "arguments": {"script": "1+1"}},
    })
    text = resp["result"]["content"][0]["text"]
    assert "JavaScript engine" in text
