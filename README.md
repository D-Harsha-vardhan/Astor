# Astor

**A headless browser for AI agents.**

Astor gives every agent its own clean, isolated browser session. No window,
no tabs, no extensions — just fetch, snapshot, act. An agent opens a page,
reads a small snapshot with numbered element references, clicks or fills by
reference, and moves on. Sessions start empty and leave nothing behind.

## Why Astor exists

Human browsers are built for one person looking at one page at a time. Agents
do the opposite: thousands of pages, read and discarded. Astor keeps only what
machines need:

- **Fast sessions.** Fetch and snapshot in milliseconds, not seconds.
- **Zero state.** Every session is a fresh sandbox. Cookies and logins never
  leak between runs, so results stay reproducible.
- **Agent-readable output.** Instead of screenshots, Astor returns readable
  text plus element refs like `e3`. The model picks a ref; Astor acts on it.
- **Safe by default.** Private and internal addresses are blocked, so an
  agent cannot be pointed at local services.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Fetch one page (title, readable text, prices, element refs)
.venv/bin/python -m astor.cli fetch https://example.com

# JSON output
.venv/bin/python -m astor.cli fetch https://example.com --format json

# Scrape many pages in parallel
.venv/bin/python -m astor.cli scrape https://example.com https://news.ycombinator.com --concurrency 8

# Compare competitor pricing pages
.venv/bin/python -m astor.cli compare https://example.com --format json
```

Local dev servers: pass `--allow-private-network` to allow private IPs.

## Connect Astor to Claude Desktop

Astor ships an MCP server over stdio. Add this to `claude_desktop_config.json`
(use absolute paths on your machine):

```json
{
  "mcpServers": {
    "astor": {
      "command": "/absolute/path/to/Astor/.venv/bin/python",
      "args": ["-m", "astor.mcp_server"],
      "cwd": "/absolute/path/to/Astor"
    }
  }
}
```

Restart Claude Desktop, then try:

> Use browser_navigate to open https://example.com, then browser_snapshot.

> Open these three competitor pricing pages with browser_compare_prices and
> put the monthly prices in a table.

Tools: `browser_navigate`, `browser_snapshot`, `browser_click`,
`browser_fill`, `browser_evaluate`, `browser_compare_prices`.

`browser_click` follows plain links today. `browser_fill` and
`browser_evaluate` need a JavaScript engine and land with the engine
backend on the roadmap — see [docs/ROADMAP.md](docs/ROADMAP.md).

## How it works

```
URL ──► fetch (SSRF guard, timing, redirects, cookies per session)
    ──► snapshot (title, readable text, element refs, prices)
    ──► agent acts (click e3, fill e5, navigate again)
```

- `astor/fetch.py` — HTTP fetch with timing and SSRF protection
- `astor/snapshot.py` — HTML → title / readable text / element refs / prices
- `astor/session.py` — isolated sessions (cookies + history per session)
- `astor/cli.py` — `fetch` / `scrape` / `compare` commands
- `astor/mcp_server.py` — MCP stdio server for Claude Desktop and Cursor

## Roadmap

Astor is built in stages. The Python MVP proves the interface. A
browser-engine backend adds JavaScript-heavy pages. A native engine is the
long-term goal. Details in [docs/ROADMAP.md](docs/ROADMAP.md).

## Development

```bash
.venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest tests/ -q
```

## License

MIT. See [LICENSE](LICENSE).
