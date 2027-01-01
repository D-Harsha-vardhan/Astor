"""Turn raw HTML into a small snapshot an AI agent can read and act on.

A screenshot is expensive and hard for a model to reason over. Astor
returns title, readable text, and numbered element references instead.
The agent picks a ref like ``e3``; Astor acts on that element.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
INTERACTIVE_TAGS = {"a", "button", "input", "select", "textarea"}
MAX_TEXT_CHARS = 12000

_PRICE_RE = re.compile(r"(?:₹|Rs\.?|\$|€|£)\s?[\d,]+(?:\.\d{1,2})?")


@dataclass
class ElementRef:
    ref: str          # e.g. "e3"
    tag: str
    text: str
    href: str = ""


@dataclass
class Snapshot:
    url: str
    title: str
    text: str
    elements: list[ElementRef] = field(default_factory=list)
    prices: list[str] = field(default_factory=list)
    truncated: bool = False

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "title": self.title,
            "text": self.text,
            "elements": [
                {"ref": e.ref, "tag": e.tag, "text": e.text, "href": e.href}
                for e in self.elements
            ],
            "prices_found": self.prices,
            "truncated": self.truncated,
        }

    def to_markdown(self) -> str:
        lines = [f"# {self.title}", f"URL: {self.url}", ""]
        if self.prices:
            lines.append("Prices found: " + ", ".join(self.prices[:20]))
            lines.append("")
        lines.append(self.text)
        if self.truncated:
            lines.append("\n[... snapshot truncated ...]")
        if self.elements:
            lines.append("\n## Interactive elements")
            for e in self.elements:
                suffix = f" -> {e.href}" if e.href else ""
                lines.append(f"- [{e.ref}] <{e.tag}> {e.text}{suffix}")
        return "\n".join(lines)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


_BOT_CHECK_MARKERS = ("just a moment", "verify you are human", "checking your browser",
                      "please complete the challenge", "are you a robot")


def looks_like_bot_check(title: str, text: str) -> bool:
    head = (title + " " + text[:300]).lower()
    return any(m in head for m in _BOT_CHECK_MARKERS)


def snapshot_from_html(html: str, url: str) -> Snapshot:
    soup = BeautifulSoup(html, "lxml")

    title = _clean(soup.title.get_text()) if soup.title else ""

    elements: list[ElementRef] = []
    counter = 0
    for tag in soup.find_all(INTERACTIVE_TAGS):
        if tag.has_attr("disabled"):
            continue
        text = _clean(tag.get_text(" ", strip=True)) or tag.get("aria-label", "") or tag.get("value", "")
        if tag.name == "input" and tag.get("type") in ("hidden", "submit"):
            continue
        if not text and tag.name != "input":
            continue
        counter += 1
        elements.append(ElementRef(
            ref=f"e{counter}", tag=tag.name, text=text[:120],
            href=tag.get("href", "") if tag.name == "a" else "",
        ))

    for tag in soup.find_all(SKIP_TAGS):
        tag.decompose()

    body = soup.body or soup
    chunks: list[str] = []
    for el in body.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "th"]):
        text = _clean(el.get_text(" ", strip=True))
        if len(text) < 3:
            continue
        prefix = "#" * int(el.name[1]) + " " if el.name.startswith("h") else ""
        chunks.append(prefix + text)

    if not chunks:  # fallback: whole visible text
        chunks = [_clean(body.get_text(" ", strip=True))]

    text = "\n".join(chunks)
    truncated = len(text) > MAX_TEXT_CHARS
    if truncated:
        text = text[:MAX_TEXT_CHARS]

    prices = list(dict.fromkeys(_PRICE_RE.findall(text)))[:20]

    return Snapshot(
        url=url, title=title, text=text, elements=elements,
        prices=prices, truncated=truncated,
    )
