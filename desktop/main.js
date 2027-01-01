/**
 * Astor desktop app — a real browser window for AI agents.
 *
 * This is Astor's own window (not Chrome/Edge/a tab). Inside it:
 *  - the Astor UI (home, agents, snapshots) rendered from ui/
 *  - a built-in local server (server/server.js) that fetches pages and
 *    runs agents for real, on 127.0.0.1
 *
 * Run on your laptop:  npm install  &&  npm start
 * Build a Windows installer:  npm run dist
 */
const { app, BrowserWindow, Menu, shell } = require('electron');
const path = require('path');
const http = require('http');
const { startServer } = require('./server/server');

const BASE_PORT = 18772; // Astor's own local port (avoids clashes)
let PORT = BASE_PORT;
let server = null;
let win = null;

function waitForServer(port, tries = 40) {
  return new Promise((resolve, reject) => {
    let n = 0;
    const attempt = () => {
      const req = http.get({ host: '127.0.0.1', port, path: '/api/agents' }, (res) => {
        res.resume();
        resolve();
      });
      req.on('error', () => {
        if (++n >= tries) reject(new Error('Astor server did not start'));
        else setTimeout(attempt, 150);
      });
    };
    attempt();
  });
}

async function createWindow() {
  win = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 980,
    minHeight: 640,
    backgroundColor: '#0a0a0b',
    title: 'Astor',
    autoHideMenuBar: true,
    icon: path.join(__dirname, 'ui', 'favicon.ico'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http://') || url.startsWith('https://')) {
      shell.openExternal(url);
      return { action: 'deny' };
    }
    return { action: 'allow' };
  });

  await win.loadURL(`http://127.0.0.1:${PORT}/`);
  win.on('closed', () => { win = null; });
}

app.whenReady().then(async () => {
  Menu.setApplicationMenu(null);
  try {
    // If the usual port is busy (e.g. an old Astor window still open),
    // fall back to the next free ports instead of failing.
    let started = false;
    for (let p = BASE_PORT; p < BASE_PORT + 10 && !started; p++) {
      try {
        server = await startServer(p, path.join(__dirname, 'ui'));
        PORT = p;
        started = true;
      } catch (e) {
        if (e.code !== 'EADDRINUSE') throw e;
      }
    }
    if (!started) throw new Error('No free local port for Astor server');
    await waitForServer(PORT);
  } catch (err) {
    console.error('Failed to start Astor server:', err);
  }
  await createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('quit', () => {
  if (server) server.close();
});
