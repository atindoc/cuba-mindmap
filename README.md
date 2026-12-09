<p align="center">
  <img src="dist/icon.svg" width="104" height="104" alt="Cuba：带黄色笔触的鼠标图标">
</p>

<h1 align="center">Cuba</h1>

<p align="center"><strong>键盘优先的手绘思维导图</strong></p>

<p align="center">把一本书、一段代码或一个突然冒出的念头，拆成一张可以继续生长的思维导图。</p>

<p align="center">
  <a href="https://cuba.gohhip.cn/">在线体验</a> ·
  <a href="https://github.com/atindoc/cuba-mindmap/raw/main/release/cuba-mindmap-0.1.0-1-any.pkg.tar.zst">下载 Arch Linux 安装包</a>
</p>

Cuba（项目名仍为 `cuba-mindmap`）是一块为思维导图准备的无限画布。中心主题向外长出分支，分支继续长出子节点；每个节点既能只放一行标题，也能挂上评论、标签、照片、网页和多篇博客摘录。画板把空间留给内容，工具栏、连线和小圆点只在需要时出现。

它不要求你先想好完整的大纲。想到哪写到哪，再用一键整理把散落的节点收拢成清晰的分支结构——这更接近思维导图本来的用法。

## 界面预览

以下截图由 Cuba 的画布直接渲染：

![Cuba 思维导图界面：书房里的灵感](docs/canvas.png)

*一张围绕「书房里的灵感」展开的思维导图。左右分支分别收拢灵感、问题和写作素材，节点用不同颜色区分主题。*

![Zen mode 只保留选中节点的出线分支](docs/zen.png)

*Zen mode 只保留选中节点和沿出线可达的内容，其余分支暂时退场，适合专注读一段材料。*

![右侧博客面板与节点摘录](docs/blog.png)

*选中节点后打开博客面板，把多篇文章挂在同一个知识点上，并保留正文摘录。*

## 思维导图能做什么

- **从中心向外生长**：`Tab` 新建子节点，`Shift+Tab` 回到父节点，方向键决定分支朝左还是朝右。提交标题后，同一侧的兄弟分支会自动排开。
- **先散开，再收拢**：把灵感先丢成自由节点，想到哪写到哪；按 `I` 一键整理选中分支，框选或套索后则只整理选区。没有选择时，整理当前编辑中心的分支。
- **任意连线**：`Shift` 点另一个节点即可连线，也可以从节点两侧拉出箭头。拖动线条能改接点，父节点和子节点留在原位。
- **节点就是内容卡**：标题自动换行；选中后拖虚线框的边角可以调整大小。节点可以写评论，也可以带标签与分类，供博客面板筛选。
- **把材料挂到图上**：网页链接、图片和 MP4 可以直接拖入或粘贴到画布。照片会排列在所属节点的上沿，多张时向上换行；把照片拖出来又能恢复成独立节点。
- **阅读与摘录**：`B` 打开博客面板，为节点关联一篇或多篇文章；选中正文后点剪刀，把这一段保留为节点摘录。波纹图标可把父节点的博客继承给子节点，再分别编辑。
- **专注一个分支**：`Shift+D` 把选中节点设为编辑中心并居中，之后随时点左下角「回到编辑中心」恢复 100% 缩放。`Z` 进入 Zen mode，只显示当前节点沿出线可达的分支。
- **换一种纸面**：手绘、蒸汽朋克、宇宙、莫奈与梵高的画室，以及可无限放大的分形背景。主题只改变画布气质，不改动导图数据。

## 安装与启动

### Arch Linux

下载 `cuba-mindmap-0.1.0-1-any.pkg.tar.zst`，在下载目录执行：

```bash
sudo pacman -U ./cuba-mindmap-0.1.0-1-any.pkg.tar.zst
```

安装后，在应用菜单搜索 **Cuba**，点击带黄色笔触的鼠标图标。也可以在终端运行 `cuba-mindmap`。如果桌面环境还没刷新应用列表，可先用终端命令启动。

包内已经包含图标、桌面入口、GTK 与 WebKitGTK 运行依赖检查，以及 ImageMagick 和 GStreamer 的媒体支持。

### 注册图标与桌面入口（当前用户，无需 sudo）

在克隆或解压后的项目目录执行：

```bash
python3 install-user.py
```

然后从系统应用菜单搜索 **Cuba**。这个安装方式仍需要 GTK 和 WebKitGTK 运行依赖。
需要同时在桌面文件夹放一个启动图标时，运行 `python3 install-user.py --desktop`。

### 从源码运行

需要 Python 3、PyGObject、GTK 3 和 WebKitGTK 4.1。在 Arch 上，这四个包分别是 `python`、`python-gobject`、`gtk3` 和 `webkit2gtk-4.1`。

