"""Example: compare prices across competitor pages with Astor.

Usage:
    .venv/bin/python examples/compare_prices.py URL1 URL2 URL3
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from astor.cli import main  # noqa: E402

if __name__ == "__main__":
    urls = sys.argv[1:] or ["https://example.com"]
    raise SystemExit(main(["compare", *urls]))
