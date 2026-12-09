"""Run Cuba with a native browser pane in the same window."""

import base64
import io
import json
import mimetypes
import os
import subprocess
import threading
import time
import uuid
import re
import sys
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

# WebKitGTK's zero-copy DMA-BUF renderer leaves ghost frames of moving
# elements on Wayland with HiDPI/fractional-scaled outputs (seen here on
# amdgpu at 1.25x). The shared-memory renderer repaints correctly. A normal
# browser, like the online edition runs in, never takes this path. Override
# with WEBKIT_DISABLE_DMABUF_RENDERER=0 to try the accelerated renderer again.
os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")

try:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2
except (ImportError, ValueError) as error:
    sys.exit(f"cuba needs PyGObject, GTK 3 and WebKitGTK 4.1 ({error})")


ASSETS = Path(__file__).resolve().with_name("dist")
APP_URI = (ASSETS / "index.html").as_uri()
APP_DATA = Path(GLib.get_user_data_dir()) / "cuba"
PUBLISHER_STREAM = re.compile(r"https://media\.bjnews\.com\.cn/video/[^\s?#]+\.(?:m3u8|mp4)(?:\?[^\s#]*)?")


# Search engines often put the original video URL in result metadata instead
# of the draggable thumbnail or its link to the search engine's player.
BROWSER_DRAG = r"""
document.addEventListener('dragstart', event => {
  const transfer = event.dataTransfer;
  const target = event.target;
  if (!event.isTrusted || !(target instanceof Element) || !transfer) return;
  const send = payload => window.webkit.messageHandlers.cubaBrowserDrag.postMessage(JSON.stringify(payload));
  send(null);
  const absolute = value => {
    try {
      const url = value && new URL(value, location.href);
      return url && /^https?:$/.test(url.protocol) ? url.href : '';
    } catch { return ''; }
  };
  const publisherURL = value => {
    const original = absolute(value);
    if (!original) return '';
    const link = new URL(original);
    if (!/(^|\.)bing\.com$/.test(link.hostname)) return original;
    const encoded = link.searchParams.get('u');
    if (encoded?.startsWith('a1')) {
      try { return absolute(atob(encoded.slice(2).replace(/-/g, '+').replace(/_/g, '/'))); }
      catch { return ''; }
    }
    return absolute(link.searchParams.get('rurl') || link.searchParams.get('url')) || original;
  };
  let image = target.closest('img') || target.querySelector('img');
  const video = target.closest('video') || target.querySelector('video');
  const link = target.closest('a[href]');
  let poster = absolute(image?.currentSrc || image?.getAttribute('src') || video?.poster);
  const direct = absolute(video?.currentSrc || video?.getAttribute('src') || video?.querySelector('source')?.src);
  let url = direct, source = location.href, title = image?.alt || document.title, page = false, info;
  if (/(^|\.)bing\.com$/.test(location.hostname)) {
    const result = target.closest('[id^="mc_vtvc_video"], .mc_vtvc') || target.closest('.b_algo, .vrh');
    const thumbnail = image || result?.querySelector('img[data-src-hq], img');
    const videoPoster = absolute(thumbnail?.getAttribute('data-src-hq') || thumbnail?.currentSrc ||
      thumbnail?.getAttribute('data-src') || thumbnail?.getAttribute('src')) || poster;
    const videoData = target.closest('[vrhm]') || result?.querySelector('[vrhm]');
    let metadata = {};
    try { metadata = JSON.parse(videoData?.getAttribute('vrhm') || '{}') || {}; }
    catch { /* The result heading can still provide the publisher URL. */ }
    const heading = result?.querySelector('h2 a[href], h3 a[href]');
    const videoTitle = result?.querySelector('.mc_vtvc_title, .mc_vtvc_t, [data-video-title]');
    const publisher = publisherURL(metadata.murl || metadata.rurl || metadata.purl || heading?.href || link?.href);
    const newsVideo = /^https:\/\/(?:www\.)?bjnews\.com\.cn\/detail\/\d+\.html(?:[?#]|$)/i.test(publisher)
      && /视频/.test(heading?.textContent || image?.alt || '');
    const videoResult = videoData || target.closest('[data-videoid], .b_video, .b_vid, .vrh, .vthumb') ||
      /(?:[=?]|%3a)OVP[.:%]|\/videos\/(?:riverview|watch)\//i.test(videoPoster + ' ' + (link?.href || ''));
    if (publisher && (newsVideo || videoResult)) {
      // Bing can expose a short hover preview as a video element. Prefer the publisher.
      url = source = publisher;
      image = thumbnail;
      poster = videoPoster;
      title = metadata.vt || videoTitle?.textContent?.trim() || heading?.textContent?.trim() || title;
      const blocks = [...(result?.querySelectorAll('.mc_vtvc_meta_block, [data-video-meta]') || [])];
      const lines = blocks.flatMap(block => block.innerText.split(/\n+/)).map(text => text.trim()).filter(Boolean);
      const meta = result?.querySelector('.mc_vtvc_meta, .b_caption cite');
      if (!lines.length && meta?.innerText) lines.push(...meta.innerText.split(/\n+/));
      const titleStyle = (videoTitle || heading) && getComputedStyle(videoTitle || heading);
      const metaStyle = (blocks[0] || meta) && getComputedStyle(blocks[0] || meta);
      info = { title, lines: [...new Set(lines)], duration: metadata.du || result?.querySelector('.mc_vtvc_length, .vtime')?.textContent?.trim(),
        fontFamily: titleStyle?.fontFamily, titleSize: titleStyle?.fontSize, metaSize: metaStyle?.fontSize,
      };
      page = !/\.(?:mp4|m4v|webm|ogv|mov|m3u8)(?:[?#]|$)/i.test(url);
    } else url = '';
  }
  let payload;
  if (url) {
    const bounds = (image || video)?.getBoundingClientRect();
    payload = { kind: 'video', url, source, page, poster, title, info, width: bounds?.width, height: bounds?.height };
  } else if (image && poster) {
    const { width, height } = image.getBoundingClientRect();
    payload = { kind: 'image', url: poster, source: location.href, width, height, title: image.alt };
    if (image.naturalWidth && width > 0 && height > 0) {
      try {
        const preview = document.createElement('canvas');
        const scale = Math.min(1, 380 / width, 380 / height);
        preview.width = Math.max(1, Math.round(width * scale));
        preview.height = Math.max(1, Math.round(height * scale));
        preview.getContext('2d').drawImage(image, 0, 0, preview.width, preview.height);
        payload.preview = preview.toDataURL('image/jpeg', .84);
      } catch { /* The canvas can preload the public image if the publisher disallows pixel access. */ }
    }
  } else if (link && link.textContent.trim()) {
    url = publisherURL(link.href);
    if (!url) return;
    const result = link.closest('.b_algo, .result, .g');
    const site = result?.querySelector('cite');
    const excerpt = result?.querySelector('.b_caption p, .result__snippet, .VwiC3b');
    const rects = [site, link, excerpt].filter(Boolean).map(element => element.getBoundingClientRect());
    const width = Math.max(...rects.map(rect => rect.right)) - Math.min(...rects.map(rect => rect.left));
    const height = Math.max(...rects.map(rect => rect.bottom)) - Math.min(...rects.map(rect => rect.top));
    const copyStyle = element => {
      if (!element) return null;
      const style = getComputedStyle(element);
      return { color: style.color, fontFamily: style.fontFamily, fontSize: style.fontSize,
        fontWeight: style.fontWeight, fontStyle: style.fontStyle, textDecorationLine: style.textDecorationLine };
    };
    const walker = document.createTreeWalker(link, NodeFilter.SHOW_TEXT);
    const runs = [];
    for (let text = walker.nextNode(); text && runs.length < 64; text = walker.nextNode()) {
      const style = copyStyle(text.parentElement);
      if (style.textDecorationLine === 'none') style.textDecorationLine = getComputedStyle(link).textDecorationLine;
      runs.push({ text: text.nodeValue, ...style });
    }
    payload = { kind: 'web', url, title: link.textContent.trim(), width, height, runs,
      site: site?.textContent?.trim(), siteStyle: copyStyle(site),
      text: excerpt?.textContent?.trim(), excerptStyle: copyStyle(excerpt),
    };
  }
  if (!payload) return;
  const type = payload.kind === 'web' ? 'application/x-cuba-web' : 'application/x-cuba-media';
  transfer.setData(type, JSON.stringify(payload));
  transfer.setData('text/uri-list', payload.url);
  if (payload.kind === 'video') transfer.setData('text/plain', payload.url);
  send(payload);
}, true);
"""


