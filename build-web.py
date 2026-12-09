#!/usr/bin/env python3
"""Build the static online edition from dist/ and web/index.html.

The desktop app loads dist/index.html directly. The online edition keeps its
own HTML shell (web/index.html) because it has no settings dialog, blog
sidebar or search-engine proxy configuration, then reuses the shared scripts,
styles and theme assets from dist/.

Usage:
    python3 build-web.py            # write web/
    python3 build-web.py --out DIR  # write somewhere else

Serve the result with any static file server, for example:
    python3 -m http.server 8000 --directory web
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
SHELL = ROOT / "web" / "index.html"
# Files that exist only for the desktop build: the personal blog index and the
# local search-proxy address. The online edition never reads either of them.
DESKTOP_ONLY = {"index.html", "blog-index.js", "config.js"}


def build(out: Path) -> None:
    if not SHELL.is_file():
        raise SystemExit(f"missing online shell: {SHELL}")
    if not (DIST / "app.js").is_file():
        raise SystemExit(f"missing shared app: {DIST / 'app.js'}")

    out.mkdir(parents=True, exist_ok=True)
    target_shell = out / "index.html"
    if target_shell.resolve() != SHELL.resolve():
        shutil.copy2(SHELL, target_shell)
    for entry in sorted(DIST.iterdir()):
        if entry.name in DESKTOP_ONLY:
            continue
        target = out / entry.name
        if entry.is_dir():
            shutil.copytree(entry, target, dirs_exist_ok=True)
        else:
            shutil.copy2(entry, target)

    for name in ("blog-index.js", "config.js"):
        extra = out / name
        if extra.exists():
            extra.unlink()

    files = sum(1 for path in out.rglob("*") if path.is_file())
    size = sum(path.stat().st_size for path in out.rglob("*") if path.is_file())
    print(f"built {files} files, {size / 1024 / 1024:.1f} MiB -> {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "web", help="output directory")
    args = parser.parse_args()
    build(args.out.resolve())
