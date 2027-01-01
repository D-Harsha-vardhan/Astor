# Astor roadmap

Astor is built in stages. Each stage is useful on its own, and each stage
proves the interface before the next one adds speed or coverage.

## Stage 1 — Python MVP (current)

- Fetch over HTTP/HTTPS with redirects, per-session cookies, and timing.
- SSRF guard: private/internal addresses blocked by default.
- Snapshot pipeline: title, readable text, headings, tables, numbered
  element refs, detected prices.
- CLI: `fetch`, `scrape` (parallel), `compare` (pricing).
- MCP server over stdio for Claude Desktop and Cursor:
  `browser_navigate`, `browser_snapshot`, `browser_click` (plain links),
  `browser_compare_prices`.
- `browser_fill` and `browser_evaluate` return a clear "needs a JavaScript
  engine" message instead of failing silently.

Stage 1 handles static and server-rendered pages: documentation, pricing,
news, and reference pages. It does not run JavaScript.

## Stage 2 — Browser-engine backend

- Drive a real browser engine behind the same Astor interface.
- If a page returns near-empty text over HTTP, retry it in the engine and
  snapshot that DOM instead. Fast path stays fast; JavaScript apps work.
- Real `browser_click` and `browser_fill` on any element, by ref.
- `browser_evaluate` runs JavaScript and returns the result.
- Network and console logs as MCP tools.

## Stage 3 — Native engine

- A native implementation of fetch, DOM, and JavaScript execution, built
  for agent workloads only: no GUI, no tabs, no extensions.
- A CDP-compatible server so existing Playwright and Puppeteer scripts
  point at Astor with a one-line endpoint change.
- Parallel scraping with worker isolation and session recycling.
- Benchmarks published with method: load time, memory per session, and
  snapshot success rate, against a standard automated Chrome on the same machine.

## Principles

- Snapshots stay small. One page must never blow the model's context.
- Sessions start clean. State never leaks between runs.
- Fail loudly. An empty snapshot with a reason beats a silent empty page.
- Benchmark honestly. Report medians and success rates, not best runs.
