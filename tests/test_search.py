"""Offline tests for Astor web search parsing (no network)."""
from astor.search import parse_bing, parse_results


DDG_HTML = """
<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fbest-ai-browsers&amp;rut=x">Best AI Browsers in 2026</a>
<a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com">A comparison of browser agents.</a>
<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fnews.example%2Fstory">Browser Agents Compared</a>
"""

BING_HTML = """
<li class="b_algo"><h2><a href="https://example.com/a">Alpha Page</a></h2><p>Alpha snippet text.</p></li>
<li class="b_algo"><h2><a href="https://example.org/b">Beta Page</a></h2><p>Beta snippet text.</p></li>
"""


def test_parse_duckduckgo_results_and_redirects():
    results = parse_results(DDG_HTML, limit=8)
    assert len(results) == 2
    assert results[0].title == "Best AI Browsers in 2026"
    assert results[0].url == "https://example.com/best-ai-browsers"
    assert "comparison" in results[0].snippet
    assert results[0].source == "DuckDuckGo"


def test_parse_bing_results():
    results = parse_bing(BING_HTML, limit=8)
    assert [r.title for r in results] == ["Alpha Page", "Beta Page"]
    assert results[0].url == "https://example.com/a"
    assert results[0].source == "Bing"


def test_parse_empty_html():
    assert parse_results("<html>no results</html>") == []
    assert parse_bing("<html>no results</html>") == []
