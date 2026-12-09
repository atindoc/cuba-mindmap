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
    app.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / 'desktop.py', app / 'desktop.py')
    assets = app / 'dist'
    assets.mkdir(exist_ok=True)
    for name in ('app.js', 'index.html', 'style.css', 'icon.svg'):
        shutil.copyfile(root / 'dist' / name, assets / name)
    icon = data / 'icons' / 'hicolor' / 'scalable' / 'apps' / 'app.cuba.MindMap.svg'
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(assets / 'icon.svg', icon)
    theme = assets / 'theme'
    # Keep a theme the user wrote themselves when reinstalling.
    keep_custom = shutil.ignore_patterns('custom.js') if (theme / 'custom.js').is_file() else None
    shutil.copytree(root / 'dist' / 'theme', theme, dirs_exist_ok=True, ignore=keep_custom)
    shutil.copytree(root / 'dist' / 'vendor', assets / 'vendor', dirs_exist_ok=True)
    local_index = root / 'dist' / 'blog-index.js'
    if local_index.is_file():
        shutil.copyfile(local_index, app / 'dist' / 'blog-index.js')
    else:
        (app / 'dist' / 'blog-index.js').write_text('globalThis.cubaBlogIndex ??= [];\n', encoding='utf-8')
    template = (root / 'packaging' / 'app.cuba.MindMap.desktop').read_text(encoding='utf-8')
    command = ' '.join(desktop_argument(str(value)) for value in (sys.executable, app / 'desktop.py'))
    entry = data / 'applications' / 'app.cuba.MindMap.desktop'
    entry.parent.mkdir(parents=True, exist_ok=True)
    launcher_text = template.replace('Exec=cuba-mindmap\n', f'Exec={command}\n')
    # Use the installed image directly, including before the icon cache refreshes.
    icon_path = str(icon).replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r')
    entry.write_text(launcher_text.replace('Icon=app.cuba.MindMap\n', f'Icon={icon_path}\n'), encoding='utf-8')
    print(entry)
    if options.desktop:
        target = Path.home() / "Desktop"
        if shutil.which("xdg-user-dir"):
            directory = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip()
            if directory and Path(directory) != Path.home():
                target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        launcher = target / "Cuba.desktop"
        stale = target / "cuba-mindmap.desktop"
        if stale.is_file():
            stale.unlink()
        shutil.copyfile(entry, launcher)
        launcher.chmod(0o755)
        print(launcher)
        if 'GNOME' in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':') and shutil.which('gio'):
            result = subprocess.run(['gio', 'set', str(launcher), 'metadata::trusted', 'true'], capture_output=True)
            if result.returncode:
                print('请右键桌面上的「Cuba」，选择「允许启动」。', file=sys.stderr)


if __name__ == '__main__':
    main()