# In the narrow search pane Bing's own masthead, search box and scope bar are
# noise: Cuba already provides the search field, so only the results remain.
BING_STYLE = r"""
#b_header, #sb_form, .b_scopebar, #b_context, #b_footer, #rh_rwm,
#bnp_cookie_banner, .b_cookiebanner { display: none !important; }
html, body { background: #fff !important; overflow-x: hidden !important; }
#b_content { margin: 0 !important; padding: 6px 12px 22px !important; max-width: none !important; }
#b_results { width: auto !important; max-width: none !important; }
#b_results > li { min-width: 0 !important; }
.b_algo { padding: 11px 0 !important; max-width: 100% !important; }
.b_algo h2 { font-size: 17px !important; line-height: 1.32 !important; overflow-wrap: anywhere !important; }
.b_algo .b_caption p, .b_algo .b_lineclamp2, .b_algo .b_lineclamp3,
.b_algo .b_lineclamp4 { font-size: 13.5px !important; }
.b_pag { margin: 10px 0 !important; }
"""


def web_url(value):
    try:
        parts = urlsplit(value)
        return parts.scheme in {"http", "https"} and bool(parts.hostname) and not any(
            ord(char) < 32 for char in value
        )
    except (TypeError, ValueError, AttributeError):
        return False


# Native search: the canvas runs from file://, so it cannot read Bing or
# DuckDuckGo result pages itself. Fetching them here keeps results in the
# in-page sidebar instead of opening a second window.
SEARCH_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def strip_tags(text):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]*>", " ", text))).strip()