```bash
git clone https://github.com/atindoc/cuba-mindmap.git
cd cuba-mindmap
python3 desktop.py
```

在 Arch 上运行 `makepkg` 可以重新构建安装包。

### 网页体验

打开 [Cuba 在线版](https://cuba.gohhip.cn/)，即可体验思维导图编辑、媒体拖拽、Zen mode 和项目备份。网页与桌面分别使用自己的本地存储，可用项目备份迁移。在线版页脚会说明搜索代理的限制，并给出桌面版的下载地址。

桌面版在 Cuba 右侧搜索面板中直接显示 Bing 结果，面板与网页版一样保持窄栏，并隐藏 Bing 自带的页头和搜索框。网页版通过搜索服务取回结果后原生排版。

在线版默认使用 `https://search.gohhip.cn` 这个托管代理。你不想走别人的服务器时，可以自己运行 `search-proxy.mjs`，然后打开三点菜单里的「搜索服务」，填入自己的 `https://你的域名/api/search`；设置只保存在当前浏览器里。「恢复默认」会切回内置地址。没有可用的搜索服务时，界面会改用维基百科结果，并保留「在 Bing 打开 ↗」链接。

若要在本地开发网页版：

```bash
python3 serve.py
```

访问终端显示的地址。这个本地服务也提供网页搜索适配。

静态在线版（GitHub Pages）没有后端，默认会退回维基百科结果。若想让在线版也显示 Bing 结果，把 `search-proxy.mjs` 跑在一台常开的机器上，并在 `dist/config.js` 里写入代理地址：

```bash
CUBA_ALLOW_ORIGIN=https://cuba.gohhip.cn CUBA_TRUST_PROXY=1 node search-proxy.mjs
```

放在 Nginx/Caddy 后面时设 `CUBA_TRUST_PROXY=1`，限流才会按真实客户端 IP 计算，而不是全部算成 `127.0.0.1`。

```js
window.CUBA_SEARCH_API = 'https://search.gohhip.cn/api/search';
```

线上版本目前就是这样部署的：`search-proxy.mjs` 在 VPS 上以 systemd 服务监听 `127.0.0.1:8788`，Nginx 把 `search.gohhip.cn` 反代过去并由 Let's Encrypt 提供 HTTPS。

代理接口与 `serve.py` 的 `/api/search` 一致，支持 `bing` 和 `duckduckgo`，自带 CORS、缓存和限流。涉及文件：

- `/opt/cuba-search/search-proxy.mjs`
- `/etc/systemd/system/cuba-search.service`
- `/etc/nginx/sites-available/cuba-search.conf`

## 键盘操作

| 操作 | 默认按键或手势 |
| --- | --- |
| 新建脑图 | `Ctrl+N` |
| 打开桌面数据文件夹 | `Ctrl+O` |
| 新建自由节点 | 双击空白处 |
| 新建子节点 | `Tab`。提交标题后自动排布同一侧的兄弟分支 |
| 回到父节点 | `Shift+Tab` |
| 编辑标题、继续输入 | `Enter`，或双击标题重命名 |
| 调整节点大小 | 选中后拖虚线框的边或角，按 `Esc` 取消。文本自动换行，图片与视频保持比例 |
| 连线 | `Shift` 点另一个节点，或从任意节点两侧拉出箭头 |
| 调整连线起点 | 拖动线条。父节点与子节点留在原位 |
| 指定分支位置 | 指向或选中节点，点左侧或右侧箭头，再左键点空白处放置子节点。靠近已有节点时自动吸附并高亮，点击连线，右键取消 |
| 分支向左／向右 | `←`／`→` |
| 一键整理 | `I`。整理选中节点的分支；框选或套索后只整理选区。没有选择时整理编辑中心的分支 |
| Zen mode | `Z`。只保留当前节点和沿出线可达的内容 |
| 设为编辑中心 | `Shift+D` 设置并居中选中的节点。点左下角「回到编辑中心」恢复 100% 缩放，并返回已设置的节点 |
| 打开或关闭博客面板 | `B`。在共享搜索框中搜索博客、标签或分类 |
| 添加或查看节点评论 | `O` 新增，单击卡片查看，再点评论框编辑 |
| 网页搜索选中节点 | `S` |
| 搜索并跳转到脑图节点 | `F` |
| 框选与套索 | `Ctrl` 拖动框选，或用菜单切换套索（`L`） |
| 复制／剪切／粘贴节点 | `Ctrl+C`／`Ctrl+X`／`Ctrl+V` |
| 删除选中项 | `D` 或 `Delete` |
| 撤销／重做 | `Ctrl+Z`／`Ctrl+Shift+Z` |

可在三点菜单的「快捷键」里调整绑定。一键整理和移动节点时，已收藏的照片与标签跟随节点；把照片拖出来即可恢复为独立节点。

## 画布、媒体与节点

画布支持自由缩放和平移。节点位置、连线接点、节点大小、标签、评论和博客摘录都会随项目保存。多选时可以一起移动、整理或删除。

可将网页链接、图片和 MP4 拖入或粘贴到画布上。选中网页节点后按 `S` 打开原网页，视频使用播放器控件。拖动选中节点的边框调整大小，图片工具栏提供裁切。收藏图片排列在所属节点上沿，多张会向上换行。

GIF、动态 WebP 和 APNG 会保留原文件。Linux 桌面版优先读取剪贴板提供的动图或文件，WebKit 无法显示的部分图片格式通过 ImageMagick 生成预览，项目备份仍保存原文件。网页端依赖浏览器解码。MP4 播放取决于系统安装的视频编解码器；Arch 桌面包包含 ImageMagick、GStreamer Good 和 libav 依赖。

节点评论以卡片形式贴在节点旁，适合放不适合写进标题的补充说明。标签和分类既用于自己归档，也用于博客面板的筛选。

## 主题

「主题」在同一列表中列出所有样式。蒸汽朋克使用黄铜铭牌、螺钉与管接头；宇宙使用深色舷窗、轨道刻度和星标连线。莫奈的画室以花园窗景和柔光为背景，梵高的画室采用钴蓝墙与赭黄色木地板。两间画室都是想象场景，缓慢变化的光照遵循系统的减少动态效果设置。墙上展示原尺寸画作，原图加载失败时显示本地习作和提示。莫奈画廊含[《睡莲》](https://commons.wikimedia.org/wiki/File:Claude_Monet_-_Water_Lilies_-_Google_Art_Project.jpg)与[《睡莲池》](https://commons.wikimedia.org/wiki/File:Claude_Monet,_The_Water-Lily_Pond_(National_Gallery,_London).jpg)，梵高画廊含[《罗讷河上的星夜》](https://commons.wikimedia.org/wiki/File:Starry_Night_Over_the_Rhone.jpg)与[《麦田与柏树》](https://www.metmuseum.org/art/collection/search/436535)。宇宙主题在一个画布中绘制连续的银河、尘埃带和星野，离线可用。

在主题列表中也可以直接选择谢尔宾斯基三角形或科赫曲线。每种背景由一个 SVG 实时绘制。对准三角形的细枝或曲线边缘滚动，放大可看见更小的重复结构，缩小可看见更大尺度的结构。平移和缩放都保持图形与脑图的相对位置，离线可用。

## 博客索引

选中节点后按 `B`，在右侧选择一篇或多篇博客。通过面板顶部的标签与分类可筛选相关文章，每个节点的标签独立保存。按波纹图标可把父节点的博客复制到子节点，再分别编辑摘录。选中文章中的正文后点剪刀，可把那一段保留为节点摘录。

桌面版可读取自己的 Hugo 博客索引。需要博客构建输出目录包含 `index.json` 和文章页面：

```bash
python3 index-blog.py /path/to/MyBlog/public \
  --output "${XDG_DATA_HOME:-$HOME/.local/share}/cuba/blog-index.js"
```

重启应用后生效。项目源码和默认安装包不包含个人博客索引。

## 数据与迁移

桌面版数据位于 `${XDG_DATA_HOME:-$HOME/.local/share}/cuba`。应用自动保存；`Ctrl+O` 可用文件管理器打开此目录。网页数据保存在当前浏览器的本地存储中。

通过「脑图项目 → 导出项目备份」保存整个工作区及本地媒体，再在另一处使用「导入项目备份」。导入会添加项目。用「导出 → 可编辑脑图」保存一张 `.cuba` 文件。它记录当前脑图的节点、连线接点、位置、样式、标签、博客摘录、视角和本地附件。用「导入项目备份」打开 `.cuba` 后可继续编辑。可下载的网络媒体会打包到文件，拒绝跨来源读取的媒体仍通过原网址加载。Markdown 用于导出文字大纲。

「脑图项目」中的 **Delete this Map** 删除当前打开的脑图，点击后会要求再次确认。需要恢复时，可在当前会话内撤销。

## 实现

画布由 HTML、CSS 和 Canvas 构成，网页版本无需前端构建。节点与连线使用 DOM 叠加在 Canvas 墨迹之上，因此标题可以直接编辑、图片和视频可以原生交互。桌面端使用 GTK 和独立的 WebKitGTK 网页面板，把搜索结果、博客文章和思维导图放在同一窗口；网页端则复用同一套 `dist/` 资源，通过 `serve.py` 或任意静态服务器打开。

技术标识保持稳定：桌面入口为 `app.cuba.MindMap`，命令与应用目录为 `cuba-mindmap`，数据目录为 `cuba`。显示名称统一为 **Cuba**。

Cuba 由 AI 辅助开发：代码、文案与设计都在 AI 协作下完成。
