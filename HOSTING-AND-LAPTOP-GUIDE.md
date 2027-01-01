# Astor — run it on your laptop & host it

Astor has two parts: the **browser window** (the dark UI you designed) and a tiny **Python server** behind it that fetches pages live. You need both. The good news: setup takes about 2 minutes.

---

## Option 1 — Run Astor on your Windows laptop (easiest)

1. Download and unzip `Astor-Laptop-Kit.zip` anywhere (e.g. Desktop).
2. Make sure **Python 3.10+** is installed. Check: open Command Prompt, type `py --version`. If it errors, install Python from python.org and tick **"Add python.exe to PATH"** during setup.
3. Double-click **`RUN-ASTOR.bat`**.
   - First run: it creates a `.venv` folder and installs dependencies (needs internet, ~30 seconds).
   - It opens your browser at **http://127.0.0.1:8772** automatically.
4. That's it — Astor is open. Type a URL in the address bar and press Enter; the agent fetches and snapshots the page live.
5. To stop: close the black console window (or press Ctrl+C in it).

Manual alternative (any OS):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python examples/demo_server.py
# open http://127.0.0.1:8772
```

**Make it feel like a real app:** in Chrome/Edge, open the Astor page → menu (⋮) → *Apps → Install Astor*. It gets its own icon and window, no address bar. That is the closest thing to a desktop browser build for now.

**Just look at the UI (no Python):** double-click `astor-browser-home.html`. The homepage and agent pages work with demo data, but live fetching needs the server above.

---

## Option 2 — Host it online (shareable link)

The server is plain Python (`examples/demo_server.py`), so any Python host works. It already reads the `PORT` environment variable that hosts provide.

| Host | Free tier | Steps |
|---|---|---|
| **Render** | Yes (spins down when idle) | New → Web Service → connect repo → Build: `pip install -r requirements.txt` · Start: `python examples/demo_server.py` |
| **Railway** | Trial credits | New Project → Deploy from repo → set start command as above |
| **Fly.io** | Small free allowance | `fly launch`, deploy the repo folder |
| **PythonAnywhere** | Yes | Upload files → Web tab → WSGI points at the server |

Notes:
- The homepage UI alone (no live fetch) can also go on **GitHub Pages / Netlify / Vercel** as a static file — but the address-bar fetching needs the Python server, so for the full browser use one of the hosts above.
- Keep the server bound to `127.0.0.1` locally; on a host, the platform sets `PORT` and routes traffic to it.

---

## Connecting Astor to Claude Desktop (MCP)

Astor's engine also speaks MCP. In Claude Desktop's `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "astor": {
      "command": "/path/to/Astor/.venv/bin/python",
      "args": ["-m", "astor.mcp_server"],
      "cwd": "/path/to/Astor"
    }
  }
}
```

Tools: `browser_navigate`, `browser_snapshot`, `browser_click`, `browser_fill`, `browser_evaluate`, `browser_compare_prices`. On Windows use the full path to `.venv\Scripts\python.exe`.

---

## Troubleshooting

- **`py` not recognized** → install Python with "Add to PATH" ticked, or use `python` instead of `py` in the .bat.
- **Port busy** → set another port: `set PORT=9000` (Windows) before running, then open that port.
- **Blank page / "Astor page missing"** → keep `astor-browser-home.html` in the repo root, next to `RUN-ASTOR.bat`.
- **First-run installs fail** → check internet; re-run the .bat (it is safe to run repeatedly).
