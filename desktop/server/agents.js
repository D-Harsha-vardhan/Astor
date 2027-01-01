/**
 * Agent engine (JS port of astor/agent.py).
 *
 * An agent takes a task, finds the URLs in it, then for each page:
 * fetches it, snapshots the DOM into readable text + element refs, and
 * extracts prices / keyword hits. Every step lands in the agent feed.
 *
 * Goals: "prices" (compare/pricing/cheapest...), "keywords" (quoted
 * words or "find ..."), otherwise "research".
 */
'use strict';
const crypto = require('crypto');
const { snapshotFromHtml, looksLikeBotCheck } = require('./snapshot');
const { search: webSearch } = require('./search');

const URL_RE = /https?:\/\/[^\s"'<>\]]+/g;
const BARE_RE = /\b(?:[a-z0-9-]+\.)+(?:com|org|io|dev|net|ai|co|in|info|biz|example)\b[^\s"'<>\]]*/gi;
const QUOTED_RE = /["“]([^"”]{2,60})["”]/g;
const PRICE_WORDS = ['compare', 'pricing', 'price', 'prices', 'cheapest', 'cost', 'plans', 'competitor'];

function norm(url) {
  url = String(url).trim().replace(/[.,;:)\"']+$/, '');
  if (url.startsWith('http://') || url.startsWith('https://')) return url;
  return 'https://' + url;
}

function extractUrls(task) {
  const urls = (task.match(URL_RE) || []).map(norm);
  for (const m of task.matchAll(BARE_RE)) {
    const u = norm(m[0]);
    if (!urls.includes(u)) urls.push(u);
  }
  return urls;
}

function extractKeywords(task) {
  const kws = [...task.matchAll(QUOTED_RE)].map((m) => m[1].trim()).filter(Boolean);
  const m = task.match(/\b(find|about|mentioning|search)\b/i);
  if (m) {
    const rest = task.slice(m.index + m[0].length).trim().replace(/^[\s:"'“”]+/, '');
    if (rest && !/^https?:\/\//i.test(rest)) {
      kws.push(rest.split(/\s+/)[0].replace(/[.,"'“”]+$/, ''));
    }
  }
  return [...new Set(kws.filter(Boolean))].slice(0, 6);
}

function goalFor(task) {
  const low = task.toLowerCase();
  if (PRICE_WORDS.some((w) => low.includes(w))) return 'prices';
  if (extractKeywords(task).length) return 'keywords';
  return 'research';
}

class AgentTab {
  constructor(url) {
    this.title = '';
    this.url = url;
    this.status = 'queued';
    this.progress = 0;
    this.prices = [];
    this.text = '';
    this.els = [];
    this.ms = 0;
  }
  toDict() {
    return {
      title: this.title || this.url,
      url: this.url,
      status: this.status,
      progress: this.progress,
      prices: this.prices,
      text: this.text,
      els: this.els,
      ms: this.ms,
    };
  }
}

class Agent {
  constructor(name, task, goal, keywords) {
    this.id = 'agent-' + crypto.randomUUID().slice(0, 8);
    this.name = name;
    this.task = task;
    this.goal = goal;
    this.keywords = keywords;
    this.summary = '';
    this.status = 'running';
    this.started = Date.now();
    this.stoppedAt = null;
    this.tabs = [];
    this.feed = [];
    this.stats = { pages: 0, actions: 0, tokens: 0 };
    this._stop = false;
    this._paused = false;
  }
  get elapsed() {
    const end = this.stoppedAt || Date.now();
    return Math.max(0, Math.floor((end - this.started) / 1000));
  }
  get progress() {
    if (!this.tabs.length) return 0;
    return Math.round(this.tabs.reduce((s, t) => s + t.progress, 0) / this.tabs.length);
  }
  log(kind, action, detail) {
    this.feed.unshift([kind, action, detail]);
    if (this.feed.length > 40) this.feed.length = 40;
    this.stats.actions++;
  }
  toDict() {
    return {
      id: this.id,
      name: this.name,
      task: this.task,
      goal: this.goal,
      status: this.status,
      progress: this.progress,
      elapsed: this.elapsed,
      stats: { ...this.stats, success: 100 },
      tabs: this.tabs.map((t) => t.toDict()),
      feed: this.feed,
      keywords: this.keywords,
      summary: this.summary,
    };
  }
}

function searchQuery(task) {
  let q = String(task || '').trim();
  q = q.replace(/^(research|find|search|compare|look up|tell me about|what is|who is)\s+/i, '');
  q = q.replace(/\s+(and summarise|summarize|report back|for me|please)$/i, '');
  q = q.replace(/^the\s+/i, '');
  return q.trim().replace(/^[ ."'“”]+|[ ."'“”]+$/g, '') || String(task || '');
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

class AgentManager {
  constructor(fetchFn) {
    this.fetchFn = fetchFn;
    this.agents = new Map();
    this.counter = 0;
  }

  start(task, name) {
    task = String(task || '').trim() || 'Research the web and report back';
    this.counter++;
    const agent = new Agent(name || `Task Agent ${this.counter}`, task, goalFor(task), extractKeywords(task));
    const urls = extractUrls(task);
    if (urls.length) {
      for (const u of urls) {
        const tab = new AgentTab(u);
        try { tab.title = new URL(u).hostname; } catch { tab.title = u; }
        agent.tabs.push(tab);
      }
    }
    // No URLs: the worker searches the web first (see _searchAndQueue).
    agent.log('act', 'agent.start', `task="${task.slice(0, 80)}"`);
    agent.log('ok', 'session.start', `${agent.id} · zero state · goal=${agent.goal}`);
    this.agents.set(agent.id, agent);
    this._run(agent).catch(() => {});
    return agent;
  }

  get(id) { return this.agents.get(id) || null; }
  list() { return [...this.agents.values()].map((a) => a.toDict()); }
  remove(id) {
    const agent = this.agents.get(id);
    if (!agent) return false;
    agent._stop = true;
    agent._paused = false;
    this.agents.delete(id);
    return true;
  }
  setStatus(id, status) {
    const agent = this.agents.get(id);
    if (!agent) return null;
    if (status === 'paused') { agent.status = 'paused'; agent._paused = true; }
    else if (status === 'running') { agent.status = 'running'; agent._paused = false; }
    else if (status === 'stopped') {
      agent.status = 'stopped';
      agent._stop = true;
      agent._paused = false;
      agent.stoppedAt = Date.now();
    }
    agent.log('act', `agent.${status}`, `${id} → ${status}`);
    return agent;
  }

  async _waitIfPaused(agent) {
    while (agent._paused) {
      if (agent._stop) return false;
      await sleep(150);
    }
    return !agent._stop;
  }

  async _run(agent) {
    try {
      if (!agent.tabs.length) {
        if (!(await this._waitIfPaused(agent))) return;
        await this._searchAndQueue(agent);
      }
      for (const tab of agent.tabs) {
        if (agent._stop) break;
        if (!(await this._waitIfPaused(agent))) break;
        await this._process(agent, tab);
      }
    } finally {
      if (agent.status === 'running') {
        this._summarise(agent);
        agent.status = 'done';
        agent.stoppedAt = Date.now();
        agent.log('ok', 'agent.done', `finished · ${agent.stats.pages} pages · goal=${agent.goal}`);
      }
    }
  }

  async _searchAndQueue(agent) {
    const query = searchQuery(agent.task);
    agent.log('act', 'search.web', `\"${query}\"`);
    let out = { results: [], source: 'none' };
    try {
      out = await webSearch(query, this.fetchFn, 5);
    } catch (err) {
      agent.log('err', 'search.web', `search failed: ${err && err.message || err}`);
      return;
    }
    if (!out.results.length) {
      agent.log('err', 'search.web', 'no results found' + (out.error ? ' (' + out.error + ')' : '') + ' — try adding a specific URL or topic');
      return;
    }
    agent.log('ok', 'search.results', `${out.results.length} results via ${out.source}`);
    for (const r of out.results) {
      const tab = new AgentTab(r.url);
      tab.title = r.title;
      agent.tabs.push(tab);
    }
  }

  _summarise(agent) {
    const done = agent.tabs.filter((x) => x.status === 'done');
    if (!done.length) {
      agent.summary = 'No pages could be read. Check the URLs or your connection, then try again.';
      return;
    }
    if (agent.goal === 'prices') {
      const found = done.filter((x) => x.prices.length).map((x) => `${x.title}: ${x.prices.slice(0, 5).join(', ')}`);
      agent.summary = found.length
        ? 'Prices found — ' + found.join(' · ')
        : 'Opened the pages but found no prices on them. The prices may be loaded by scripts Astor cannot run yet.';
    } else if (agent.goal === 'keywords' && agent.keywords.length) {
      const hits = [];
      for (const tab of done) {
        const low = tab.text.toLowerCase();
        for (const kw of agent.keywords) {
          const c = low.split(kw.toLowerCase()).length - 1;
          if (c) hits.push(`${tab.title}: “${kw}” ×${c}`);
        }
      }
      agent.summary = hits.length
        ? 'Keyword hits — ' + hits.join(' · ')
        : `No mentions of ${agent.keywords.join(', ')} found on the ${done.length} page(s) read.`;
    } else {
      agent.summary = done.slice(0, 4)
        .map((x) => `${x.title} — ${String(x.text).replace(/\s+/g, ' ').trim().slice(0, 160)}`)
        .join(' ');
    }
  }

  async _process(agent, tab) {
    tab.status = 'reading';
    tab.progress = 15;
    agent.log('act', 'browser_navigate', tab.url);
    let result;
    try {
      result = await this.fetchFn(tab.url);
    } catch (err) {
      tab.status = 'error';
      tab.progress = 100;
      tab.text = `Could not open this page: ${err && err.message || err}`;
      agent.log('err', 'browser_navigate', `${tab.url} → ${err && err.message || err}`);
      return;
    }
    tab.ms = Math.round(result.elapsed_ms || 0);
    tab.url = result.final_url || tab.url;
    const snap = snapshotFromHtml(result.html, tab.url);
    if (looksLikeBotCheck(snap.title, snap.text)) {
      tab.status = 'error';
      tab.progress = 100;
      tab.title = snap.title || tab.url;
      tab.text = 'This site showed a bot-check page instead of content. Astor cannot read it yet — it needs the browser-engine backend (see roadmap).';
      agent.log('err', 'browser_snapshot', `${tab.title} · bot-check page, no content read`);
      return;
    }
    tab.title = snap.title || tab.url;
    tab.progress = 60;
    agent.stats.pages++;
    agent.stats.tokens += Math.max(120, Math.floor(snap.text.length / 4));
    agent.log('ok', 'browser_snapshot', `${tab.title} · ${snap.text.length} chars · ${snap.elements.length} refs · ${tab.ms} ms`);

    tab.status = 'acting';
    tab.els = snap.elements.slice(0, 10).map((e) => [e.ref, e.tag, e.text]);
    if (agent.goal === 'prices') {
      tab.prices = snap.prices;
      agent.log('ok', 'extract.prices', `${tab.title} → ${snap.prices.slice(0, 6).join(', ') || 'no prices found'}`);
    } else if (agent.goal === 'keywords' && agent.keywords.length) {
      const low = snap.text.toLowerCase();
      const hits = agent.keywords
        .map((kw) => ({ kw, c: low.split(kw.toLowerCase()).length - 1 }))
        .filter((h) => h.c > 0)
        .map((h) => `“${h.kw}” ×${h.c}`);
      agent.log('ok', 'filter.keyword', `${tab.title} · ${hits.join(' · ') || 'no keyword hits'}`);
    } else {
      agent.log('ok', 'extract.text', `${tab.title} · ${snap.text.length} chars read`);
    }
    if (snap.elements.length) {
      const e = snap.elements[0];
      agent.log('act', 'browser_snapshot', `refs ready · first ${e.ref} <${e.tag}> “${String(e.text).slice(0, 40)}”`);
    }

    tab.text = snap.text.slice(0, 1400) || 'No readable text found on this page.';
    tab.progress = 100;
    tab.status = 'done';
  }
}

module.exports = { AgentManager, Agent, AgentTab, extractUrls, extractKeywords, goalFor };
