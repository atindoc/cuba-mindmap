pkgname=cuba-mindmap
pkgver=0.1.0
pkgrel=1
pkgdesc='Keyboard-first mind maps with a built-in web browser'
arch=('any')
url='https://github.com/atindoc/cuba-mindmap'
depends=('python' 'python-gobject' 'gtk3' 'webkit2gtk-4.1')
options=('!debug' '!strip')

package() {
  local app="$pkgdir/usr/share/$pkgname"
  install -Dm755 "$startdir/cuba-mindmap" "$pkgdir/usr/bin/cuba-mindmap"
  install -Dm644 "$startdir/desktop.py" "$app/desktop.py"
  install -d "$app/dist"
  install -m644 "$startdir/dist/"{app.js,index.html,style.css,icon.svg} "$app/dist/"
  install -d "$app/dist/themes/artwork"
  install -m644 "$startdir/dist/themes/"{presets.js,atlas.js,scenes.css,ripple.svg} "$app/dist/themes/"
  install -m644 "$startdir/dist/themes/artwork/"*.webp "$app/dist/themes/artwork/"
  install -Dm644 "$startdir/dist/icon.svg" "$pkgdir/usr/share/icons/hicolor/scalable/apps/app.cuba.MindMap.svg"
  install -Dm644 "$startdir/packaging/app.cuba.MindMap.desktop" "$pkgdir/usr/share/applications/app.cuba.MindMap.desktop"
  printf 'globalThis.cubaBlogIndex ??= [];\n' > "$app/dist/blog-index.js"
}
