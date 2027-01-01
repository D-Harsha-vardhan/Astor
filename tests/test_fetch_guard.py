"""Tests for the Astor SSRF guard (no network needed for blocked cases)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from astor.fetch import assert_url_allowed  # noqa: E402


def test_blocks_non_http_schemes():
    with pytest.raises(ValueError):
        assert_url_allowed("file:///etc/passwd")
    with pytest.raises(ValueError):
        assert_url_allowed("ftp://example.com/file")


def test_blocks_loopback_by_default():
    with pytest.raises(ValueError):
        assert_url_allowed("http://127.0.0.1:3000/admin")


def test_allows_loopback_when_explicitly_requested():
    url = assert_url_allowed("http://127.0.0.1:3000", allow_private=True)
    assert url == "http://127.0.0.1:3000"


def test_allows_public_https():
    url = assert_url_allowed("https://example.com/path")
    assert url == "https://example.com/path"