def unwrap_bing_url(value):
    try:
        parts = urlsplit(value)
        host = parts.hostname or ""
        if host == "bing.com" or host.endswith(".bing.com"):
            if re.fullmatch(r"/ck/a/?", parts.path):
                encoded = parse_qs(parts.query).get("u", [""])[0]
                if encoded.startswith("a1"):
                    try:
                        decoded = base64.urlsafe_b64decode(encoded[2:] + "=" * (-len(encoded[2:]) % 4))
                        candidate = decoded.decode("utf-8", "replace")
                        if web_url(candidate):
                            return candidate
                    except (ValueError, TypeError):
                        pass
                direct = parse_qs(parts.query).get("rurl") or parse_qs(parts.query).get("url")
                if direct and web_url(direct[0]):
                    return direct[0]
    except (TypeError, ValueError):
        pass
    return value


def search_item(url, title, text=""):
    link = unwrap_bing_url(str(url or "").strip())
    name = strip_tags(str(title or ""))
    if not name or not web_url(link):
        return None
    return {"url": link, "title": name[:220], "text": strip_tags(str(text or ""))[:600]}


def bing_rss(xml):
    results = []
    for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
        def field(tag):
            match = re.search(rf"<{tag}>(.*?)</{tag}>", block, re.S)
            return match.group(1) if match else ""
        item = search_item(
            field("link"),
            re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", field("title"), flags=re.S),
            field("description"),
        )
        if item:
            results.append(item)
    return results


