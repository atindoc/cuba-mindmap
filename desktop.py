"""Run Cuba with a native browser pane in the same window."""

import base64
import io
import json
import mimetypes
import subprocess
import threading
import time
import uuid
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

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


def web_url(value):
    try:
        parts = urlsplit(value)
        return parts.scheme in {"http", "https"} and bool(parts.hostname) and not any(
            ord(char) < 32 for char in value
        )
    except (TypeError, ValueError, AttributeError):
        return False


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


def media_sources(paths):
    files = []
    for path in paths:
        ext = path.suffix[1:].lower()
        mime = "video/mp4" if ext in {"mp4", "m4v"} else mimetypes.guess_type(path.name)[0] or ""
        if path.is_file() and (mime.startswith("image/") or mime == "video/mp4" or ext in RASTER_CODERS):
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
        self.canvas.connect("drag-drop", self.receive_file_drop)
        self.canvas.connect("drag-data-received", self.receive_drop_data)
        self.canvas.connect("decide-policy", self.workspace_policy)

        self.browser = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
        self.browser.connect("decide-policy", self.browser_policy)
        self.browser.connect("notify::uri", self.update_address)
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
        ripple = Gtk.Image.new_from_file(str(ASSETS / "themes" / "ripple.svg"))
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

        bar = Gtk.Box(spacing=4)
        bar.set_border_width(6)
        for icon, name, action in (
            ("go-previous-symbolic", "后退", self.browser.go_back),
            ("go-next-symbolic", "前进", self.browser.go_forward),
            ("view-refresh-symbolic", "刷新", self.browser.reload),
        ):
            bar.pack_start(self.button(icon, name, action), False, False, 0)
        bar.pack_start(self.address, True, True, 0)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.panel.set_margin_top(53)
        self.panel.pack_start(bar, False, False, 0)
        self.panel.pack_start(self.browser, True, True, 0)

        self.split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True)
        self.split.pack1(self.canvas, True, False)
        self.split.pack2(self.panel, False, True)
        self.panel.connect("size-allocate", self.size_search_to_panel)
        overlay = Gtk.Overlay()
        overlay.add(self.split)
        overlay.add_overlay(self.search_tools)
        overlay.connect("size-allocate", self.size_search_when_closed)
        window = Gtk.ApplicationWindow(application=self, title="Cuba")
        window.set_icon_from_file(str(ASSETS / "icon.svg"))
        window.set_default_size(1280, 820)
        window.add(overlay)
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
                self.close_button.set_visible(bool(self.search_mode) or self.panel.get_visible())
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
            if payload.get("focusSearch") is True:
                self.query.grab_focus()
                return
            if isinstance(payload.get("term"), str):
                self.query.set_text(payload["term"])
            self.navigate(payload.get("url"))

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

        def targets_ready(_clipboard, targets, *_):
            names = {atom.name() for atom in (targets or [])}
            for mime in (*FILE_TARGETS, "image/gif", "image/apng",
                         "image/webp", "image/avif", "video/mp4"):
                if mime in names:
                    clipboard.request_contents(Gdk.Atom.intern(mime, False), received, mime)
                    return
            if "text/html" not in names:
                for mime in sorted(names):
                    if mime.startswith("image/"):
                        clipboard.request_contents(Gdk.Atom.intern(mime, False), received, mime)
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

    def size_search_to_panel(self, panel, allocation):
        if panel.get_visible() and allocation.width > 100:
            self.search_tools.set_size_request(allocation.width - 24, -1)

    def size_search_when_closed(self, _overlay, allocation):
        if not self.panel.get_visible():
            self.search_tools.set_size_request(self.default_panel_width(allocation.width) - 24, -1)

    @staticmethod
    def default_panel_width(width):
        return max(80, min(580, width // 2))

    def navigate(self, url):
        if not web_url(url):
            return
        if not self.panel.get_visible():
            self.panel.show()
            width = self.split.get_allocated_width()
            self.split.set_position(width - self.default_panel_width(width))
        self.browser.load_uri(url)
        self.close_button.show()

    def close_browser(self):
        self.panel.hide()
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
