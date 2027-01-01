# Astor — desktop browser

Astor as its **own browser program**: its own window, its own tabs,
its own address bar. Not a Chrome/Edge tab, not an extension — you
launch `Astor.exe` (or `RUN-ASTOR-BROWSER.bat`) and you're inside
Astor.

## Run it (Windows, easiest)

1. Install **Node.js 18+** from https://nodejs.org (LTS).
2. Double-click **`RUN-ASTOR-BROWSER.bat`**.
   - First run installs the browser engine (~1 minute, needs internet).
   - Astor opens in its own window. Done.

## Run it (any OS, developer way)

```bash
cd desktop
npm install
npm start
```

## Build a real Windows installer / .exe

```bash
npm run dist
```

Produces `dist/Astor Setup 0.1.0.exe` — a proper installer with a
Start-menu entry and desktop shortcut, just like Chrome/Edge.

## How it works

- `main.js` — Electron main process: creates the Astor window and
  starts the built-in server.
- `server/server.js` — built-in local server on `127.0.0.1:18772`.
  Fetches pages (Node http/https, redirects, timeouts) and serves
  the UI + agent API. **No Python required.**
- `server/agents.js` — the agent engine (JS port of `astor/agent.py`):
  finds URLs in your task, fetches each page, snapshots it, extracts
  prices/keywords, and logs every action.
- `server/snapshot.js` — turns HTML into readable text + element
  refs (`e1`, `e2`, ...) + prices (JS port of `astor/snapshot.py`).
- `ui/` — the Astor browser UI (same dark design as the web version).

## Honest scope

This is a real browser *program* with Astor's own window, tabs, and
agent engine. It is not (yet) a from-scratch rendering engine like
Chrome's Blink — pages are fetched and snapshotted for agents rather
than rendered visually, which is exactly how an agent browser should
work. The roadmap (`../docs/ROADMAP.md`) covers adding a full
JavaScript engine next.
