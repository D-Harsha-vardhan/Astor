"""Isolated browser sessions: cookies and history never leak between runs.

Every Astor session starts clean. Nothing is shared with other sessions,
so runs are reproducible and logins from one task never appear in another.
"""
from __future__ import annotations

import httpx

from .fetch import FetchResult, assert_url_allowed, fetch as _fetch
from .snapshot import Snapshot, snapshot_from_html


class Session:
    def __init__(self, session_id: str, *, allow_private: bool = False):
        self.session_id = session_id
        self.allow_private = allow_private
        self.client = httpx.Client(
            follow_redirects=True, timeout=15.0,
            headers={"User-Agent": "Astor/1.0 (the browser that works for AI agents, not against them)"},
        )
        self.history: list[str] = []
        self.current: FetchResult | None = None
        self._snapshot: Snapshot | None = None

    def navigate(self, url: str) -> Snapshot:
        assert_url_allowed(url, allow_private=self.allow_private)
        result = _fetch(url, allow_private=self.allow_private, client=self.client)
        self.current = result
        self.history.append(result.final_url)
        self._snapshot = snapshot_from_html(result.html, result.final_url)
        return self._snapshot

    def snapshot(self) -> Snapshot:
        if self._snapshot is None:
            raise RuntimeError("No page loaded yet. Call navigate(url) first.")
        return self._snapshot

    def close(self) -> None:
        self.client.close()


class SessionStore:
    """Holds sessions by id. A new id always starts clean (zero state)."""

    def __init__(self, *, allow_private: bool = False):
        self.allow_private = allow_private
        self._sessions: dict[str, Session] = {}

    def get(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            self._sessions[session_id] = Session(session_id, allow_private=self.allow_private)
        return self._sessions[session_id]

    def close_all(self) -> None:
        for s in self._sessions.values():
            s.close()
        self._sessions.clear()
