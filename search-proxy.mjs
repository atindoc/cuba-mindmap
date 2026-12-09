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
    return sendJSON(response, 200, { service: 'cuba-search', status: 'ready', engines: [...ENGINES] }, origin);
  }
  if (url.pathname !== '/api/search') return sendJSON(response, 404, { error: 'not_found' }, origin);

  const forwarded = TRUST_PROXY
    ? String(request.headers['x-forwarded-for'] || '').split(',')[0].trim()
    : '';
  const ip = forwarded || request.socket.remoteAddress || 'unknown';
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
