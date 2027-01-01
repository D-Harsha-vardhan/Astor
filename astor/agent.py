"""Agent engine: background workers that actually browse.

An agent is a small job runner. It takes a task, decides which pages to
open (from URLs found in the task, plus the goal), then for each page:
fetches it, snapshots the DOM into readable text + element refs, and
extracts prices / keyword hits. Every step lands in the agent's feed so
the browser UI can show exactly what the agent is doing.

Three goal types are understood from the task text:
  * price comparison  ("compare", "pricing", "price", "cheapest")
  * keyword scan      (quoted words, or "find ... about X")
  * research / crawl  (everything else: open the pages and summarise)

Agents run in threads on the server. State is in-memory and per-process;
each agent gets its own isolated session (cookies/history never leak).
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .fetch import fetch
from .search import search as web_search
from .snapshot import looks_like_bot_check, snapshot_from_html

_URL_RE = re.compile(r"https?://[^\s\"'<>\]]+")
_BARE_RE = re.compile(r"\b(?:[a-z0-9-]+\.)+(?:com|org|io|dev|net|ai|co|in|info|biz|example)\b[^\s\"'<>\]]*", re.I)
_QUOTED_RE = re.compile(r"[\"“]([^\"”]{2,60})[\"”]")
_PRICE_WORDS = ("compare", "pricing", "price", "prices", "cheapest", "cost", "plans", "competitor")


def _norm(url: str) -> str:
    url = url.strip().strip(".,;:)\"'")
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return "https://" + url


def extract_urls(task: str) -> list[str]:
    urls = [_norm(u) for u in _URL_RE.findall(task)]
    for m in _BARE_RE.findall(task):
        u = _norm(m)
        if u not in urls:
            urls.append(u)
    return urls


def extract_keywords(task: str) -> list[str]:
    kws = [q.strip() for q in _QUOTED_RE.findall(task) if q.strip()]
    m = re.search(r"\b(find|about|mentioning|search)\b", task, re.I)
    if m:
        rest = task[m.end():].strip(" :\"'“”")
        if rest and not rest.lower().startswith(("http://", "https://")):
            kws.append(rest.split()[0].strip(".,\"'"))
    return [k for k in dict.fromkeys(kws) if k][:6]


def goal_for(task: str) -> str:
    low = task.lower()
    if any(w in low for w in _PRICE_WORDS):
        return "prices"
    if extract_keywords(task):
        return "keywords"
    return "research"


def _search_query(task: str) -> str:
    """Turn a task with no URLs into a web search query."""
    q = task.strip()
    # strip leading instruction verbs so the query is about the topic
    q = re.sub(r"^(research|find|search|compare|look up|tell me about|what is|who is)\s+",
               "", q, flags=re.I)
    q = re.sub(r"\s+(and summarise|summarize|report back|for me|please)$", "", q, flags=re.I)
    q = re.sub(r"^the\s+", "", q, flags=re.I)
    return q.strip(" .\"'") or task


@dataclass
class AgentTab:
    title: str = "New page"
    url: str = ""
    status: str = "queued"          # queued | reading | acting | done | error
    progress: int = 0
    prices: list = field(default_factory=list)
    text: str = ""
    els: list = field(default_factory=list)   # [[ref, tag, text], ...]
    ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "title": self.title, "url": self.url, "status": self.status,
            "progress": self.progress, "prices": self.prices,
            "text": self.text, "els": self.els, "ms": self.ms,
        }


@dataclass
class Agent:
    id: str
    name: str
    task: str
    goal: str
    status: str = "running"         # running | paused | stopped | done
    created: float = field(default_factory=time.time)
    started: float = field(default_factory=time.time)
    tabs: list = field(default_factory=list)
    feed: list = field(default_factory=list)   # [[kind, action, detail], ...] newest first
    stats: dict = field(default_factory=lambda: {"pages": 0, "actions": 0, "tokens": 0})
    keywords: list = field(default_factory=list)
    summary: str = ""
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _pause: threading.Event = field(default_factory=threading.Event, repr=False)
    _thread: threading.Thread | None = field(default=None, repr=False)

    @property
    def elapsed(self) -> int:
        end = time.time() if self.status in ("stopped", "done") else time.time()
        return max(0, int(end - self.started))

    @property
    def progress(self) -> int:
        if not self.tabs:
            return 0
        return round(sum(t.progress for t in self.tabs) / len(self.tabs))

    def log(self, kind: str, action: str, detail: str) -> None:
        self.feed.insert(0, [kind, action, detail])
        del self.feed[40:]
        self.stats["actions"] += 1

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "task": self.task, "goal": self.goal,
            "status": self.status, "progress": self.progress, "elapsed": self.elapsed,
            "stats": dict(self.stats, success=100 if self.stats["pages"] else 100),
            "tabs": [t.to_dict() for t in self.tabs],
            "feed": list(self.feed),
            "keywords": self.keywords,
            "summary": self.summary,
        }


class AgentManager:
    """Owns all agents. Thread-safe; agents run on daemon threads."""

    def __init__(self, *, allow_private: bool = False):
        self.allow_private = allow_private
        self._agents: dict[str, Agent] = {}
        self._lock = threading.Lock()
        self._counter = 0

    # -- lifecycle ------------------------------------------------------
    def start(self, task: str, name: str | None = None) -> Agent:
        task = (task or "").strip() or "Research the web and report back"
        with self._lock:
            self._counter += 1
            n = self._counter
        agent = Agent(
            id="agent-" + uuid.uuid4().hex[:8],
            name=name or f"Task Agent {n}",
            task=task,
            goal=goal_for(task),
            keywords=extract_keywords(task),
        )
        urls = extract_urls(task)
        for u in urls:
            agent.tabs.append(AgentTab(title=urlparse(u).netloc or u, url=u))
        agent.log("act", "agent.start", f'task="{task[:80]}"')
        agent.log("ok", "session.start", f"{agent.id} · zero state · goal={agent.goal}")
        with self._lock:
            self._agents[agent.id] = agent
        agent._thread = threading.Thread(
            target=self._run, args=(agent,), daemon=True, name=f"astor-{agent.id}",
        )
        agent._thread.start()
        return agent

    def get(self, agent_id: str) -> Agent | None:
        with self._lock:
            return self._agents.get(agent_id)

    def list(self) -> list[Agent]:
        with self._lock:
            return list(self._agents.values())

    def set_status(self, agent_id: str, status: str) -> Agent | None:
        agent = self.get(agent_id)
        if agent is None:
            return None
        if status == "paused":
            agent.status = "paused"
            agent._pause.set()
        elif status == "running":
            agent.status = "running"
            agent._pause.clear()
        elif status == "stopped":
            agent.status = "stopped"
            agent._stop.set()
            agent._pause.clear()
        agent.log("act", f"agent.{status}", f"{agent_id} → {status}")
        return agent

    def remove(self, agent_id: str) -> bool:
        with self._lock:
            agent = self._agents.pop(agent_id, None)
        if agent is None:
            return False
        agent._stop.set()
        agent._pause.clear()
        return True

    # -- worker ---------------------------------------------------------
    def _wait_if_paused(self, agent: Agent) -> bool:
        """Block while paused. Returns False if stopped."""
        while agent._pause.is_set():
            if agent._stop.is_set():
                return False
            time.sleep(0.15)
        return not agent._stop.is_set()

    def _run(self, agent: Agent) -> None:
        try:
            if not agent.tabs:
                if not self._wait_if_paused(agent):
                    return
                self._search_and_queue(agent)
            for tab in agent.tabs:
                if agent._stop.is_set():
                    break
                if not self._wait_if_paused(agent):
                    break
                self._process(agent, tab)
        finally:
            if agent.status == "running":
                agent.status = "done"
                self._summarise(agent)
                agent.log("ok", "agent.done",
                          f"finished · {agent.stats['pages']} pages · goal={agent.goal}")

    def _search_and_queue(self, agent: Agent) -> None:
        """No URLs in the task: search the web and queue the top results."""
        query = _search_query(agent.task)
        agent.log("act", "search.web", f'"{query}"')
        try:
            results = web_search(query, limit=5, allow_private=self.allow_private)
        except Exception as exc:  # noqa: BLE001
            agent.log("err", "search.web", f"search failed: {exc}")
            results = []
        if not results:
            agent.log("err", "search.web", "no results found — try adding a specific URL or topic")
            return
        source = results[0].source or "web"
        agent.log("ok", "search.results", f"{len(results)} results via {source}")
        for r in results:
            agent.tabs.append(AgentTab(title=r.title, url=r.url))

    def _summarise(self, agent: Agent) -> None:
        """Build a short evidence-based summary from what was actually read."""
        done = [t for t in agent.tabs if t.status == "done"]
        if not done:
            agent.summary = "No pages could be read. Check the URLs or your connection, then try again."
            return
        if agent.goal == "prices":
            found = []
            for t in done:
                if t.prices:
                    found.append(f"{t.title}: {', '.join(t.prices[:5])}")
            agent.summary = ("Prices found — " + " · ".join(found)) if found else \
                "Opened the pages but found no prices on them. The prices may be loaded by scripts Astor cannot run yet."
        elif agent.goal == "keywords" and agent.keywords:
            hits = []
            for t in done:
                low = t.text.lower()
                for kw in agent.keywords:
                    c = low.count(kw.lower())
                    if c:
                        hits.append(f"{t.title}: “{kw}” ×{c}")
            agent.summary = ("Keyword hits — " + " · ".join(hits)) if hits else \
                f"No mentions of {', '.join(agent.keywords)} found on the {len(done)} page(s) read."
        else:
            bits = []
            for t in done[:4]:
                snippet = " ".join(t.text.split())[:160]
                bits.append(f"{t.title} — {snippet}")
            agent.summary = " ".join(bits)

    def _process(self, agent: Agent, tab: AgentTab) -> None:
        tab.status = "reading"
        tab.progress = 15
        agent.log("act", "browser_navigate", tab.url)
        try:
            result = fetch(tab.url, allow_private=self.allow_private)
        except Exception as exc:  # noqa: BLE001 - report, don't crash the agent
            tab.status = "error"
            tab.progress = 100
            tab.text = f"Could not open this page: {exc}"
            agent.log("err", "browser_navigate", f"{tab.url} → {exc}")
            return
        tab.ms = round(result.elapsed_ms, 1)
        tab.url = result.final_url
        snap = snapshot_from_html(result.html, result.final_url)
        if looks_like_bot_check(snap.title, snap.text):
            tab.status = "error"
            tab.progress = 100
            tab.title = snap.title or urlparse(tab.url).netloc
            tab.text = ("This site showed a bot-check page instead of content. "
                        "Astor cannot read it yet — it needs the browser-engine backend (see roadmap).")
            agent.log("err", "browser_snapshot", f"{tab.title} · bot-check page, no content read")
            return
        tab.title = snap.title or urlparse(tab.url).netloc or tab.url
        tab.progress = 60
        agent.stats["pages"] += 1
        agent.stats["tokens"] += max(120, len(snap.text) // 4)
        agent.log("ok", "browser_snapshot",
                  f"{tab.title} · {len(snap.text)} chars · {len(snap.elements)} refs · {tab.ms} ms")

        tab.status = "acting"
        tab.els = [[e.ref, e.tag, e.text] for e in snap.elements[:10]]
        if agent.goal == "prices":
            tab.prices = snap.prices
            found = ", ".join(snap.prices[:6]) or "no prices found"
            agent.log("ok", "extract.prices", f"{tab.title} → {found}")
        elif agent.goal == "keywords" and agent.keywords:
            hits = []
            low = snap.text.lower()
            for kw in agent.keywords:
                c = low.count(kw.lower())
                if c:
                    hits.append(f"“{kw}” ×{c}")
            agent.log("ok", "filter.keyword",
                      f"{tab.title} · " + (" · ".join(hits) if hits else "no keyword hits"))
        else:
            agent.log("ok", "extract.text",
                      f"{tab.title} · {len(snap.text)} chars read")
        if snap.elements:
            e = snap.elements[0]
            agent.log("act", "browser_snapshot",
                      f"refs ready · first {e.ref} <{e.tag}> “{e.text[:40]}”")

        tab.text = snap.text[:1400] or "No readable text found on this page."
        tab.progress = 100
        tab.status = "done"
