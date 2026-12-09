#!/usr/bin/env python3
"""Assemble the online edition in web/ from its own sources plus shared assets.

Edition boundary (please keep it):

* Online edition (cuba.gohhip.cn, GitHub Pages) is developed in ``web/``:
  ``web/index.html``, ``web/app.js`` and ``web/style.css`` are its sources.
  Fix online bugs and add online features there only.
* Local desktop edition is ``dist/`` (loaded by ``desktop.py``). Do not edit
  ``dist/`` for online-only work: the two editions are intentionally separate.
* Only read-only shared assets (``icon.svg``, ``theme/``, ``vendor/``) are
  copied from ``dist/``; this script never overwrites ``web/app.js`` or
  ``web/style.css``.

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
WEB = ROOT / "web"
# The online edition's own sources. They are versioned and never generated.
ONLINE_SOURCES = ("index.html", "app.js", "style.css")
# Read-only assets shared by both editions. They are generated/synced, not
# edited per edition.
SHARED_ASSETS = ("icon.svg", "theme", "vendor")
# Desktop-only files that must never reach the online build.
DESKTOP_ONLY = ("blog-index.js", "config.js")


def build(out: Path) -> None:
    missing = [name for name in ONLINE_SOURCES if not (WEB / name).is_file()]
    if missing:
        raise SystemExit(f"missing online source(s) in {WEB}: {', '.join(missing)}")
    missing = [name for name in SHARED_ASSETS if not (DIST / name).exists()]
    if missing:
        raise SystemExit(f"missing shared asset(s) in {DIST}: {', '.join(missing)}")

    out.mkdir(parents=True, exist_ok=True)

    # Copy the online edition's own sources as-is.
    for name in ONLINE_SOURCES:
        source = WEB / name
        target = out / name
        if target.resolve() != source.resolve():
            shutil.copy2(source, target)

    # Sync the shared read-only assets from the desktop tree.
    for name in SHARED_ASSETS:
        source = DIST / name
        target = out / name
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target)

    # Never ship desktop-only files, even if an older build left them behind.
    for name in DESKTOP_ONLY:
        extra = out / name
        if extra.exists():
            extra.unlink()

    files = sum(1 for path in out.rglob("*") if path.is_file())
    size = sum(path.stat().st_size for path in out.rglob("*") if path.is_file())
    print(f"built {files} files, {size / 1024 / 1024:.1f} MiB -> {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=WEB, help="output directory")
    args = parser.parse_args()
    build(args.out.resolve())
