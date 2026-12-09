#!/usr/bin/env node
// Standalone search proxy for the static Cuba demo.
//
// The online build (https://cuba.gohhip.cn) is served by GitHub Pages, which
// cannot run server-side code. Run this script on any small always-on host and
// point dist/config.js at it:
//
//   node search-proxy.mjs            # listens on 8788
//   PORT=9000 node search-proxy.mjs
//   CUBA_ALLOW_ORIGIN=https://cuba.gohhip.cn node search-proxy.mjs
//
// Then put a reverse proxy (Caddy, Nginx) in front so the browser sees
// https://search.example.com/api/search. Set CUBA_TRUST_PROXY=1 behind that
// proxy so the per-IP rate limit reads X-Forwarded-For instead of 127.0.0.1.
// No dependencies, Node 18+.

import { createServer } from 'node:http';
import { lookup } from 'node:dns/promises';
import { isIP } from 'node:net';

const PORT = Number(process.env.PORT || 8788);
const HOST = process.env.HOST || '0.0.0.0';
const CACHE_TTL = Number(process.env.CUBA_CACHE_TTL || 5 * 60 * 1000);
const CACHE_LIMIT = 200;
const RATE_LIMIT = Number(process.env.CUBA_RATE_LIMIT || 40); // requests per minute per IP
const TRUST_PROXY = process.env.CUBA_TRUST_PROXY === '1';
const ALLOWED_ORIGINS = (process.env.CUBA_ALLOW_ORIGIN || '')
  .split(',').map(value => value.trim()).filter(Boolean);

const USER_AGENT = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36';
const ENGINES = new Set(['bing', 'duckduckgo']);

const cache = new Map();
const hits = new Map();

function originAllowed(origin) {
  if (!origin) return false;
  if (ALLOWED_ORIGINS.includes('*')) return true;
  if (ALLOWED_ORIGINS.includes(origin)) return true;
  try {
    const { hostname } = new URL(origin);
    return hostname === 'cuba.gohhip.cn' || hostname === 'localhost' || hostname === '127.0.0.1';
  } catch { return false; }
}

function corsHeaders(origin) {
  if (!originAllowed(origin)) return {};
  return {
    'Access-Control-Allow-Origin': ALLOWED_ORIGINS.includes('*') ? '*' : origin,
    'Access-Control-Allow-Methods': 'GET, OPTIONS',
    'Access-Control-Allow-Headers': 'Accept',
    'Access-Control-Max-Age': '86400',
    Vary: 'Origin',
  };
}

function sendJSON(response, status, payload, origin) {
  const body = Buffer.from(JSON.stringify(payload));
  response.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': body.length,
    'Cache-Control': status === 200 ? 'public, max-age=120' : 'no-store',
    ...corsHeaders(origin),
  });
  response.end(body);
}

function isWebURL(value) {
  try {
    const url = new URL(value);
    return (url.protocol === 'http:' || url.protocol === 'https:') && Boolean(url.hostname);
  } catch { return false; }
}

// Bing wraps result links as /ck/a?u=a1<base64url>; unwrap so the browser
// stores the destination instead of a redirect that may expire.
function unwrapBingURL(value) {
  try {
    const url = new URL(value);
    if (!/(^|\.)bing\.com$/i.test(url.hostname) || !/^\/ck\/a\/?$/i.test(url.pathname)) return value;
    const encoded = url.searchParams.get('u');
    if (encoded?.startsWith('a1')) {
      const decoded = Buffer.from(encoded.slice(2).replace(/-/g, '+').replace(/_/g, '/'), 'base64').toString('utf8');
      if (isWebURL(decoded)) return decoded;
    }
    const direct = url.searchParams.get('rurl') || url.searchParams.get('url');
    if (direct && isWebURL(direct)) return direct;
  } catch { /* Keep the original value when it is not URL-shaped. */ }
  return value;
}

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', '#39': "'" };
function decodeEntities(text) {
  return text.replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (match, code) => {
    if (code[0] === '#') {
      const point = code[1].toLowerCase() === 'x' ? parseInt(code.slice(2), 16) : parseInt(code.slice(1), 10);
      return Number.isFinite(point) ? String.fromCodePoint(point) : match;
    }
    return ENTITIES[code.toLowerCase()] ?? match;
  });
}

