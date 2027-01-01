/**
 * Astor's built-in local server (runs inside the desktop app).
 *
 * No Python needed: this Node server fetches pages, snapshots them
 * (readable text + element refs + prices), and runs agents in the
 * background — the same engine as astor/agent.py, ported to JS so the
 * desktop app is fully self-contained.
 *
 * API: GET /api/fetch?url=  POST /api/agents  GET /api/agents
 *      GET /api/agents/:id  POST /api/agents/:id/status  DELETE /api/agents/:id
 */
'use strict';
const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');
const { URL } = require('url');
const { snapshotFromHtml } = require('./snapshot');
const { AgentManager } = require('./agents');
const { search: webSearch } = require('./search');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.svg': 'image/svg+xml',
};

function fetchUrl(target, redirectsLeft = 5) {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    let lib;
    try {
      const u = new URL(target);
      lib = u.protocol === 'https:' ? https : http;
    } catch (e) {
      return reject(new Error('Invalid URL: ' + target));
    }
    const req = lib.get(target, {
      headers: {
        'User-Agent': 'Astor/1.0 (the browser that works for AI agents, not against them)',
        'Accept': 'text/html,application/xhtml+xml,*/*',
      },
      timeout: 15000,
    }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirectsLeft > 0) {
        res.resume();
        const next = new URL(res.headers.location, target).href;
        return resolve(fetchUrl(next, redirectsLeft - 1));
      }
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        resolve({
          url: target,
          final_url: target,
          status: res.statusCode || 0,
          content_type: res.headers['content-type'] || '',
          html: Buffer.concat(chunks).toString('utf8'),
          elapsed_ms: Date.now() - started,
        });
      });
    });
    req.on('timeout', () => req.destroy(new Error('Request timed out')));
    req.on('error', reject);
  });
}

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Content-Length': Buffer.byteLength(body),
  });
  res.end(body);
}

function readBody(req) {
  return new Promise((resolve) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')); }
      catch { resolve({}); }
    });
  });
}

function startServer(port, uiDir) {
  const manager = new AgentManager(fetchUrl);
  // Starter agents so a fresh Astor window isn't empty on first open.
  // Seeded after listen() so the window opens instantly; each agent
  // runs in the background and the UI polls its progress.
  const seed = () => {
    manager.start('Compare pricing on https://example.com and https://www.wikipedia.org — report the cheapest plans and any prices found');
    manager.start('Research https://example.com and summarise what this page is for');
    manager.start('Find "browser" mentions on https://news.ycombinator.com');
  };

  const server = http.createServer(async (req, res) => {
    const parsed = new URL(req.url, 'http://127.0.0.1');
    const pathname = parsed.pathname.replace(/\/+$/, '') || '/';

    try {
      // --- one-shot fetch -------------------------------------------
      if (req.method === 'GET' && pathname === '/api/fetch') {
        const url = parsed.searchParams.get('url') || '';
        try {
          const result = await fetchUrl(url);
          const snap = snapshotFromHtml(result.html, result.final_url);
          return sendJson(res, 200, { ...snap.toDict(), status: result.status, elapsed_ms: result.elapsed_ms, final_url: result.final_url });
        } catch (err) {
          return sendJson(res, 502, { error: String(err && err.message || err) });
        }
      }

      // --- web search ---------------------------------------------------
      if (req.method === 'GET' && pathname === '/api/search') {
        const q = parsed.searchParams.get('q') || '';
        if (!q.trim()) return sendJson(res, 400, { error: 'q is required' });
        try {
          const out = await webSearch(q, fetchUrl, 10);
          return sendJson(res, 200, { query: q, results: out.results, source: out.source, error: out.error || '' });
        } catch (err) {
          return sendJson(res, 502, { error: String(err && err.message || err), results: [] });
        }
      }

      // --- agents -----------------------------------------------------
      if (pathname === '/api/agents' && req.method === 'GET') {
        return sendJson(res, 200, { agents: manager.list() });
      }
      if (pathname === '/api/agents' && req.method === 'POST') {
        const body = await readBody(req);
        const task = String(body.task || '').trim();
        if (!task) return sendJson(res, 400, { error: 'task is required' });
        const agent = manager.start(task, body.name || null);
        return sendJson(res, 201, agent.toDict());
      }
      const m = pathname.match(/^\/api\/agents\/([^/]+)(\/status)?$/);
      if (m) {
        const id = decodeURIComponent(m[1]);
        if (req.method === 'GET' && !m[2]) {
          const agent = manager.get(id);
          return agent ? sendJson(res, 200, agent.toDict()) : sendJson(res, 404, { error: 'agent not found' });
        }
        if (req.method === 'POST' && m[2] === '/status') {
          const body = await readBody(req);
          const status = String(body.status || '');
          if (!['paused', 'running', 'stopped'].includes(status)) {
            return sendJson(res, 400, { error: 'status must be paused, running or stopped' });
          }
          const agent = manager.setStatus(id, status);
          return agent ? sendJson(res, 200, agent.toDict()) : sendJson(res, 404, { error: 'agent not found' });
        }
        if (req.method === 'DELETE' && !m[2]) {
          return manager.remove(id)
            ? sendJson(res, 200, { deleted: id })
            : sendJson(res, 404, { error: 'agent not found' });
        }
      }

      // --- static UI --------------------------------------------------
      if (req.method === 'GET') {
        const rel = pathname === '/' ? 'astor-browser-home.html' : pathname.replace(/^\//, '');
        const filePath = path.normalize(path.join(uiDir, rel));
        if (!filePath.startsWith(path.normalize(uiDir))) {
          res.writeHead(403); return res.end('Forbidden');
        }
        fs.readFile(filePath, (err, data) => {
          if (err) {
            const fallback = path.join(uiDir, 'astor-browser-home.html');
            fs.readFile(fallback, (e2, d2) => {
              if (e2) { res.writeHead(404); return res.end('Not found'); }
              res.writeHead(200, { 'Content-Type': MIME['.html'] });
              res.end(d2);
            });
            return;
          }
          res.writeHead(200, { 'Content-Type': MIME[path.extname(filePath)] || 'application/octet-stream' });
          res.end(data);
        });
        return;
      }

      res.writeHead(404, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'not found' }));
    } catch (err) {
      sendJson(res, 500, { error: String(err && err.message || err) });
    }
  });

  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, '127.0.0.1', () => { seed(); resolve(server); });
  });
}

module.exports = { startServer, fetchUrl };
