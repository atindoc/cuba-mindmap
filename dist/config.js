// Search proxy for the static build. GitHub Pages cannot run /api/search, so
// deploy search-proxy.mjs on a small host and point this at it, for example:
// window.CUBA_SEARCH_API = 'https://search.gohhip.cn/api/search';
// Leave it empty to keep the Wikipedia fallback plus the "在 Bing 打开" link.
window.CUBA_SEARCH_API = '';