const stripTags = text => decodeEntities(text.replace(/<[^>]*>/g, ' ')).replace(/\s+/g, ' ').trim();

async function readText(url, accept) {
  const response = await fetch(url, {
    headers: { 'user-agent': USER_AGENT, accept, 'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8' },
    redirect: 'follow',
    signal: AbortSignal.timeout(9000),
  });
  if (!response.ok) throw new Error(`upstream ${response.status}`);
  const body = await response.text();
  return body.slice(0, 2_000_000);
}

function result(url, title, text = '') {
  const link = unwrapBingURL(String(url || '').trim());
  const name = stripTags(String(title || ''));
  if (!name || !isWebURL(link)) return null;
  return { url: link, title: name.slice(0, 220), text: stripTags(String(text || '')).slice(0, 600) };
}

function bingRSS(xml) {
  return [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].map(([, item]) => {
    const field = tag => item.match(new RegExp(`<${tag}>([\\s\\S]*?)</${tag}>`))?.[1] ?? '';
    const title = field('title').replace(/^<!\[CDATA\[([\s\S]*?)\]\]>$/, '$1');
    return result(field('link'), title, field('description'));
  }).filter(Boolean);
}

function bingHTML(html) {
  const rows = [];
  const anchors = html.matchAll(/<h2[^>]*>[\s\S]{0,80}?<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi);
  for (const [, href, title] of anchors) {
    const item = result(decodeEntities(href), title);
    if (item) rows.push(item);
    if (rows.length >= 15) break;
  }
  return rows;
}

function duckResults(html) {
  const rows = [];
  const anchors = html.matchAll(/<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi);
  for (const [, href, title] of anchors) {
    let link = decodeEntities(href);
    try {
      const url = new URL(link, 'https://duckduckgo.com');
      link = url.searchParams.get('uddg') || url.href;
    } catch { /* Keep the raw href. */ }
    const item = result(link, title);
    if (item) rows.push(item);
    if (rows.length >= 15) break;
  }
  return rows;
}

async function search(term, engine) {
  const query = new URLSearchParams({ q: term });
  if (engine === 'bing') {
    const base = 'https://cn.bing.com/search?' + query;
    try {
      const results = bingRSS(await readText(base + '&format=rss', 'application/rss+xml, application/xml'));
      if (results.length) return results;
    } catch { /* Fall back to the HTML page. */ }
    return bingHTML(await readText(base, 'text/html'));
  }
  return duckResults(await readText('https://html.duckduckgo.com/html/?' + query, 'text/html'));
}

function rateLimited(ip) {
  const now = Date.now();
  const window = Math.floor(now / 60_000);
  const entry = hits.get(ip);
  if (!entry || entry.window !== window) {
    hits.set(ip, { window, count: 1 });
    if (hits.size > 5000) hits.clear();
    return false;
  }
  entry.count += 1;
  return entry.count > RATE_LIMIT;
}

function cached(key) {
  const entry = cache.get(key);
  if (!entry || Date.now() - entry.at > CACHE_TTL) return null;
  return entry.results;
}

function store(key, results) {
  cache.set(key, { at: Date.now(), results });
  if (cache.size > CACHE_LIMIT) cache.delete(cache.keys().next().value);
}

// ---------------------------------------------------------------------------
// Reader mode
//
// Many news sites send X-Frame-Options / frame-ancestors, so embedding them in
// the narrow panel shows a blank security error. /api/reader fetches the page,
// strips its chrome and scripts, rewrites links and images, and returns a small
// JSON document the static client can render and keep browsing inside.

