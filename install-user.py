"""Install cuba-mindmap in the current Linux user's application menu."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def desktop_argument(arg):
    arg = arg.replace("%", "%%")
    for character in ('\\', '"', '$', '`'):
        arg = arg.replace(character, '\\' + character)
    return '"' + arg.replace('\\', '\\\\') + '"'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="Also put a launcher in the desktop folder")
    options = parser.parse_args()
    root = Path(__file__).resolve().parent
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share').expanduser().resolve()
    app = data / 'cuba-mindmap'
    files = {
        root / 'desktop.py': app / 'desktop.py',
        root / 'dist' / 'app.js': app / 'dist' / 'app.js',
        root / 'dist' / 'index.html': app / 'dist' / 'index.html',
        root / 'dist' / 'style.css': app / 'dist' / 'style.css',
        root / 'dist' / 'icon.svg': app / 'dist' / 'icon.svg',
        root / 'dist' / 'icon.svg': data / 'icons' / 'hicolor' / 'scalable' / 'apps' / 'app.cuba.MindMap.svg',
    }
    for source, target in files.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    shutil.copytree(root / 'dist' / 'themes', app / 'dist' / 'themes', dirs_exist_ok=True)
    local_index = root / 'dist' / 'blog-index.js'
    if local_index.is_file():
        shutil.copyfile(local_index, app / 'dist' / 'blog-index.js')
    else:
        (app / 'dist' / 'blog-index.js').write_text('globalThis.cubaBlogIndex ??= [];\n', encoding='utf-8')
    template = (root / 'packaging' / 'app.cuba.MindMap.desktop').read_text(encoding='utf-8')
    command = ' '.join(desktop_argument(str(value)) for value in (sys.executable, app / 'desktop.py'))
    entry = data / 'applications' / 'app.cuba.MindMap.desktop'
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(template.replace('Exec=cuba-mindmap\n', f'Exec={command}\n'), encoding='utf-8')
    print(entry)
    if options.desktop:
        target = Path.home() / "Desktop"
        if shutil.which("xdg-user-dir"):
            directory = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip()
            if directory and Path(directory) != Path.home():
                target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        launcher = target / "cuba-mindmap.desktop"
        shutil.copyfile(entry, launcher)
        launcher.chmod(0o755)
        print(launcher)


if __name__ == '__main__':
    main()
