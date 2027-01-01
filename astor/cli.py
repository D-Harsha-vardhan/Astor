"""Astor command line: fetch / scrape / compare."""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from .fetch import fetch
from .snapshot import snapshot_from_html


def _snapshot_for(url: str, allow_private: bool) -> dict:
    result = fetch(url, allow_private=allow_private)
    snap = snapshot_from_html(result.html, result.final_url)
    data = snap.to_dict()
    data["status"] = result.status
    data["elapsed_ms"] = round(result.elapsed_ms, 1)
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="astor", description="Astor: the browser that works for AI agents, not against them.")
    parser.add_argument("--allow-private-network", action="store_true",
                        help="Allow private/internal IPs (local dev only)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch", help="Fetch one page and print its snapshot")
    p_fetch.add_argument("url")
    p_fetch.add_argument("--format", choices=["text", "json"], default="text")
    p_fetch.add_argument("--output", help="Write snapshot to this file")

    p_scrape = sub.add_parser("scrape", help="Fetch many pages in parallel")
    p_scrape.add_argument("urls", nargs="+")
    p_scrape.add_argument("--concurrency", type=int, default=8)
    p_scrape.add_argument("--format", choices=["json", "text"], default="json")

    p_cmp = sub.add_parser("compare", help="Compare prices across competitor pages")
    p_cmp.add_argument("urls", nargs="+")
    p_cmp.add_argument("--format", choices=["json", "text"], default="text")

    args = parser.parse_args(argv)
    allow_private = args.allow_private_network

    try:
        if args.cmd == "fetch":
            data = _snapshot_for(args.url, allow_private)
            if args.format == "json":
                out = json.dumps(data, indent=2, ensure_ascii=False)
            else:
                out = f"[{data['elapsed_ms']} ms, HTTP {data['status']}] {data['title']}\n{data['text']}"
            if args.output:
                with open(args.output, "w", encoding="utf-8") as fh:
                    fh.write(out)
                print(f"Wrote {args.output}", file=sys.stderr)
            else:
                print(out)

        elif args.cmd == "scrape":
            with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
                results = list(ex.map(lambda u: _snapshot_for(u, allow_private), args.urls))
            if args.format == "json":
                print(json.dumps(results, indent=2, ensure_ascii=False))
            else:
                for r in results:
                    print(f"\n=== {r['url']} ({r['elapsed_ms']} ms) ===\n{r['text'][:2000]}")

        elif args.cmd == "compare":
            with ThreadPoolExecutor(max_workers=8) as ex:
                results = list(ex.map(lambda u: _snapshot_for(u, allow_private), args.urls))
            if args.format == "json":
                print(json.dumps(
                    [{"url": r["url"], "title": r["title"], "prices_found": r["prices_found"]}
                     for r in results], indent=2, ensure_ascii=False))
            else:
                print("Astor price comparison")
                print("----------------------")
                for r in results:
                    prices = ", ".join(r["prices_found"]) or "(none found)"
                    print(f"- {r['title']} | {r['url']} | {prices}")
    except Exception as exc:  # noqa: BLE001 - CLI should print a clean error
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