const READER_LIMIT = 1_600_000;
const IMAGE_LIMIT = 8_000_000;
const READER_TIMEOUT = 15_000;
const READER_DROP = new Set([
  'script', 'style', 'link', 'meta', 'base', 'iframe', 'frame', 'frameset', 'object', 'embed',
  'form', 'input', 'select', 'textarea', 'button', 'nav', 'footer', 'aside', 'noscript',
  'template', 'svg', 'canvas', 'dialog', 'menu', 'video', 'audio', 'source', 'track', 'map', 'area',
]);
const READER_VOID = new Set([
  'br', 'hr', 'img', 'wbr', 'source', 'track', 'area', 'col', 'embed', 'input', 'link', 'meta', 'base', 'param',
]);
// Containers whose class/id gives them away as site chrome rather than content.
const READER_NOISE = /(?:^|[\s_-])(nav|navbar|navigation|menu|sidebar|aside|footer|breadcrumb|share|sharing|social|related|recommend|popular|cookie|consent|banner|advert|advertisement|promo|popup|modal|overlay|newsletter|subscribe|comments?|toolbar|pagination|pager|skip-link|interlanguage|mw-editsection)(?:$|[\s_-])|vector-(?:menu|tabs|dropdown|pinnable|sticky|page-tools|appearance|user|language|search|header|column-(?:start|end)|toc-landmark|body-before-content)/i;
const IMAGE_TYPES = new Set([
  'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/avif', 'image/bmp', 'image/x-icon', 'image/vnd.microsoft.icon',
  // SVGs are served with `default-src 'none'; sandbox`, so even when a page is
  // opened directly the file cannot run script or pull in remote resources.
  'image/svg+xml',
]);

function privateAddress(address) {
  if (isIP(address) === 4) {
    const [a, b] = address.split('.').map(Number);
    return a === 0 || a === 10 || a === 127 || (a === 169 && b === 254) ||
      (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
      (a === 100 && b >= 64 && b <= 127) || a >= 224;
  }
  if (isIP(address) === 6) {
    const value = address.toLowerCase();
    if (value === '::' || value === '::1') return true;
    if (/^fe[89ab]/.test(value) || value.startsWith('fc') || value.startsWith('fd')) return true;
    const mapped = value.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
    return mapped ? privateAddress(mapped[1]) : false;
  }
  return true;
}

// Only public http(s) destinations, checked again after every redirect.
async function publicURL(value) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return null;
  const host = url.hostname.toLowerCase().replace(/\.$/, '');
  if (!host || host === 'localhost' || host.endsWith('.localhost') || host.endsWith('.local') || host.endsWith('.internal')) return null;
  if (isIP(host) && privateAddress(host)) return null;
  try {
    const addresses = await lookup(host, { all: true });
    if (!addresses.length || addresses.some(item => privateAddress(item.address))) return null;
  } catch { return null; }
  return url;
}

async function fetchFollowing(url) {
  let current = await publicURL(url);
  if (!current) throw new Error('blocked_url');
  for (let hop = 0; hop < 5; hop++) {
    const response = await fetch(current, {
      headers: {
        'user-agent': USER_AGENT,
        accept: 'text/html,application/xhtml+xml;q=0.9,*/*;q=0.5',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
      },
      redirect: 'manual',
      signal: AbortSignal.timeout(READER_TIMEOUT),
    });
    if ([301, 302, 303, 307, 308].includes(response.status)) {
      const location = response.headers.get('location');
      response.body?.cancel().catch(() => {});
      if (!location) throw new Error('bad_redirect');
      current = await publicURL(new URL(location, current).href);
      if (!current) throw new Error('blocked_redirect');
      continue;
    }
    return { response, url: current };
  }
  throw new Error('too_many_redirects');
}

