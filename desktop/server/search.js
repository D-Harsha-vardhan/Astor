/**
 * Web search for Astor (no API key needed).
 *
 * Tries DuckDuckGo's lightweight HTML endpoint first, then falls back
 * to Bing HTML. Both are parsed into real result links that agents
 * can fetch and snapshot. If a provider blocks the request (captcha
 * page), the fallback keeps search working instead of failing silently.
 */
'use strict';

const DDG_BASE = 'https://html.duckduckgo.com/html/?q=';
const BING_BASE = 'https://www.bing.com/search?q=';

function clean(s) {
  return String(s || '')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&#39;|&apos;/g, "'")
    .replace(/&#x27;/gi, "'")
    .replace(/&quot;/g, '"')
    .replace(/\s+/g, ' ')
    .trim();
}

function decodeRedirect(href) {
  href = String(href || '').replace(/&amp;/g, '&');
  if (href.includes('uddg=')) {
    try {
      const qs = new URL(href, 'https://duckduckgo.com').searchParams;
      const v = qs.get('uddg');
      if (v) return decodeURIComponent(v);
    } catch { /* fall through */ }
  }
  if (href.startsWith('//')) href = 'https:' + href;
  // Bing wraps result links in /ck/a?...&u=a1<base64url> — unwrap to the real URL.
  if (href.includes('/ck/a')) {
    try {
      const qs = new URL(href, 'https://www.bing.com').searchParams;
      const u = qs.get('u') || '';
      if (u.startsWith('a1')) {
        const b64 = u.slice(2).replace(/-/g, '+').replace(/_/g, '/');
        const decoded = Buffer.from(b64, 'base64').toString('utf8');
        if (decoded.startsWith('http')) return decoded;
      }
    } catch { /* fall through */ }
  }
  return href;
}

function parseDdg(html, limit = 8) {
  const results = [];
  const anchorRe = /<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g;
  const snippetRe = /<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>([\s\S]*?)<\/a>/g;
  const snippets = [...String(html || '').matchAll(snippetRe)].map((m) => clean(m[1]));
  let i = 0;
  for (const m of String(html || '').matchAll(anchorRe)) {
    if (results.length >= limit) break;
    const url = decodeRedirect(m[1]);
    const title = clean(m[2]);
    if (url.startsWith('http') && title) {
      results.push({ title, url, snippet: snippets[i] || '', source: 'DuckDuckGo' });
    }
    i++;
  }
  return results;
}

function parseBing(html, limit = 8) {
  const results = [];
  const blocks = String(html || '').split(/<li class="b_algo"[^>]*>/).slice(1);
  for (const block of blocks) {
    if (results.length >= limit) break;
    const titleM = block.match(/<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/);
    if (!titleM) continue;
    const url = decodeRedirect(titleM[1]);
    const title = clean(titleM[2]);
    const snipM = block.match(/<p[^>]*>([\s\S]*?)<\/p>/);
    if (url.startsWith('http') && title) {
      results.push({ title, url, snippet: snipM ? clean(snipM[1]) : '', source: 'Bing' });
    }
  }
  return results;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function search(query, fetchFn, limit = 8) {
  const attempts = [];
  // DuckDuckGo intermittently serves a captcha page instead of results,
  // so retry it once before falling back to Bing.
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const r = await fetchFn(DDG_BASE + encodeURIComponent(query));
      const results = parseDdg(r.html, limit);
      if (results.length) return { results, source: 'DuckDuckGo' };
      attempts.push('DuckDuckGo returned no results');
    } catch (e) {
      attempts.push('DuckDuckGo error: ' + (e && e.message || e));
    }
    if (attempt === 0) await sleep(900);
  }
  try {
    const r = await fetchFn(BING_BASE + encodeURIComponent(query));
    const results = parseBing(r.html, limit);
    if (results.length) return { results, source: 'Bing' };
    attempts.push('Bing returned no results');
  } catch (e) {
    attempts.push('Bing error: ' + (e && e.message || e));
  }
  return { results: [], source: 'none', error: attempts.join('; ') };
}

module.exports = { search, parseDdg, parseBing, DDG_BASE, BING_BASE };
