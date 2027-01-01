"""Astor server: serves the browser UI + live agent API.

Run locally:  python examples/demo_server.py
Then open:    http://127.0.0.1:8772

Works on Windows / macOS / Linux. Set PORT env var to change the port.
Set ASTOR_ALLOW_PRIVATE=1 to allow fetching local/private addresses (dev only).

API:
  GET    /api/fetch?url=...           -> one-shot fetch + snapshot
  GET    /api/agents                  -> list agents (with tabs, feed, stats)
  POST   /api/agents {task, name?}    -> start an agent, returns it
  GET    /api/agents/<id>             -> one agent
  POST   /api/agents/<id>/status {status}  -> pause | running | stopped
  DELETE /api/agents/<id>             -> remove agent
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from astor.agent import AgentManager  # noqa: E402
from astor.fetch import fetch  # noqa: E402
from astor.search import search as web_search  # noqa: E402
from astor.snapshot import snapshot_from_html  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CANDIDATES = [REPO / "astor-browser-home.html", HERE / "astor-browser-home.html", Path.cwd() / "astor-browser-home.html"]
PAGE = next((c for c in CANDIDATES if c.exists()), CANDIDATES[0])
PORT = int(os.environ.get("PORT", "8772"))
HOST = os.environ.get("HOST", "127.0.0.1")
ALLOW_PRIVATE = os.environ.get("ASTOR_ALLOW_PRIVATE", "") in ("1", "true", "True")

MANAGER = AgentManager(allow_private=ALLOW_PRIVATE)


def _seed_demo_agents():
    """Give a fresh server something real to show on first open."""
    if MANAGER.list():
        return
    MANAGER.start("Compare pricing on https://example.com and https://www.wikipedia.org — report the cheapest plans and any prices found")
    MANAGER.start("Research https://example.com and summarise what this page is for")
    MANAGER.start('Find "browser" mentions on https://news.ycombinator.com')


class Handler(BaseHTTPRequestHandler):
    # -- helpers ------------------------------------------------------
    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode() or "{}")
        except Exception:
            return {}

    # -- routes -------------------------------------------------------
    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/api/fetch":
            url = parse_qs(parsed.query).get("url", [""])[0]
            try:
                result = fetch(url, allow_private=ALLOW_PRIVATE)
                snap = snapshot_from_html(result.html, result.final_url)
                payload = snap.to_dict()
                payload.update(status=result.status, elapsed_ms=result.elapsed_ms, final_url=result.final_url)
                self._json(payload)
            except Exception as exc:  # noqa: BLE001
                self._json({"error": str(exc)}, status=502)
            return

        if path == "/api/agents":
            self._json({"agents": [a.to_dict() for a in MANAGER.list()]})
            return

        if path == "/api/search":
            q = parse_qs(parsed.query).get("q", [""])[0]
            if not q.strip():
                self._json({"error": "q is required"}, status=400)
                return
            try:
                results = web_search(q, limit=10, allow_private=ALLOW_PRIVATE)
                self._json({"query": q, "results": [r.to_dict() for r in results]})
            except Exception as exc:  # noqa: BLE001
                self._json({"error": str(exc), "results": []}, status=502)
            return

        if path.startswith("/api/agents/"):
            agent_id = path.split("/", 3)[-1]
            agent = MANAGER.get(agent_id)
            if agent is None:
                self._json({"error": "agent not found"}, status=404)
            else:
                self._json(agent.to_dict())
            return

        body = PAGE.read_bytes() if PAGE.exists() else b"Astor page missing. Keep astor-browser-home.html next to this script."
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/api/agents":
            data = self._body_json()
            task = (data.get("task") or "").strip()
            if not task:
                self._json({"error": "task is required"}, status=400)
                return
            agent = MANAGER.start(task, name=(data.get("name") or None))
            self._json(agent.to_dict(), status=201)
            return

        if path.startswith("/api/agents/") and path.endswith("/status"):
            parts = path.split("/")  # ['', 'api', 'agents', '<id>', 'status']
            agent_id = parts[3] if len(parts) > 3 else ""
            data = self._body_json()
            status = (data.get("status") or "").strip()
            if status not in ("paused", "running", "stopped"):
                self._json({"error": "status must be paused, running or stopped"}, status=400)
                return
            agent = MANAGER.set_status(agent_id, status)
            if agent is None:
                self._json({"error": "agent not found"}, status=404)
            else:
                self._json(agent.to_dict())
            return

        self._json({"error": "not found"}, status=404)

    def do_DELETE(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path.startswith("/api/agents/"):
            agent_id = path.split("/", 3)[-1]
            if MANAGER.remove(agent_id):
                self._json({"deleted": agent_id})
            else:
                self._json({"error": "agent not found"}, status=404)
            return
        self._json({"error": "not found"}, status=404)

    def log_message(self, *args):  # quiet
        pass


if __name__ == "__main__":
    _seed_demo_agents()
    print(f"Astor running at http://{HOST}:{PORT}  (Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