async function readLimited(response, limit) {
  const reader = response.body?.getReader();
  if (!reader) return { text: '', truncated: false };
  const chunks = [];
  let size = 0;
  let truncated = false;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const chunk = Buffer.from(value);
    if (size + chunk.length > limit) {
      chunks.push(chunk.subarray(0, Math.max(0, limit - size)));
      truncated = true;
      await reader.cancel().catch(() => {});
      break;
    }
    chunks.push(chunk);
    size += chunk.length;
  }
  const buffer = Buffer.concat(chunks);
  const header = response.headers.get('content-type') || '';
  let charset = header.match(/charset\s*=\s*["']?([\w-]+)/i)?.[1];
  if (!charset) {
    const head = buffer.subarray(0, 4096).toString('latin1');
    charset = head.match(/<meta[^>]+charset\s*=\s*["']?([\w-]+)/i)?.[1];
  }
  charset = String(charset || 'utf-8').toLowerCase();
  if (charset === 'gb2312' || charset === 'gbk') charset = 'gb18030';
  let text;
  try { text = new TextDecoder(charset).decode(buffer); }
  catch { text = new TextDecoder('utf-8').decode(buffer); }
  return { text, truncated };
}

function readerAttributes(token) {
  const attributes = new Map();
  const body = token.replace(/^<\/?\s*[a-zA-Z][\w:-]*/, '').replace(/\/?>$/, '');
  for (const match of body.matchAll(/([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) {
    attributes.set(match[1].toLowerCase(), match[2] ?? match[3] ?? match[4] ?? '');
  }
  return attributes;
}

function absoluteURL(value, base) {
  try {
    const url = new URL(String(value || '').trim(), base);
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : '';
  } catch { return ''; }
}

function readerHTML(html, pageURL, assetBase) {
  let skip = [];
  let skipped = 0;
  let output = '';
  let cursor = 0;
  for (const match of html.matchAll(/<!--[\s\S]*?-->|<\/?[a-zA-Z][^>]*>/g)) {
    const preceding = html.slice(cursor, match.index);
    cursor = match.index + match[0].length;
    const token = match[0];
    if (token.startsWith('<!--')) continue;
    const closing = /^<\//.test(token);
    const name = token.match(/^<\/?\s*([a-zA-Z][\w:-]*)/)?.[1]?.toLowerCase();
    if (!name) continue;

    if (skip.length) {
      // Do not let one unclosed <nav>/<aside> swallow the rest of the article.
      skipped += token.length;
      if (skipped > 400_000) skip = [];
      else if (closing && skip.at(-1) === name) skip.pop();
      else if (!closing && skip.at(-1) === name) skip.push(name);
      continue;
    }
    output += preceding;
    if (!closing && READER_DROP.has(name)) {
      if (!READER_VOID.has(name)) skip.push(name);
      continue;
    }
    if (closing) {
      if (!READER_VOID.has(name)) output += `</${name}>`;
      continue;
    }

    const attributes = readerAttributes(token);
    const chrome = !READER_VOID.has(name) && name !== 'article' && name !== 'main' && name !== 'body' &&
      READER_NOISE.test(`${attributes.get('class') || ''} ${attributes.get('id') || ''}`);
    if (chrome) {
      skip.push(name);
      continue;
    }
    if (name === 'a') {
      const href = absoluteURL(attributes.get('href'), pageURL);
      output += href
        ? `<a href="${escapeAttribute(href)}" rel="noopener noreferrer">`
        : '<a>';
      continue;
    }
    if (name === 'img') {
      const candidate = attributes.get('data-src') || attributes.get('data-original') ||
        attributes.get('data-lazy-src') || attributes.get('data-actualsrc') || attributes.get('src');
      const source = absoluteURL(candidate, pageURL);
      if (!source) continue;
      if (source.startsWith('data:image/')) {
        if (source.length <= 300_000) output += `<img src="${escapeAttribute(source)}" alt="${escapeAttribute(attributes.get('alt') || '')}">`;
        continue;
      }
      const alt = escapeAttribute(attributes.get('alt') || attributes.get('title') || '');
      output += `<img src="${escapeAttribute(assetBase + '/api/image?url=' + encodeURIComponent(source))}" alt="${alt}" loading="lazy">`;
      continue;
    }
    if (name === 'br' || name === 'hr' || name === 'wbr') {
      output += `<${name}>`;
      continue;
    }

    let kept = '';
    for (const [key, value] of attributes) {
      if (key === 'colspan' || key === 'rowspan' || key === 'span' || key === 'datetime' || key === 'cite' ||
          key === 'lang' || key === 'dir' || (key === 'title' && name !== 'div' && name !== 'span')) {
        kept += ` ${key}="${escapeAttribute(value)}"`;
      }
    }
    output += `<${name}${kept}>`;
  }
  if (!skip.length) output += html.slice(cursor);
  return output;
}

function escapeAttribute(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

const plainLength = html => stripTags(html).replace(/\s+/g, '').length;

// Home pages put far more text in menus and teaser lists than in any one
// article, so prefer the biggest <article>/<main> when it holds most of the
// text; otherwise keep the whole body and let the tag filter do its work.
function contentRoot(body) {
  let best = '';
  let bestLength = 0;
  const bodyLength = plainLength(body);
  for (const tag of ['article', 'main']) {
    const pattern = new RegExp(`<${tag}\\b`, 'gi');
    for (const match of body.matchAll(pattern)) {
      const start = match.index;
      const end = matchingClose(body, tag, start + match[0].length);
      if (end < 0) continue;
      const segment = body.slice(start, end);
      const length = plainLength(segment);
      if (length > bestLength) { best = segment; bestLength = length; }
    }
  }
  return bestLength >= 400 && bestLength >= bodyLength * .4 ? best : body;
}

function matchingClose(html, tag, from) {
  const pattern = new RegExp(`<(/?)${tag}\\b`, 'gi');
  pattern.lastIndex = from;
  let depth = 1;
  for (let match = pattern.exec(html); match; match = pattern.exec(html)) {
    depth += match[1] ? -1 : 1;
    if (!depth) {
      const close = html.indexOf('>', match.index);
      return close < 0 ? -1 : close + 1;
    }
  }
  return -1;
}

function readerDocument(html, pageURL, assetBase) {
  const title = stripTags(html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] ?? '').slice(0, 200);
  const body = html.match(/<body[^>]*>([\s\S]*)<\/body>/i)?.[1] ?? html;
  return { title, html: readerHTML(contentRoot(body), pageURL, assetBase) };
}

async function readerPage(url, assetBase) {
  const { response, url: finalURL } = await fetchFollowing(url);
  if (!response.ok) throw new Error(`upstream_${response.status}`);
  const type = (response.headers.get('content-type') || '').toLowerCase();
  if (!type.includes('text/html') && !type.includes('application/xhtml')) {
    response.body?.cancel().catch(() => {});
    return { url: finalURL.href, title: finalURL.hostname, html: '', blocked: 'not_html' };
  }
  const { text, truncated } = await readLimited(response, READER_LIMIT);
  const document = readerDocument(text, finalURL.href, assetBase);
  return { url: finalURL.href, title: document.title || finalURL.hostname, html: document.html, truncated };
}

function imageResponse(response, upstream) {
  response.writeHead(200, {
    'Content-Type': upstream.type,
    'Content-Length': upstream.body.length,
    'Cache-Control': 'public, max-age=600',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'none'; sandbox",
  });
  response.end(upstream.body);
}

async function fetchImage(value) {
  const url = await publicURL(value);
  if (!url) return null;
  const response = await fetch(url, {
    headers: {
      'user-agent': USER_AGENT,
      accept: 'image/avif,image/webp,image/png,image/*;q=0.8,*/*;q=0.5',
      referer: url.origin + '/',
    },
    redirect: 'follow',
    signal: AbortSignal.timeout(12_000),
  });
  if (!response.ok) { response.body?.cancel().catch(() => {}); return null; }
  const type = (response.headers.get('content-type') || '').toLowerCase().split(';')[0].trim();
  if (!IMAGE_TYPES.has(type)) { response.body?.cancel().catch(() => {}); return null; }
  if (Number(response.headers.get('content-length') || 0) > IMAGE_LIMIT) {
    response.body?.cancel().catch(() => {});
    return null;
  }
  const body = Buffer.from(await response.arrayBuffer());
  if (body.length > IMAGE_LIMIT) return null;
  return { type, body };
}

const server = createServer(async (request, response) => {
  const origin = request.headers.origin;
  const url = new URL(request.url, `http://${request.headers.host || 'localhost'}`);

  if (request.method === 'OPTIONS') {
    if (!originAllowed(origin)) return sendJSON(response, 403, { error: 'origin_not_allowed' }, origin);
    response.writeHead(204, corsHeaders(origin));
    return response.end();
  }
  if (request.method !== 'GET') return sendJSON(response, 405, { error: 'method_not_allowed' }, origin);

  if (url.pathname === '/api/health') {
    return sendJSON(response, 200, {
      service: 'cuba-search', status: 'ready', engines: [...ENGINES], reader: true,
    }, origin);
  }

  const forwarded = TRUST_PROXY
    ? String(request.headers['x-forwarded-for'] || '').split(',')[0].trim()
    : '';
  const ip = forwarded || request.socket.remoteAddress || 'unknown';

  if (url.pathname === '/api/image') {
    // Images are fetched by plain <img> tags, so no CORS headers are required.
    const target = url.searchParams.get('url') || '';
    if (!isWebURL(target)) {
      response.writeHead(400, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' });
      return response.end();
    }
    try {
      const upstream = await fetchImage(target);
      if (!upstream) {
        response.writeHead(404, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' });
        return response.end();
      }
      return imageResponse(response, upstream);
    } catch {
      response.writeHead(502, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' });
      return response.end();
    }
  }

  if (url.pathname === '/api/page') {
    if (rateLimited(ip)) return sendJSON(response, 429, { error: 'too_many_requests' }, origin);
    const target = (url.searchParams.get('url') || '').trim().slice(0, 4000);
    if (!isWebURL(target)) return sendJSON(response, 400, { error: 'bad_url' }, origin);
    const proto = TRUST_PROXY
      ? String(request.headers['x-forwarded-proto'] || 'https').split(',')[0].trim()
      : (request.socket.encrypted ? 'https' : 'http');
    const host = String(request.headers['x-forwarded-host'] || request.headers.host || '')
      .split(',')[0].trim().replace(/[^\w.:[\]-]/g, '');
    const assetBase = host ? `${proto}://${host}` : '';
    try {
      const page = await readerPage(target, assetBase);
      return sendJSON(response, 200, page, origin);
    } catch {
      return sendJSON(response, 502, { error: 'page_unavailable', url: target }, origin);
    }
  }

  if (url.pathname !== '/api/search') return sendJSON(response, 404, { error: 'not_found' }, origin);

  if (rateLimited(ip)) return sendJSON(response, 429, { error: 'too_many_requests' }, origin);

  const term = (url.searchParams.get('q') || '').trim().slice(0, 180);
  const engine = url.searchParams.get('engine') || 'bing';
  if (!ENGINES.has(engine)) return sendJSON(response, 400, { error: 'unknown_engine' }, origin);
  if (!term) return sendJSON(response, 200, { engine, results: [] }, origin);

  const key = `${engine}:${term.toLowerCase()}`;
  const hit = cached(key);
  if (hit) return sendJSON(response, 200, { engine, results: hit, cached: true }, origin);

  try {
    const results = (await search(term, engine)).slice(0, 15);
    if (!results.length) return sendJSON(response, 503, { engine, results: [], error: 'no_readable_results' }, origin);
    store(key, results);
    return sendJSON(response, 200, { engine, results }, origin);
  } catch {
    return sendJSON(response, 502, { engine, results: [], error: 'provider_unavailable' }, origin);
  }
});

server.listen(PORT, HOST, () => {
  console.log(`cuba search proxy: http://${HOST}:${PORT}/api/search`);
});
