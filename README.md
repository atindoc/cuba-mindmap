# cuba-mindmap

**一块可以用键盘快速搭出结构的手绘脑图画板。**

cuba 适合拆解一本书、梳理一段代码，或把照片和博客摘录放进同一张脑图。画板把空间留给内容，节点和连线按需出现。

[在线体验](https://atindoc.github.io/cuba-mindmap/) · [下载 Arch Linux 安装包](https://github.com/atindoc/cuba-mindmap/raw/main/release/cuba-mindmap-0.1.0-1-any.pkg.tar.zst)

## 界面预览

以下预览由 cuba 的画布渲染生成。

![cuba 手绘脑图界面预览](docs/canvas.png)

![Zen mode 只保留当前节点的出线分支](docs/zen.png)

![右侧博客面板及多篇文章关联](docs/blog.png)

## 安装与启动

### Arch Linux

下载 `cuba-mindmap-0.1.0-1-any.pkg.tar.zst`，在下载目录执行：

```bash
sudo pacman -U ./cuba-mindmap-0.1.0-1-any.pkg.tar.zst
```

安装后，在应用菜单搜索 **cuba-mindmap**，点击左键带黄色笔触的鼠标图标。也可以在终端运行 `cuba-mindmap`。如果桌面环境还没刷新应用列表，可先用终端命令启动。

### 注册鼠标图标（当前用户，无需 sudo）

在克隆或解压后的项目目录执行：

```bash
python3 install-user.py
```

然后从系统应用菜单搜索 **cuba-mindmap**。这个安装方式仍需要 GTK 和 WebKitGTK 运行依赖。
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

打开 [cuba-mindmap 在线版](https://atindoc.github.io/cuba-mindmap/)，即可体验脑图编辑、媒体拖拽、Zen mode 和项目备份。三点菜单中的「下载本地版」链接到 Arch 安装包。网页与桌面分别使用自己的本地存储，可用项目备份迁移。原生搜索结果由桌面版的 WebKitGTK 浏览器加载。在只托管静态文件的网页版本中，部分搜索引擎的结果需要通过桌面版查看。

若要在本地开发网页版：

```bash
python3 serve.py
```

访问终端显示的地址。这个本地服务也提供网页搜索适配。

## 基本操作

| 操作 | 默认按键或手势 |
| --- | --- |
| 新建脑图 | `Ctrl+N` |
| 打开桌面数据文件夹 | `Ctrl+O` |
| 新建自由节点 | 双击空白处 |
| 新建子节点 | `Tab`。提交标题后自动排布同一侧的兄弟分支 |
| 编辑标题、继续输入 | `Enter`，或双击标题重命名 |
| 连线 | `Shift` 点另一个节点，或从编辑中心两侧拉出箭头 |
| 调整连线起点 | 拖动线条。父节点与子节点留在原位 |
| 一键整理 | `I`。按当前左右分布整理编辑中心的分支 |
| Zen mode | `Z`。只保留当前节点和沿出线可达的内容 |
| 设为编辑中心 | 选中节点后按 `D`，或点左下角准星 |
| 打开或关闭博客面板 | `B`。在共享搜索框中搜索博客、标签或分类 |
| 添加或查看节点评论 | `O` 新增，单击卡片查看，再点评论框编辑 |
| 网页搜索选中节点 | `S` |
| 搜索并跳转到脑图节点 | `F` |
| 框选与套索 | `Ctrl` 拖动框选，或用菜单切换套索 |
| 撤销／重做 | `Ctrl+Z`／`Ctrl+Shift+Z` |

可在三点菜单的「快捷键」里调整绑定。一键整理和移动节点时，已收藏的照片与标签跟随节点；把照片拖出来即可恢复为独立节点。

## 主题

「主题」会同时切换画布、排版、节点、连线、标签和评论框。除了默认手绘、Editorial、Memphis、Blueprint、Risograph、Botanical、Metro、Neo-Brutalism、Macintosh 和 Bauhaus，也可以选择动态蒸汽朋克、浮世绘、莫奈、梵高和宇宙。启用系统的减少动态效果设置后，背景不会自行移动，仍会跟随画布平移和缩放。

浮世绘、莫奈和梵高画廊把作品固定在画布坐标里。平移会沿着不同原作的画面编辑脑图。宇宙主题的月面来自 LRO 探测器影像拼图，黑洞来自事件视界望远镜，星云来自韦布太空望远镜。热巨行星使用 NASA 的科学概念图。除了随应用提供的《神奈川冲浪里》和蒸汽朋克配图，其余画廊和天文素材通过网络读取。 [浮世绘作品](https://www.metmuseum.org/art/collection/search/39799) · [莫奈《睡莲》](https://commons.wikimedia.org/wiki/File:Monet_Water_Lilies_1916.jpg) · [梵高《麦田与柏树》](https://commons.wikimedia.org/wiki/File:Wheat-Field-with-Cypresses-(1889)-Vincent-van-Gogh-Met.jpg) · [NASA 月球拼图](https://svs.gsfc.nasa.gov/5001/) · [NASA 黑洞影像](https://science.nasa.gov/resource/first-image-of-a-black-hole/) · [ESA 韦布星云](https://esawebb.org/news/weic2216/) · [NASA 热巨行星概念图](https://science.nasa.gov/photojournal/hottest-hot-jupiter-animation-artists-concept/)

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

画布由 HTML、CSS 和 Canvas 构成，网页版本无需前端构建。Linux 桌面端使用 GTK 和独立的 WebKitGTK 网页面板，把搜索结果和脑图放在同一窗口。
