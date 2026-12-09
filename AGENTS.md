# Cuba 项目约定

## 本地版与在线版相互独立

- **在线版**（cuba.gohhip.cn，GitHub Pages）的源码是 `web/`：`web/index.html`、`web/app.js`、`web/style.css`。在线版的 bug 修复和新功能只改这些文件。
- **本地版**（GTK 桌面应用）的源码是 `dist/`（`desktop.py` 加载 `dist/index.html`）。不要为了在线版去修改 `dist/`、`desktop.py`、`installer.iss` 等本地版文件；`desktop.py` 里已有的本地改动也不要暂存。
- `build-web.py` 只把共享静态资源（`icon.svg`、`theme/`、`vendor/`）从 `dist/` 同步到 `web/`，不会覆盖 `web/app.js` 与 `web/style.css`，也不会把 `blog-index.js`、`config.js` 带进在线版。
- 在线版改动验证：`node --check web/app.js`，再 `python3 build-web.py`，用 `python3 -m http.server 8000 --directory web` 预览。
