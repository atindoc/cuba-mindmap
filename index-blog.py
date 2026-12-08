"""Index published Hugo articles and the text of their anchored sections."""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit


class ArticleContent(HTMLParser):
    block_tags = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "tr"}

    def __init__(self):
        super().__init__()
        self.sections = []
        self.blocks = []
        self.current = None
        self.content_depth = 0
        self.suppressed = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "div":
            if self.content_depth or "post-content" in classes:
                self.content_depth += 1
        if not self.content_depth:
            return
        if self.suppressed:
            if self.suppressed[-1] == tag:
                self.suppressed.append(tag)
            return
        if tag in {"script", "style"} or "anchor" in classes or "lnt" in classes:
            self.suppressed.append(tag)
            return
        if tag in self.block_tags and (not self.current or tag == "pre"):
            self.current = (tag, attrs.get("id"), [])
        if self.current and tag == "br":
            self.current[2].append("\n")

    def handle_data(self, data):
        if self.current and not self.suppressed:
            self.current[2].append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self.content_depth:
            self.content_depth -= 1
        if self.suppressed:
            if self.suppressed[-1] == tag:
                self.suppressed.pop()
            return
        if not self.current or tag != self.current[0]:
            return
        tag, anchor, fragments = self.current
        self.current = None
        text = "".join(fragments).strip()
        if not text:
            return
        text = text if tag == "pre" else " ".join(text.split())
        if tag.startswith("h"):
            level = int(tag[1])
            if anchor:
                self.sections.append({"level": level, "title": text, "anchor": quote(anchor), "start": len(self.blocks)})
        self.blocks.append([tag, text])


def build_index(public):
    articles = []
    for page in json.loads((public / "index.json").read_text()):
        url = page["permalink"]
        path = unquote(urlsplit(url).path)
        if not path.startswith("/posts/"):
            continue
        generated = public / path.lstrip("/")
        if generated.is_dir():
            generated /= "index.html"
        if not generated.is_file():
            continue
        parser = ArticleContent()
        parser.feed(generated.read_text())
        sections = [heading for heading in parser.sections if heading["level"] > 1]
        articles.append({"title": page["title"], "url": url, "tags": page.get("tags") or [],
                         "categories": page.get("categories") or [], "sections": sections, "blocks": parser.blocks})
    return articles


if __name__ == "__main__":
    options = argparse.ArgumentParser()
    options.add_argument("public", type=Path)
    options.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "dist" / "blog-index.js")
    args = options.parse_args()
    output = args.output.expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    articles = build_index(args.public)
    output.write_text("globalThis.cubaBlogIndex = " + json.dumps(articles, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(f"Indexed {len(articles)} published articles and {sum(len(article['sections']) for article in articles)} headings")
