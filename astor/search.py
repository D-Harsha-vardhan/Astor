"""Web search for Astor (no API key needed).

Uses DuckDuckGo's lightweight HTML endpoint, which returns plain
result links that Astor can fetch and snapshot like any other page.
This is what lets an agent answer a task that contains no URL:
it searches the web itself instead of giving up.
"""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass

from .fetch import fetch

SEARCH_BASE = "https://html.duckduckgo.com/html/?q="
BING_BASE = "https://www.bing.com/search?q="


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    source: str = ""

    def to_dict(self) -> dict:
        return {"title": self.title, "url": self.url, "snippet": self.snippet, "source": self.source}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _decode_redirect(href: str) -> str:
    """DuckDuckGo wraps result links in /l/?uddg=... — unwrap them."""
    if "uddg=" in href:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        vals = qs.get("uddg")
        if vals:
            return urllib.parse.unquote(vals[0])
    if href.startswith("//"):
        href = "https:" + href
    # Bing wraps result links in /ck/a?...&u=a1<base64url> — unwrap to the real URL.
    if "/ck/a" in href:
        import base64
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        vals = qs.get("u") or []
        if vals and vals[0].startswith("a1"):
            b64 = vals[0][2:].replace("-", "+").replace("_", "/")
            b64 += "=" * (-len(b64) % 4)
            try:
                decoded = base64.b64decode(b64).decode("utf-8", "ignore")
                if decoded.startswith("http"):
                    return decoded
            except Exception:
                pass
    return href


def parse_results(html: str, limit: int = 8) -> list[SearchResult]:
    results: list[SearchResult] = []
    # Each result: <a class="result__a" href="...">Title</a> ... <a class="result__snippet" ...>text</a>
    anchors = list(re.finditer(
        r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
        html, re.S,
    ))
    snippets = list(re.finditer(
        r'<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
        html, re.S,
    ))
    for i, m in enumerate(anchors[:limit]):
        href = _decode_redirect(m.group(1).replace("&amp;", "&"))
        title = _clean(re.sub(r"<[^>]+>", "", m.group(2)))
        snippet = ""
        if i < len(snippets):
            snippet = _clean(re.sub(r"<[^>]+>", "", snippets[i].group(1)))
        if href.startswith("http") and title:
            results.append(SearchResult(title=title, url=href, snippet=snippet, source="DuckDuckGo"))
    return results


def parse_bing(html: str, limit: int = 8) -> list[SearchResult]:
    results: list[SearchResult] = []
    blocks = re.split(r'<li class="b_algo"[^>]*>', html)[1:]
    for block in blocks:
        if len(results) >= limit:
            break
        m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        href = _decode_redirect(m.group(1).replace("&amp;", "&"))
        title = _clean(re.sub(r"<[^>]+>", "", m.group(2)))
        sm = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        snippet = _clean(re.sub(r"<[^>]+>", "", sm.group(1))) if sm else ""
        if href.startswith("http") and title:
            results.append(SearchResult(title=title, url=href, snippet=snippet, source="Bing"))
    return results


def search(query: str, *, limit: int = 8, allow_private: bool = False) -> list[SearchResult]:
    """Try DuckDuckGo first, then Bing. Returns [] only if both fail."""
    # DuckDuckGo intermittently serves a captcha page, so retry it once.
    import time as _time
    for attempt in range(2):
        try:
            result = fetch(SEARCH_BASE + urllib.parse.quote_plus(query), allow_private=allow_private)
            results = parse_results(result.html, limit=limit)
            if results:
                return results
        except Exception:
            pass
        if attempt == 0:
            _time.sleep(0.9)
    try:
        result = fetch(BING_BASE + urllib.parse.quote_plus(query), allow_private=allow_private)
        return parse_bing(result.html, limit=limit)
    except Exception:
        return []
