// Search proxy for the static build. GitHub Pages cannot run /api/search, so
// search-proxy.mjs runs at https://search.gohhip.cn and nginx exposes it over
// HTTPS. Set this to '' to fall back to Wikipedia plus the "在 Bing 打开" link.
window.CUBA_SEARCH_API = 'https://search.gohhip.cn/api/search';
