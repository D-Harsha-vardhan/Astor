"""HTTP fetching with SSRF protection.

Astor blocks private/internal addresses by default. An agent that can
open arbitrary URLs must never be pointed at internal services. Local
development servers can be allowed explicitly per session.
"""
from __future__ import annotations

import ipaddress
import socket
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

USER_AGENT = "Astor/1.0 (the browser that works for AI agents, not against them)"


def _is_private_host(host: str) -> bool:
    """True if host resolves to a private/loopback/link-local address."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = info[4][0]
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
            return True
    return False


def assert_url_allowed(url: str, allow_private: bool = False) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Only http/https URLs are allowed, got scheme={parsed.scheme!r}")
    if not parsed.hostname:
        raise ValueError(f"URL has no host: {url}")
    if not allow_private and _is_private_host(parsed.hostname):
        raise ValueError(
            f"Blocked private/internal address for host {parsed.hostname!r}. "
            "Pass allow_private=True only for local development."
        )
    return url


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    html: str
    elapsed_ms: float
    headers: dict = field(default_factory=dict)


def fetch(url: str, *, timeout: float = 15.0, allow_private: bool = False,
          client: httpx.Client | None = None) -> FetchResult:
    assert_url_allowed(url, allow_private=allow_private)
    own_client = client is None
    client = client or httpx.Client(
        follow_redirects=True, timeout=timeout,
        headers={"User-Agent": USER_AGENT},
    )
    try:
        start = time.perf_counter()
        resp = client.get(url)
        elapsed = (time.perf_counter() - start) * 1000
        return FetchResult(
            url=url,
            final_url=str(resp.url),
            status=resp.status_code,
            content_type=resp.headers.get("content-type", ""),
            html=resp.text,
            elapsed_ms=elapsed,
            headers=dict(resp.headers),
        )
    finally:
        if own_client:
            client.close()
