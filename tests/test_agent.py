"""Offline tests for the agent engine (no network)."""
import threading

from astor import agent as agent_mod


class FakeResult:
    def __init__(self, html, url):
        self.html = html
        self.url = url
        self.final_url = url
        self.status = 200
        self.elapsed_ms = 12.0


def _install_fake_fetch(monkeypatch):
    def fake_fetch(url, *, allow_private=False, **kw):
        html = f"""<html><head><title>Fake Page {url}</title></head><body>
        <h1>Plans</h1><p>Starter $9/mo and Pro $29/mo. The word browser appears here.</p>
        <a href="/pricing">See pricing</a><button>Start trial</button></body></html>"""
        return FakeResult(html, url)
    monkeypatch.setattr(agent_mod, "fetch", fake_fetch)


def test_goal_detection():
    assert agent_mod.goal_for("Compare competitor pricing pages") == "prices"
    assert agent_mod.goal_for('Find "browser" mentions on x.com') == "keywords"
    assert agent_mod.goal_for("Research https://example.com and summarise it") == "research"


def test_extract_urls_and_keywords():
    task = 'Compare prices on https://acme.example/pricing and globex.example/plans, find "browser"'
    urls = agent_mod.extract_urls(task)
    assert "https://acme.example/pricing" in urls
    assert "https://globex.example/plans" in urls
    assert "browser" in agent_mod.extract_keywords(task)


def test_agent_runs_prices_job(monkeypatch):
    _install_fake_fetch(monkeypatch)
    mgr = agent_mod.AgentManager()
    a = mgr.start("Compare pricing on https://acme.example/pricing")
    assert a._thread is not None
    a._thread.join(timeout=10)
    assert a.status == "done"
    assert a.goal == "prices"
    assert a.stats["pages"] == 1
    assert a.tabs[0].status == "done"
    assert "$9" in a.tabs[0].prices
    actions = [f[1] for f in a.feed]
    assert "browser_navigate" in actions
    assert "extract.prices" in actions
    d = a.to_dict()
    assert d["progress"] == 100
    assert d["tabs"][0]["els"], "snapshot refs should be exposed to the UI"


def test_agent_keywords_job(monkeypatch):
    _install_fake_fetch(monkeypatch)
    mgr = agent_mod.AgentManager()
    a = mgr.start('Find "browser" mentions on https://news.example')
    a._thread.join(timeout=10)
    assert a.goal == "keywords"
    assert any(f[1] == "filter.keyword" for f in a.feed)


def test_pause_resume_stop(monkeypatch):
    gate = threading.Event()

    def slow_fetch(url, *, allow_private=False, **kw):
        gate.wait(timeout=5)
        return FakeResult("<html><head><title>Slow</title></head><body><p>hi there</p></body></html>", url)

    monkeypatch.setattr(agent_mod, "fetch", slow_fetch)
    mgr = agent_mod.AgentManager()
    a = mgr.start("Research https://slow.example")
    mgr.set_status(a.id, "paused")
    assert a.status == "paused"
    mgr.set_status(a.id, "running")
    assert a.status == "running"
    mgr.set_status(a.id, "stopped")
    assert a.status == "stopped"
    gate.set()
    a._thread.join(timeout=10)
    assert mgr.remove(a.id) is True
    assert mgr.get(a.id) is None
