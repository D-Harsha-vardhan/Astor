"""Offline tests for the Astor snapshot pipeline (no network needed)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from astor.snapshot import snapshot_from_html  # noqa: E402

SAMPLE_HTML = """
<html>
  <head><title>Acme Pricing</title></head>
  <body>
    <nav><a href="/">Home</a></nav>
    <h1>Acme plans</h1>
    <p>Starter plan costs $9 per month.</p>
    <p>Pro plan costs $29 per month.</p>
    <a href="https://example.com/signup">Sign up</a>
    <button>Start free trial</button>
    <input type="hidden" name="token" value="secret">
  </body>
</html>
"""


def test_title_extracted():
    snap = snapshot_from_html(SAMPLE_HTML, "https://example.com/pricing")
    assert snap.title == "Acme Pricing"


def test_readable_text_and_headings():
    snap = snapshot_from_html(SAMPLE_HTML, "https://example.com/pricing")
    assert "# Acme plans" in snap.text
    assert "Starter plan costs $9 per month." in snap.text


def test_prices_found():
    snap = snapshot_from_html(SAMPLE_HTML, "https://example.com/pricing")
    assert "$9" in snap.prices
    assert "$29" in snap.prices


def test_element_refs_numbered_and_link_kept():
    snap = snapshot_from_html(SAMPLE_HTML, "https://example.com/pricing")
    refs = {e.text: e for e in snap.elements}
    assert "Sign up" in refs
    assert refs["Sign up"].ref.startswith("e")
    assert refs["Sign up"].href == "https://example.com/signup"
    assert "Start free trial" in refs


def test_hidden_inputs_skipped():
    snap = snapshot_from_html(SAMPLE_HTML, "https://example.com/pricing")
    assert all(e.tag != "input" for e in snap.elements)


def test_nav_excluded_from_text():
    snap = snapshot_from_html(SAMPLE_HTML, "https://example.com/pricing")
    assert "Home" not in snap.text


def test_bot_check_detected():
    from astor.snapshot import looks_like_bot_check
    assert looks_like_bot_check("Just a moment...", "Checking your browser before accessing the site.")
    assert looks_like_bot_check("Verify you are human", "")
    assert not looks_like_bot_check("Acme Pricing", "Starter plan costs $9 per month.")
