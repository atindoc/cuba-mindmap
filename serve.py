"""Serve cuba locally with a same-origin adapter for web search."""
import argparse
import json
import os
import webbrowser
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree


class SearchResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.field = None
        self.result = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "a" and "result__a" in classes:
            url = attrs.get("href", "")
            parts = urlsplit("https:" + url if url.startswith("//") else url)
            if parts.hostname in {"duckduckgo.com", "html.duckduckgo.com"} and parts.path == "/l/":
                url = parse_qs(parts.query).get("uddg", [""])[0]
                parts = urlsplit(url)
            self.result = None
            if parts.scheme in {"https", "http"} and parts.netloc:
                self.result = {"url": parts.geturl(), "title": "", "text": ""}
                self.results.append(self.result)
                self.field = "title"
        elif tag == "a" and "result__snippet" in classes and self.result:
            self.field = "text"

    def handle_data(self, data):
        if self.field and self.result:
            self.result[self.field] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self.field = None


class GoogleResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.anchor = None
        self.title = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "a":
            self.anchor = attributes.get("href", "")
        elif tag == "h3" and self.anchor:
            self.title = []

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "h3" and self.title is not None:
            label = "".join(self.title).strip()
            parts = urlsplit(self.anchor or "")
            if parts.path == "/url":
                target = parse_qs(parts.query)
                parts = urlsplit((target.get("q") or target.get("url") or [""])[0])
            if label and parts.scheme in {"https", "http"} and parts.hostname:
                self.results.append({"url": parts.geturl(), "title": label, "text": ""})
            self.title = None
        elif tag == "a":
            self.anchor = None


def parse_bing(data):
    feed = ElementTree.fromstring(data)
    results = []
    for item in feed.findall("./channel/item"):
        title = item.findtext("title", "").strip()
        parts = urlsplit(item.findtext("link", ""))
        if title and parts.scheme in {"http", "https"} and parts.hostname:
            results.append({"title": title, "url": parts.geturl(), "text": item.findtext("description", "")})
    return results


class BingResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.in_heading = False
        self.anchor = ""
        self.title = []

    def handle_starttag(self, tag, attrs):
        if tag == "h2":
            self.in_heading = True
            self.anchor = ""
            self.title = []
        elif tag == "a" and self.in_heading:
            self.anchor = dict(attrs).get("href", "")

    def handle_data(self, data):
        if self.in_heading and self.anchor:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag != "h2" or not self.in_heading:
            return
        self.in_heading = False
        result = search_result(self.anchor, "".join(self.title), "")
        if result:
            self.results.append(result)


def search_result(url, title, text):
    parts = urlsplit(url or "")
    title = (title or "").strip()
    if title and parts.scheme in {"https", "http"} and parts.hostname:
        return {"url": parts.geturl(), "title": title, "text": text or ""}
    return None


def read_search_response(url, accept):
    request = Request(url, headers={"User-Agent": "cuba local search/1.0", "Accept": accept})
    with urlopen(request, timeout=7) as response:
        if response.status != 200:
            raise OSError(f"Search returned {response.status}")
        return response.read(2_000_000)


def google_api_search(term, key, cx):
    query = urlencode({"q": term, "key": key, "cx": cx, "num": 10})
    payload = json.loads(read_search_response("https://www.googleapis.com/customsearch/v1?" + query, "application/json"))
    results = (search_result(item.get("link"), item.get("title"), item.get("snippet")) for item in payload.get("items", []))
    return [item for item in results if item]


def search(term, engine="duckduckgo"):
    query = urlencode({"q": term})
    if engine == "google":
        key, cx = os.environ.get("CUBA_GOOGLE_API_KEY"), os.environ.get("CUBA_GOOGLE_CX")
        if key and cx:
            return google_api_search(term, key, cx)
        url, parser = "https://www.google.com/search?" + query, GoogleResults()
    elif engine == "bing":
        base = "https://www.bing.com/search?" + query
        try:
            results = parse_bing(read_search_response(base + "&format=rss", "application/rss+xml, application/xml"))
        except (HTTPError, ElementTree.ParseError):
            results = []
        if results:
            return results[:15]
        url, parser = base, BingResults()
    else:
        url, parser = "https://html.duckduckgo.com/html/?" + query, SearchResults()
    parser.feed(read_search_response(url, "text/html").decode("utf-8", errors="replace"))
    return [item for item in parser.results if item["title"].strip()][:15]


class AppHandler(SimpleHTTPRequestHandler):
    def allow_file_search(self):
        if self.headers.get("Origin") == "null":
            self.send_header("Access-Control-Allow-Origin", "null")
            self.send_header("Vary", "Origin")

    def do_OPTIONS(self):
        if urlsplit(self.path).path not in {"/api/search", "/api/health"} or self.headers.get("Origin") != "null":
            return self.send_error(404)
        self.send_response(204)
        self.allow_file_search()
        self.send_header("Access-Control-Allow-Methods", "GET")
        if self.headers.get("Access-Control-Request-Private-Network") == "true":
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/api/health":
            return self.send_json(200, {"service": "cuba", "status": "ready", "engines": ["bing", "google", "duckduckgo"]})
        if path.path != "/api/search":
            return super().do_GET()
        query = parse_qs(path.query)
        term = query.get("q", [""])[0].strip()[:180]
        engine = query.get("engine", ["duckduckgo"])[0]
        if engine not in {"duckduckgo", "google", "bing"}:
            return self.send_error(400)
        try:
            results = search(term, engine) if term else []
            status, payload = (200, {"results": results, "engine": engine}) if results else (
                503, {"engine": engine, "results": [], "error": "no_readable_results"}
            )
        except (OSError, ValueError, ElementTree.ParseError):
            status, payload = 502, {"engine": engine, "results": [], "error": "provider_unavailable"}
        self.send_json(status, payload)

    def send_json(self, status, payload):
        response = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.allow_file_search()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(response)


if __name__ == "__main__":
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--port", default=8736, type=int)
    arguments.add_argument("--open", action="store_true", help="Open the existing local cuba page in your browser")
    args = arguments.parse_args()
    dist = Path(__file__).resolve().parent / "dist"
    with ThreadingHTTPServer(("127.0.0.1", args.port), partial(AppHandler, directory=str(dist))) as server:
        address = f"http://127.0.0.1:{args.port}/"
        print(f"cuba: {address}", flush=True)
        if args.open:
            target = (dist / "index.html").as_uri() if args.port == 8736 else address
            webbrowser.open(target)
        server.serve_forever()
