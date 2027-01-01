"""Astor MCP server (stdio) so Claude Desktop / Cursor can drive the browser.

Tools: browser_navigate, browser_snapshot, browser_click, browser_fill,
browser_evaluate, browser_compare_prices. Tools that need a JavaScript
engine say so plainly instead of faking success.
"""
from __future__ import annotations

import json
import sys

from .session import SessionStore

_store = SessionStore()


def _text(payload) -> dict:
    if isinstance(payload, str):
        body = payload
    else:
        body = json.dumps(payload, indent=2, ensure_ascii=False)
    return {"content": [{"type": "text", "text": body}]}


def _error(message: str) -> dict:
    return {"content": [{"type": "text", "text": f"Error: {message}"}], "isError": True}


TOOLS = [
    {
        "name": "browser_navigate",
        "description": "Open a URL in an Astor session and return its snapshot (title, readable text, element refs, prices).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "http/https URL to open"},
                "session_id": {"type": "string", "default": "default"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "browser_snapshot",
        "description": "Return the current page snapshot without re-fetching.",
        "inputSchema": {
            "type": "object",
            "properties": {"session_id": {"type": "string", "default": "default"}},
        },
    },
    {
        "name": "browser_click",
        "description": "Click an element by ref (e.g. e3) from the last snapshot. Works for plain links; JS-driven buttons need the browser-engine backend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string"},
                "session_id": {"type": "string", "default": "default"},
            },
            "required": ["ref"],
        },
    },
    {
        "name": "browser_fill",
        "description": "Fill a form field by ref and submit its form.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string"},
                "value": {"type": "string"},
                "session_id": {"type": "string", "default": "default"},
            },
            "required": ["ref", "value"],
        },
    },
    {
        "name": "browser_evaluate",
        "description": "Run JavaScript on the page. Requires the browser-engine backend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "session_id": {"type": "string", "default": "default"},
            },
            "required": ["script"],
        },
    },
    {
        "name": "browser_compare_prices",
        "description": "Open several competitor pricing pages and return the prices found on each, for comparison.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "session_id": {"type": "string", "default": "default"},
            },
            "required": ["urls"],
        },
    },
]


def call_tool(name: str, arguments: dict) -> dict:
    session_id = arguments.get("session_id", "default")
    session = _store.get(session_id)
    try:
        if name == "browser_navigate":
            snap = session.navigate(arguments["url"])
            data = snap.to_dict()
            if session.current:
                data["status"] = session.current.status
                data["elapsed_ms"] = round(session.current.elapsed_ms, 1)
            return _text(data)

        if name == "browser_snapshot":
            return _text(session.snapshot().to_dict())

        if name == "browser_click":
            snap = session.snapshot()
            ref = arguments["ref"]
            match = next((e for e in snap.elements if e.ref == ref), None)
            if match is None:
                return _error(f"No element with ref {ref!r} in the current snapshot.")
            if match.tag == "a" and match.href:
                new_snap = session.navigate(match.href)
                return _text(new_snap.to_dict())
            return _error(
                f"Element {ref} is <{match.tag}> '{match.text}', not a plain link. "
                "Clicking JS-driven elements needs a browser engine backend."
            )

        if name == "browser_fill":
            return _error(
                "browser_fill is not wired up in this build yet. "
                "It lands with the browser-engine backend."
            )

        if name == "browser_evaluate":
            return _error(
                "browser_evaluate needs a JavaScript engine. "
                "Astor's engine backend is on the roadmap; see docs/ROADMAP.md."
            )

        if name == "browser_compare_prices":
            rows = []
            for url in arguments["urls"]:
                s = _store.get(f"{session_id}:cmp:{url}")
                snap = s.navigate(url)
                rows.append({
                    "url": snap.url, "title": snap.title,
                    "prices_found": snap.prices,
                })
                s.close()
            return _text(rows)

        return _error(f"Unknown tool: {name}")
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))


def handle(message: dict) -> dict | None:
    method = message.get("method", "")
    msg_id = message.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "astor", "version": "0.1.0"},
        }}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params", {})
        return {"jsonrpc": "2.0", "id": msg_id,
                "result": call_tool(params.get("name", ""), params.get("arguments", {}))}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    _store.close_all()


if __name__ == "__main__":
    main()