def bing_html(html):
    results = []
    for match in re.finditer(r'<h2[^>]*>[\s\S]{0,80}?<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html, re.I):
        item = search_item(unescape(match.group(1)), match.group(2))
        if item:
            results.append(item)
        if len(results) >= 15:
            break
    return results


def duck_results(html):
    results = []
    for match in re.finditer(
        r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html, re.I
    ):
        link = unescape(match.group(1))
        try:
            parts = urlsplit(link)
            link = parse_qs(parts.query).get("uddg", [link])[0]
        except (TypeError, ValueError):
            pass
        item = search_item(link, match.group(2))
        if item:
            results.append(item)
        if len(results) >= 15:
            break
    return results


def fetch_search_page(url, accept):
    request = Request(url, headers={
        "user-agent": SEARCH_USER_AGENT,
        "accept": accept,
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    with urlopen(request, timeout=9) as response:
        return response.read(2 * 1024 * 1024).decode("utf-8", "replace")


def web_search(term, engine):
    if engine == "bing":
        query = "https://cn.bing.com/search?" + urlencode({"q": term})
        try:
            results = bing_rss(fetch_search_page(query + "&format=rss", "application/rss+xml, application/xml"))
            if results:
                return results
        except (OSError, ValueError):
            pass
        return bing_html(fetch_search_page(query, "text/html"))
    query = "https://html.duckduckgo.com/html/?" + urlencode({"q": term})
    return duck_results(fetch_search_page(query, "text/html"))


# Only raster decoders are eligible for generating a compatibility preview.
RASTER_CODERS = {
    "tif": "TIFF", "tiff": "TIFF", "heic": "HEIC", "heif": "HEIC", "avif": "AVIF",
    "jxl": "JXL", "jp2": "JP2", "j2k": "J2K", "jpx": "JP2", "jpf": "JP2",
    "tga": "TGA", "dds": "DDS", "psd": "PSD", "psb": "PSB", "exr": "EXR",
    "hdr": "HDR", "pcx": "PCX", "ppm": "PPM", "pgm": "PGM", "pbm": "PBM",
    "pnm": "PNM", "pam": "PAM", "qoi": "QOI", "dib": "DIB", "ico": "ICO",
    "cur": "CUR", "bmp": "BMP", "icns": "ICNS",
}


def raster_preview(data, extension):
    coder = RASTER_CODERS.get(extension.lower())
    if not coder:
        return None
    # Flatten layered documents to their composite. Preserve frames for sequences.
    source = coder + (":-[0]" if coder in {"PSD", "PSB", "ICO", "ICNS"} else ":-")
    result = subprocess.run(
        ["magick", "-limit", "thread", "2", "-limit", "memory", "256MiB",
         "-limit", "disk", "1GiB", source, "-coalesce", "-define", "webp:lossless=true", "webp:-"],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=45, check=True)
    return result.stdout


FILE_TARGETS = ("x-special/gnome-copied-files", "x-special/gnome-icon-list", "x-special/nautilus-clipboard",
                "text/uri-list", "application/vnd.portal.filetransfer")


def transferred_paths(mime, data):
    text = bytes(data).decode("utf-8", "replace").rstrip("\0")
    if mime == "application/vnd.portal.filetransfer":
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        result = bus.call_sync("org.freedesktop.portal.Documents", "/org/freedesktop/portal/documents",
                               "org.freedesktop.portal.FileTransfer", "RetrieveFiles",
                               GLib.Variant("(sa{sv})", (text.strip(), {})), GLib.VariantType("(as)"),
                               Gio.DBusCallFlags.NONE, 5000, None)
        return [Path(value) for value in result.unpack()[0]]
    paths = []
    for uri in text.splitlines():
        if uri.startswith("file://"):
            local = Gio.File.new_for_uri(uri).get_path()
            if local:
                paths.append(Path(local))
    return paths


class PublisherVideo(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stream = None
        self.in_video = False

    def handle_starttag(self, tag, attrs):
        if tag == "video":
            self.in_video = True
        if not self.stream and (tag == "video" or tag == "source" and self.in_video):
            src = dict(attrs).get("src", "")
            if PUBLISHER_STREAM.fullmatch(src):
                self.stream = src

    def handle_endtag(self, tag):
        if tag == "video":
            self.in_video = False


class NoVideoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_publisher_video(value):
    match = re.fullmatch(r"https://(?:www\.)?bjnews\.com\.cn/detail/(\d+)\.html(?:[?#][^\s]*)?", value)
    if not match:
        return None
    page = "https://www.bjnews.com.cn/detail/" + match[1] + ".html"
    opener = build_opener(NoVideoRedirects())
    with opener.open(page, timeout=8) as response:
        parser = PublisherVideo()
        parser.feed(response.read(2 * 1024 * 1024).decode("utf-8", errors="replace"))
    return parser.stream


def publisher_player_html(stream):
    library = (ASSETS / "vendor" / "hls.light.min.js").read_text(encoding="utf-8")
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>视频播放器</title>
<style>
body {{ margin: 0; display: grid; place-items: center; min-height: 100vh; background: #171717; color: #fff; }}
video {{ width: 100%; max-height: 95vh; }}
</style>
<video controls autoplay playsinline data-source="{escape(stream, quote=True)}"></video>
<p hidden id="error">视频流加载失败</p>
<script>{library}</script>
<script>
const player = document.querySelector('video');
const source = player.dataset.source;
const report = () => {{ document.getElementById('error').hidden = false; }};
player.addEventListener('error', report);
if (Hls.isSupported()) {{
  const hls = new Hls({{ enableWorker: false, preferManagedMediaSource: false }});
  hls.on(Hls.Events.ERROR, (_event, error) => {{ if (error.fatal) report(); }});
  hls.attachMedia(player);
  hls.loadSource(source);
}} else player.src = source;
</script></html>"""


def media_sources(paths):
    files = []
    for path in paths:
        ext = path.suffix[1:].lower()
        mime = "video/mp4" if ext in {"mp4", "m4v"} else mimetypes.guess_type(path.name)[0] or ""
        if path.is_file() and (mime.startswith("image/") or mime.startswith("video/") or ext in RASTER_CODERS):
            files.append((path.name, mime or "application/octet-stream", lambda path=path: path.open("rb")))
    return files


class Cuba(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="app.cuba.MindMap")

    def do_activate(self):
        if self.get_active_window():
            self.get_active_window().present()
            return
        cache = Path(GLib.get_user_cache_dir()) / "cuba"
        manager = WebKit2.WebsiteDataManager(
            base_data_directory=str(APP_DATA), base_cache_directory=str(cache)
        )
        workspace_context = WebKit2.WebContext.new_with_website_data_manager(manager)
        workspace_context.connect("download-started", self.save_download)
        self.canvas = WebKit2.WebView.new_with_context(workspace_context)
        self.canvas.set_is_muted(False)
        bridge = self.canvas.get_user_content_manager()
        bridge.connect("script-message-received::cuba", self.receive)
        bridge.register_script_message_handler("cuba")
        blog_index = APP_DATA / "blog-index.js"
        if blog_index.is_file():
            bridge.add_script(WebKit2.UserScript.new(
                blog_index.read_text(encoding="utf-8"), WebKit2.UserContentInjectedFrames.TOP_FRAME,
                WebKit2.UserScriptInjectionTime.START, [APP_URI], None
            ))
        self.last_paste_key = 0
        self.canvas.connect("key-press-event", self.record_paste_key)
        self.native_drops = {}
        self.canvas.connect("drag-motion", self.file_drag_motion)
        self.canvas.connect("drag-drop", self.mark_browser_drop)
        self.canvas.connect("drag-drop", self.receive_file_drop)
        self.canvas.connect("drag-data-received", self.receive_drop_data)
        self.canvas.connect("decide-policy", self.workspace_policy)

        self.browser = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
        self.browser_mode = None
        self.browser_gesture_required = self.browser.get_settings().get_media_playback_requires_user_gesture()
        browser_content = self.browser.get_user_content_manager()
        browser_content.register_script_message_handler("cubaBrowserDrag")
        browser_content.connect("script-message-received::cubaBrowserDrag", self.receive_browser_drag)
        browser_content.add_script(WebKit2.UserScript.new(
            BROWSER_DRAG, WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START, None, None
        ))
        browser_content.add_style_sheet(WebKit2.UserStyleSheet.new(
            BING_STYLE, WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserStyleLevel.USER,
            ["https://www.bing.com/search*", "https://cn.bing.com/search*", "https://*.bing.com/search*"],
            None
        ))
        self.browser.connect("decide-policy", self.browser_policy)
        self.browser.connect("notify::uri", self.update_address)
        self.browser.connect("drag-begin", self.begin_browser_drag)
        self.browser.connect("drag-end", self.end_browser_drag)
        self.browser_dragging = False
        self.browser_drop_on_canvas = False
        self.address = Gtk.Entry(activates_default=False, hexpand=True)
        self.address.set_placeholder_text("网址")
        self.address.connect("activate", lambda entry: self.navigate(entry.get_text().strip()))
        self.query = Gtk.Entry(activates_default=False, hexpand=True)
        self.query.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "system-search-symbolic")
        self.query.get_accessible().set_name("搜索网页")
        self.query.connect("activate", self.submit_search)
        self.query.connect("icon-press", lambda entry, *_: self.submit_search(entry))
        self.query.connect("changed", lambda entry: self.send_search(entry, False))
        self.search_mode = None
        self.search_tools = Gtk.Box(spacing=4, halign=Gtk.Align.END, valign=Gtk.Align.START)
        self.search_tools.set_margin_top(9)
        self.search_tools.set_margin_end(12)
        self.search_tools.pack_start(self.query, True, True, 0)
        self.inherit_button = Gtk.Button()
        ripple = Gtk.Image.new_from_file(str(ASSETS / "theme" / "ripple.svg"))
        self.inherit_button.add(ripple)
        ripple.show()
        self.inherit_button.set_tooltip_text("从父节点继承博客")
        self.inherit_button.connect("clicked", lambda *_: self.canvas.evaluate_javascript("window.cubaInheritBlog?.()", -1))
        self.close_button = self.button("window-close-symbolic", "关闭搜索", self.dismiss_search)
        for button in (self.inherit_button, self.close_button):
            button.set_no_show_all(True)
            self.search_tools.pack_start(button, False, False, 0)
        self.search_style = Gtk.CssProvider()
        self.query.get_style_context().add_provider(self.search_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.set_search_theme({})

        bar = self.browser_bar = Gtk.Box(spacing=4)
        bar.set_border_width(6)
        back_to_canvas = Gtk.Button(label="返回画布")
        back_to_canvas.connect("clicked", lambda *_: self.close_browser())
        bar.pack_start(back_to_canvas, False, False, 0)
        for icon, name, action in (
            ("go-previous-symbolic", "后退", self.browser.go_back),
            ("go-next-symbolic", "前进", self.browser.go_forward),
            ("view-refresh-symbolic", "刷新", self.browser.reload),
        ):
            bar.pack_start(self.button(icon, name, action), False, False, 0)
        bar.pack_start(self.address, True, True, 0)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.panel.set_halign(Gtk.Align.FILL)
        self.panel.set_valign(Gtk.Align.FILL)
        self.panel.pack_start(bar, False, False, 0)
        self.panel.pack_start(self.browser, True, True, 0)

        self.workspace_view = Gtk.Overlay()
        self.workspace_view.add(self.canvas)
        self.workspace_view.add_overlay(self.panel)
        self.workspace_view.add_overlay(self.search_tools)
        self.workspace_view.connect("size-allocate", self.size_search_tools)
        window = Gtk.ApplicationWindow(application=self, title="Cuba")
        window.set_icon_from_file(str(ASSETS / "icon.svg"))
        window.set_default_size(1280, 820)
        window.add(self.workspace_view)
        window.show_all()
        self.panel.hide()
        self.canvas.load_uri(APP_URI)

    @staticmethod
    def button(icon, name, action):
        button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        button.set_tooltip_text(name)
        button.connect("clicked", lambda *_: action())
        return button

    def save_download(self, _context, download):
        download.connect("decide-destination", self.choose_download)

    def choose_download(self, download, filename):
        dialog = Gtk.FileChooserDialog(
            title="保存文件", transient_for=self.get_active_window(), action=Gtk.FileChooserAction.SAVE
        )
        dialog.add_buttons("取消", Gtk.ResponseType.CANCEL, "保存", Gtk.ResponseType.ACCEPT)
        dialog.set_current_name(filename)
        dialog.set_do_overwrite_confirmation(True)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            download.set_destination(dialog.get_uri())
        else:
            download.cancel()
        dialog.destroy()
        return True

    def receive(self, _manager, message):
        if self.canvas.get_uri() != APP_URI:
            return
        try:
            payload = json.loads(message.get_js_value().to_string())
        except (ValueError, TypeError):
            return
        if isinstance(payload, dict):
            token = payload.get("pasteMedia")
            if isinstance(token, str):
                if time.monotonic() - self.last_paste_key < 2:
                    self.last_paste_key = 0
                    self.read_pasted_media(token)
                else:
                    self.canvas.execute_editing_command("Paste")
                return
            bing = payload.get("bingSearch")
            if isinstance(bing, str) and bing.strip():
                self.navigate("https://www.bing.com/search?" + urlencode({"q": bing.strip()[:2000]}), "bing")
                return
            search = payload.get("webSearch")
            if isinstance(search, dict):
                self.start_web_search(search)
                return
            external = payload.get("openExternal")
            if isinstance(external, str) and web_url(external):
                self.navigate(external)
                return
            stream = payload.get("playPublisherStream")
            if isinstance(stream, str) and PUBLISHER_STREAM.fullmatch(stream):
                self.show_browser()
                self.browser.get_settings().set_media_playback_requires_user_gesture(False)
                self.browser.load_html(publisher_player_html(stream), stream)
                return
            video = payload.get("publisherVideo")
            if isinstance(video, dict):
                self.resolve_video(video)
                return
            preview = payload.get("imagePreview")
            if isinstance(preview, dict):
                self.convert_preview(preview)
                return
            if isinstance(payload.get("theme"), dict):
                self.set_search_theme(payload["theme"])
                return
            controls = payload.get("searchControls")
            if isinstance(controls, dict):
                self.search_mode = controls.get("mode")
                if isinstance(controls.get("term"), str) and self.query.get_text() != controls["term"]:
                    self.query.set_text(controls["term"])
                self.inherit_button.set_visible(controls.get("inherit") is True)
                self.close_button.set_visible(bool(self.search_mode))
                if controls.get("focus") is True:
                    self.query.grab_focus()
                return
            if payload.get("closeBrowser") is True:
                self.close_browser()
                return
            if payload.get("openProjectsFolder") is True:
                try:
                    APP_DATA.mkdir(parents=True, exist_ok=True)
                    Gio.AppInfo.launch_default_for_uri(APP_DATA.as_uri(), None)
                except (OSError, GLib.Error) as error:
                    print(f"Could not open {APP_DATA}: {error}", file=sys.stderr)
                return
            if payload.get("openThemeFolder") is True:
                try:
                    Gio.AppInfo.launch_default_for_uri((ASSETS / "theme").as_uri(), None)
                except (OSError, GLib.Error) as error:
                    print(f"Could not open {ASSETS / 'theme'}: {error}", file=sys.stderr)
                return
            if payload.get("focusSearch") is True:
                self.query.grab_focus()
                return
            if isinstance(payload.get("term"), str):
                self.query.set_text(payload["term"])
            self.navigate(payload.get("url"))

    def receive_browser_drag(self, _manager, message):
        try:
            payload = json.loads(message.get_js_value().to_string())
        except (ValueError, TypeError):
            return
        if payload is None:
            self.call_canvas("cubaRememberBrowserDrag", [None])
        elif isinstance(payload, dict) and web_url(payload.get("url")):
            self.call_canvas("cubaRememberBrowserDrag", [payload])

    def start_web_search(self, search):
        token = search.get("token")
        term = search.get("term")
        engine = search.get("engine")
        if not isinstance(token, (int, float)) or not isinstance(term, str) or not term.strip():
            return
        term, token = term.strip()[:500], int(token)
        engine = engine if engine in {"bing", "duckduckgo"} else None
        if engine is None:
            # Unsupported engines fall back to Wikipedia in the canvas, just
            # like the online edition.
            GLib.idle_add(self.call_canvas, "cubaWebSearchResults", [token, None])
            return

        def worker():
            try:
                results = web_search(term, engine)
            except (OSError, ValueError):
                results = None
            GLib.idle_add(self.call_canvas, "cubaWebSearchResults", [token, results])

        threading.Thread(target=worker, daemon=True).start()

    def resolve_video(self, video):
        token, url = video.get("token"), video.get("url")
        if not isinstance(token, str) or not isinstance(url, str):
            return

        def worker():
            try:
                stream = resolve_publisher_video(url)
            except (OSError, ValueError):
                stream = None
            GLib.idle_add(self.call_canvas, "cubaPublisherVideoReady", [token, stream])

        threading.Thread(target=worker, daemon=True).start()

    def record_paste_key(self, _widget, event):
        if event.state & Gdk.ModifierType.CONTROL_MASK and Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_v:
            self.last_paste_key = time.monotonic()
        return False

    def call_canvas(self, function, args, callback=None):
        if self.canvas.get_uri() == APP_URI:
            script = "window." + function + "(" + ",".join(json.dumps(arg) for arg in args) + ")"
            self.canvas.evaluate_javascript(script, -1, None, None, None, callback)
        return False

    def send_files(self, token, files, finish):
        # Stream file-manager copies so long videos need no single huge JS string.
        def chunks():
            for name, mime, opener in files:
                try:
                    with opener() as stream:
                        while block := stream.read(384 * 1024):
                            yield [token, mime, name, base64.b64encode(block).decode("ascii"), False]
                        yield [token, mime, name, "", True]
                except OSError:
                    yield [token, mime, name, "", "discard"]
        pending = iter(chunks())
        def send(*_):
            args = next(pending, None)
            if args is None:
                finish()
            else:
                self.call_canvas("cubaClipboardPart", args, send)
        send()

    def file_drag_target(self, context):
        offered = {atom.name() for atom in context.list_targets()}
        if any(t in offered for t in FILE_TARGETS if t != "text/uri-list"):
            return next(t for t in FILE_TARGETS if t in offered)
        return None

    def file_drag_motion(self, _widget, context, _x, _y, timestamp):
        if not self.file_drag_target(context):
            return False
        Gdk.drag_status(context, Gdk.DragAction.COPY, timestamp)
        return True

    def receive_file_drop(self, widget, context, x, y, timestamp):
        target = self.file_drag_target(context)
        if not target:
            return False
        self.native_drops[context] = (x, y, target)
        widget.drag_get_data(context, Gdk.Atom.intern(target, False), timestamp)
        return True

    def receive_drop_data(self, widget, context, _x, _y, selection, _info, timestamp):
        pending = self.native_drops.pop(context, None)
        if not pending:
            return
        widget.stop_emission_by_name("drag-data-received")
        x, y, target = pending
        try:
            files = media_sources(transferred_paths(target, selection.get_data() or b""))
        except GLib.Error:
            files = []
        Gtk.drag_finish(context, bool(files), False, timestamp)
        if files:
            token = str(uuid.uuid4())
            zoom = widget.get_zoom_level() or 1
            def started(webview, result):
                try:
                    accepted = webview.evaluate_javascript_finish(result).to_boolean()
                except GLib.Error:
                    return
                if accepted:
                    self.send_files(token, files, lambda: self.call_canvas("cubaClipboardDone", [token]))
            self.call_canvas("cubaFileDrop", [token, x / zoom, y / zoom], started)

    def read_pasted_media(self, token):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        def fallback(view, result):
            try:
                if view.evaluate_javascript_finish(result).to_boolean() and view.get_uri() == APP_URI:
                    view.execute_editing_command("Paste")
            except GLib.Error:
                pass

        offered = set()
        plain = [""]

        def finish():
            self.call_canvas("cubaClipboardDone", [token], fallback)

        def received(_clipboard, selection, mime):
            data = selection.get_data()
            if not data:
                finish()
                return
            if mime in FILE_TARGETS:
                try:
                    files = media_sources(transferred_paths(mime, data))
                except GLib.Error:
                    files = []
                self.send_files(token, files, finish)
            else:
                ext = mimetypes.guess_extension(mime) or "." + mime.split("/")[-1]
                self.send_files(token, [("粘贴媒体" + ext, mime, lambda: io.BytesIO(bytes(data)))], finish)

        def deliver(html):
            if not plain[0].strip() and not html.strip():
                finish()
                return
            self.call_canvas("cubaPasteContent", [token, plain[0], html], lambda *_: None)

        def html_received(_clipboard, selection, _mime):
            try:
                html = bytes(selection.get_data() or b"").decode("utf-8", "replace")
            except (TypeError, ValueError):
                html = ""
            deliver(html)

        def text_received(_clipboard, selection, _mime):
            try:
                plain[0] = bytes(selection.get_data() or b"").decode("utf-8", "replace").rstrip("\0")
            except (TypeError, ValueError):
                plain[0] = ""
            if "text/html" in offered:
                clipboard.request_contents(Gdk.Atom.intern("text/html", False), html_received, "text/html")
            else:
                deliver("")

        def targets_ready(_clipboard, targets, *_):
            names = {atom.name() for atom in (targets or [])}
            offered.update(names)
            for mime in (*FILE_TARGETS, "image/gif", "image/apng",
                         "image/webp", "image/avif", "video/mp4"):
                if mime in names:
                    clipboard.request_contents(Gdk.Atom.intern(mime, False), received, mime)
                    return
            for mime in sorted(names):
                if mime.startswith("image/"):
                    clipboard.request_contents(Gdk.Atom.intern(mime, False), received, mime)
                    return
            for mime in ("UTF8_STRING", "text/plain;charset=utf-8", "text/plain"):
                if mime in names:
                    clipboard.request_contents(Gdk.Atom.intern(mime, False), text_received, mime)
                    return
            if "text/html" in names:
                clipboard.request_contents(Gdk.Atom.intern("text/html", False), html_received, "text/html")
                return
            finish()
        clipboard.request_targets(targets_ready)

    def convert_preview(self, request):
        token = request.get("token")
        def worker():
            result = None
            try:
                data = base64.b64decode(request["bytes"], validate=True)
                preview = raster_preview(data, request["extension"])
                if preview:
                    result = base64.b64encode(preview).decode("ascii")
            except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
                pass
            GLib.idle_add(self.call_canvas, "cubaPreviewReady", [token, result])
        threading.Thread(target=worker, daemon=True).start()

    def submit_search(self, entry):
        if entry.get_text().strip():
            self.send_search(entry, True)
        else:
            entry.grab_focus()

    def send_search(self, entry, commit):
        if self.canvas.get_uri() == APP_URI:
            args = json.dumps(entry.get_text()) + ", " + json.dumps(commit)
            self.canvas.evaluate_javascript("window.cubaDesktopSearch?.(" + args + ")", -1)

    def dismiss_search(self):
        self.close_browser()
        self.canvas.evaluate_javascript("window.cubaCloseSearch?.()", -1)

    def set_search_theme(self, theme):
        def color(key, default):
            value = theme.get(key)
            return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else default
        ink, surface = color("ink", "#504239"), color("surface", "#fcfaf5")
        materials = {
            "steampunk": ("#394743", "#1d2925", "#ab8b52", 4),
            "cosmos": ("#1c3d54", "#111e39", "#63a5bd", 9),
            "monet": ("#f8f4df", "#d8e7d6", "#7c988b", 12),
            "vangogh": ("#f2cf70", "#ecd697", "#294f74", 4),
        }
        if theme.get("id") == "steampunk":
            ink = "#f3e6c9"
        material = materials.get(str(theme.get("id")))
        decoration = f"background: {surface}; border: none; border-bottom: 1px solid {ink}; border-radius: 0;"
        if material:
            start, end, border, radius = material
            decoration = (f"background: linear-gradient(110deg, {start}, {end}); "
                          f"border: 2px solid {border}; border-radius: {radius}px;")
        self.search_style.load_from_data(
            f"entry {{ {decoration} box-shadow: none; min-height: 34px; color: {ink}; }}".encode()
        )

    def size_search_tools(self, _overlay, allocation):
        if self.browser_mode == "bing":
            width = min(456, max(1, allocation.width - 24))
            self.panel.set_size_request(width, -1)
            self.search_tools.set_size_request(width, -1)
        else:
            self.panel.set_size_request(-1, -1)
            self.search_tools.set_size_request(max(80, min(556, allocation.width // 2 - 24)), -1)

    def show_browser(self, mode="page"):
        self.browser_mode = mode
        search_panel = mode == "bing"
        self.panel.set_halign(Gtk.Align.END if search_panel else Gtk.Align.FILL)
        self.panel.set_margin_top(53 if search_panel else 0)
        self.panel.set_margin_end(12 if search_panel else 0)
        self.panel.set_opacity(1)
        self.workspace_view.set_overlay_pass_through(self.panel, False)
        self.browser_bar.set_visible(not search_panel)
        self.search_tools.set_visible(search_panel)
        self.size_search_tools(self.workspace_view, self.workspace_view.get_allocation())
        self.panel.show()
        self.browser.grab_focus()

    def begin_browser_drag(self, _browser, _context):
        if not self.panel.get_visible():
            return
        self.browser_dragging = True
        self.browser_drop_on_canvas = False
        # Keep the source WebView mapped until the GTK drag ends.
        self.search_tools.hide()
        self.workspace_view.set_overlay_pass_through(self.panel, True)
        self.panel.set_opacity(0)

    def mark_browser_drop(self, _canvas, _context, _x, _y, _timestamp):
        if self.browser_dragging:
            self.browser_drop_on_canvas = True
        return False

    def end_browser_drag(self, _browser, _context):
        if not self.browser_dragging:
            return
        self.browser_dragging = False
        if self.browser_drop_on_canvas:
            self.dismiss_search()
        elif self.browser_mode:
            self.show_browser(self.browser_mode)

    def navigate(self, url, mode="page"):
        if not web_url(url):
            return
        self.show_browser(mode)
        self.browser.get_settings().set_media_playback_requires_user_gesture(self.browser_gesture_required)
        self.browser.load_uri(url)

    def close_browser(self):
        self.browser_mode = None
        self.panel.hide()
        self.search_tools.show()
        self.size_search_tools(self.workspace_view, self.workspace_view.get_allocation())
        self.close_button.set_visible(bool(self.search_mode))
        self.set_drag_source(None)
        self.canvas.grab_focus()

    def set_drag_source(self, url):
        script = "window.cubaNativeSource = " + json.dumps(url)
        self.canvas.evaluate_javascript(script, -1)

    def update_address(self, browser, _property):
        url = browser.get_uri()
        if web_url(url):
            self.address.set_text(url)
            parts = urlsplit(url)
            host = parts.hostname or ""
            if self.browser_mode == "bing" and (host == "bing.com" or host.endswith(".bing.com")):
                query = parse_qs(parts.query).get("q", [""])[0]
                if query and self.query.get_text() != query:
                    self.query.set_text(query)
            if self.panel.get_visible():
                self.set_drag_source(url)

    def workspace_policy(self, _view, decision, kind):
        if kind not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        url = decision.get_navigation_action().get_request().get_uri()
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION and url == APP_URI:
            return False
        decision.ignore()
        self.navigate(url)
        return True

    def browser_policy(self, browser, decision, kind):
        if kind not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        url = decision.get_navigation_action().get_request().get_uri()
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION and (web_url(url) or url == "about:blank"):
            return False
        decision.ignore()
        if web_url(url):
            browser.load_uri(url)
        return True


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        print(f"WebKitGTK {WebKit2.get_major_version()}.{WebKit2.get_minor_version()}")
    else:
        sys.exit(Cuba().run(sys.argv))
