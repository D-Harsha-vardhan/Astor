/**
 * Turn raw HTML into a small snapshot an AI agent can read and act on.
 * JS port of astor/snapshot.py (no dependencies): title, readable text,
 * numbered element refs (e1, e2, ...), and prices found on the page.
 */
'use strict';

const SKIP_TAGS = new Set(['script', 'style', 'noscript', 'svg', 'nav', 'footer', 'header', 'form']);
const INTERACTIVE_TAGS = new Set(['a', 'button', 'input', 'select', 'textarea']);
const BLOCK_TAGS = new Set(['h1', 'h2', 'h3', 'h4', 'p', 'li', 'td', 'th']);
const MAX_TEXT_CHARS = 12000;
const PRICE_RE = /(?:₹|Rs\.?|\$|€|£)\s?[\d,]+(?:\.\d{1,2})?/g;

// --- tiny HTML tokenizer/parser (good enough for snapshot extraction) --
function tokenize(html) {
  const tokens = [];
  const re = /<!--[\s\S]*?-->|<![^>]*>|<\/?[a-zA-Z][^>]*>|[^<]+/g;
  let m;
  while ((m = re.exec(html)) !== null) tokens.push(m[0]);
  return tokens;
}

function parseTag(token) {
  const m = token.match(/^<\s*(\/?)\s*([a-zA-Z][a-zA-Z0-9-]*)([\s\S]*?)\/?>$/);
  if (!m) return null;
  const closing = m[1] === '/';
  const name = m[2].toLowerCase();
  const attrStr = m[3] || '';
  const attrs = {};
  const attrRe = /([a-zA-Z_:][a-zA-Z0-9_:.-]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
  let a;
  while ((a = attrRe.exec(attrStr)) !== null) {
    attrs[a[1].toLowerCase()] = a[2] ?? a[3] ?? a[4] ?? '';
  }
  return { closing, name, attrs };
}

function decodeEntities(s) {
  return s
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;/g, "'")
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(parseInt(n, 10)))
    .replace(/&#x([0-9a-fA-F]+);/g, (_, n) => String.fromCodePoint(parseInt(n, 16)));
}

function clean(s) {
  return decodeEntities(s).replace(/\s+/g, ' ').trim();
}

function snapshotFromHtml(html, url) {
  const tokens = tokenize(html || '');
  let title = '';
  const elements = [];
  const chunks = [];
  const stack = []; // {name, textParts, isBlock, isSkip, isInteractive, attrs}
  let skipDepth = 0;

  function finishNode(node) {
    const text = clean(node.textParts.join(' '));
    if (node.name === 'title' && !title) title = text;
    if (node.isBlock && !node.inSkip && text.length >= 3) {
      const prefix = node.name.startsWith('h') ? '#'.repeat(parseInt(node.name[1], 10)) + ' ' : '';
      chunks.push(prefix + text);
    }
    if (node.isInteractive) {
      const t = text || node.attrs['aria-label'] || node.attrs.value || '';
      const hidden = node.name === 'input' && (node.attrs.type === 'hidden' || node.attrs.type === 'submit');
      if (!hidden && !('disabled' in node.attrs) && (t || node.name === 'input')) {
        elements.push({
          ref: 'e' + (elements.length + 1),
          tag: node.name,
          text: t.slice(0, 120),
          href: node.name === 'a' ? (node.attrs.href || '') : '',
        });
      }
    }
    // bubble text up to parent
    if (stack.length) stack[stack.length - 1].textParts.push(node.textParts.join(' '));
  }

  for (const tok of tokens) {
    if (tok.startsWith('<!--') || tok.startsWith('<!')) continue;
    if (tok.startsWith('<')) {
      const tag = parseTag(tok);
      if (!tag) continue;
      if (tag.closing) {
        // pop up to and including the matching open tag
        for (let i = stack.length - 1; i >= 0; i--) {
          if (stack[i].name === tag.name) {
            while (stack.length > i) {
              const node = stack.pop();
              if (node.isSkip) skipDepth--;
              finishNode(node);
            }
            break;
          }
        }
      } else {
        const node = {
          name: tag.name,
          attrs: tag.attrs,
          textParts: [],
          isBlock: BLOCK_TAGS.has(tag.name),
          isSkip: SKIP_TAGS.has(tag.name),
          inSkip: skipDepth > 0,
          isInteractive: INTERACTIVE_TAGS.has(tag.name),
        };
        if (node.isSkip) skipDepth++;
        stack.push(node);
        // void elements close immediately
        if (['input', 'br', 'img', 'hr', 'meta', 'link'].includes(tag.name)) {
          stack.pop();
          if (node.isSkip) skipDepth--;
          finishNode(node);
        }
      }
    } else {
      if (stack.length) stack[stack.length - 1].textParts.push(tok);
    }
  }
  while (stack.length) {
    const node = stack.pop();
    if (node.isSkip) skipDepth--;
    finishNode(node);
  }

  let text = chunks.join('\n');
  if (!text.trim()) {
    // fallback: strip all tags
    text = clean((html || '').replace(/<[^>]+>/g, ' '));
  }
  const truncated = text.length > MAX_TEXT_CHARS;
  if (truncated) text = text.slice(0, MAX_TEXT_CHARS);

  const prices = [...new Set(text.match(PRICE_RE) || [])].slice(0, 20);

  return {
    url,
    title,
    text,
    elements,
    prices,
    truncated,
    toDict() {
      return {
        url: this.url,
        title: this.title,
        text: this.text,
        elements: this.elements,
        prices_found: this.prices,
        truncated: this.truncated,
      };
    },
  };
}

const BOT_CHECK_MARKERS = ['just a moment', 'verify you are human', 'checking your browser', 'please complete the challenge', 'are you a robot'];

function looksLikeBotCheck(title, text) {
  const head = (String(title || '') + ' ' + String(text || '').slice(0, 300)).toLowerCase();
  return BOT_CHECK_MARKERS.some((m) => head.includes(m));
}

module.exports = { snapshotFromHtml, looksLikeBotCheck };
