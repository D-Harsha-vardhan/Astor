# Astor

**A browser built for AI agents.**

Astor is your own browser built for AI agents rather than people: you give it a job in plain words — “compare pricing on these sites”, “find the cheapest plan”, “read these pages and tell me what they say” — and its agents open the pages, read them, pick out the prices, names and dates that matter, and come back with a short report based only on what they actually read. Technically, Astor is an agent-native browsing runtime that compiles every fetched document into a deterministic, linearised snapshot — normalised readable text, title metadata, price entities, and a stable reference-addressable element map (`e1`, `e2`, …) — so an agent (yours, via the CLI, or Claude Desktop / Cursor via the MCP stdio server) can navigate, snapshot, click, fill and evaluate without fighting human-oriented browser chrome. Each agent runs in an isolated, stateless session with zero state leaking between runs; with no URL supplied it performs its own web search (DuckDuckGo, Bing fallback, no API key needed), opens the top results, and grounds its summary strictly in fetched evidence — while bot-check pages are classified and honestly reported as blocked instead of silently skipped, and all egress is mediated by an SSRF guard that rejects private and loopback destinations by default.

![Astor agent page — summary, sources and activity](docs/images/astor-agent-page.png)

## Download (Windows)

1. Download `Astor-Browser-Kit.zip` (or `Astor-Laptop-Kit.zip` for the
   Python version) — ask for the download link, or clone this repo and zip
   the `desktop` folder yourself.
2. Unzip it anywhere.
3. Install **Node.js 18+** from https://nodejs.org (LTS) — only needed for
   the desktop browser kit.
4. Double-click **`RUN-ASTOR-BROWSER.bat`** inside the `desktop` folder.
   First run installs the engine (~1 minute). After that, Astor opens in
   its **own window** every time — no Chrome, no Edge.

Build a proper Windows installer instead:

```bash
cd desktop
npm install
npm run dist   # produces dist/Astor Setup 1.0.0.exe
```

## Run it (developer)

### Desktop browser (no Python needed)

```bash
cd desktop
npm install
npm start
```

### Python engine + CLI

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

On Windows use `.venv\Scripts\activate.bat` and `.venv\Scripts\python.exe`
instead of `.venv/bin/...`.

## Settings & personal API key

Open **Settings** (gear icon, or type `astor://settings`) to add your own
personal API key (OpenAI, Anthropic, Google Gemini, OpenRouter, …) so
agents can use a smarter model to summarise pages and decide next steps.

Your key is stored **only on your device**, in Astor's local storage. It is
never uploaded to GitHub, never committed to this repo, and is only ever
sent to the provider you choose. Without a key, Astor runs its built-in
engine.

## Connect Astor to Claude Desktop (MCP)

Astor ships an MCP server over stdio. In the browser, open **Settings → Connect Astor to MCP** for a copy-paste config and connection status. Or add this to
`claude_desktop_config.json` (use absolute paths on your machine):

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

Tools: `browser_navigate`, `browser_snapshot`, `browser_click`,
`browser_fill`, `browser_evaluate`, `browser_compare_prices`.
`browser_click` follows plain links today; form filling and JavaScript
evaluation land with the engine backend — see [docs/ROADMAP.md](docs/ROADMAP.md).

## How it works

```
Type words (not a URL) in the address bar to search the web inside Astor;
results open as readable snapshots. Or click “Research with agent”.

Task ──► agent parses URLs + goal (prices / keywords / research), or searches the web when no URL is given
     ──► fetch each page (SSRF guard, timing, redirects)
     ──► snapshot (title, readable text, element refs, prices)
     ──► extract + report, every step in the live activity feed
```

- `astor/agent.py` — background agent engine (Python)
- `astor/fetch.py` — HTTP fetch with timing and SSRF protection
- `astor/snapshot.py` — HTML → title / readable text / element refs / prices
- `astor/search.py` — web search (DuckDuckGo HTML, Bing fallback, redirect unwrapping)
- `astor/session.py` — isolated sessions (cookies + history per session)
- `astor/cli.py` — `fetch` / `scrape` / `compare` commands
- `astor/mcp_server.py` — MCP stdio server for Claude Desktop and Cursor
- `desktop/` — the Astor desktop browser app (own window, built-in JS
  server, no Python required): `main.js`, `server/`, `ui/`
- `astor-browser-home.html` — the dark browser UI (black / red / white),
  with a Matrix rain wallpaper and staggered animations on the homepage

## Hosting

The Python server (`examples/demo_server.py`) runs anywhere Python does —
Render, Railway, Fly.io, or PythonAnywhere. Build:
`pip install -r requirements.txt`, start: `python examples/demo_server.py`.
See [HOSTING-AND-LAPTOP-GUIDE.md](HOSTING-AND-LAPTOP-GUIDE.md).

## Roadmap

Astor is built in stages: Python MVP → desktop browser app → browser-engine
backend (JavaScript-heavy pages) → native engine. Details in
[docs/ROADMAP.md](docs/ROADMAP.md).

## Development

```bash
.venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest tests/ -q
```

## License

MIT. See [LICENSE](LICENSE).
