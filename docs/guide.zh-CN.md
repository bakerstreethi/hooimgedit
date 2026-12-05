# HooImgEdit 参考手册

> 项目简介见 [README](../README.zh-CN.md)。本文是完整参考（后台模式、本地编辑器、stdio MCP、重组清单）。

# HooImgEdit｜让 AI 成图继续可编辑

一张海报已经生成，只想改几个字、调整颜色或换张照片，不必每次重新生图。
HooImgEdit 提供本地文字识别、可编辑图层候选、Inline 编辑、图位替换和 PNG
导出，并可通过 MCP 被 AI 助手调用。

[English](../README.md) · [Skill](../skills/hooimgedit/SKILL.md) ·
[实际验收记录](verification.json)

![双语本地编辑器与自动识别的原创示例](editor.png)

**当前为实验版 0.1.0**。工具可以运行，不代表任何海报都能无损还原；复杂背景
清字、异型边界、细小文字和精确字体仍需检查。

## 两种使用方式

| | **后台模式** | **编辑器模式** |
|---|---|---|
| 谁来操作 | AI 助手（Skill / MCP）或一条命令 | 你自己，在浏览器里 |
| 界面 | 无：给出旧文字和新文字，直接得到 PNG | 本机编辑器：点选、输入、拖动、拖入照片 |
| 适合 | “把标题改成……”、同一张海报批量出多个版本 | 精细排版、凭眼睛挑图 |
| 模型调用 | 无（助手只发一条很短的请求） | 无 |

两种方式操作的是同一份底稿：后台改完后，可用 `hooimgedit serve --doc <id>`
打开编辑器继续手动微调。

## 后台模式（无需浏览器）

```bash
# 首次识别（有缓存），替换文字，在原图旁生成新 PNG：
hooimgedit edit poster.png -r "MAKE ROOM" "慢下来" -r "SLOW DAYS" "好日子"
# 指定输出文件、按图层 ID 改字、替换识别到的图位：
hooimgedit edit poster.png -l t1 "新标题" -i image-0 new-photo.jpg -o out.png
# 只查看可编辑内容（图层 ID、文字、位置，不含图片数据）：
hooimgedit analyze poster.png
```

每条命令只输出一个 JSON（`output`、`changed`、`warnings`；失败时给出 `error`
和可选的 `candidates`），便于 AI 助手低成本读取。

- **匹配规则**：`-r 旧 新` 先按整行精确匹配，再按行内一部分匹配（只替换这一
  部分：`FOR SLOW DAYS` 中的 `SLOW DAYS` 改后得到 `FOR 好日子`），最后才是近似
  匹配（会给出警告）。有歧义或找不到时直接报错并列出候选图层，不会猜测。
- **要么全成，要么全不改**：同一次调用中任何一处无法应用，都不会保存任何改动。
- **尽量贴近原图**：新文字落在原文字的基线上，沿用原颜色，并通过原图笔画密度
  判断常规或粗体。比原文框更长的文字会自动缩小（最多缩到一半），可用
  `--no-fit` 关闭；缩小或仍放不下时都会给出警告。
- **如实提示薄弱处**：识别器没能匹配字体时（小字号、低对比度文字），仍会用
  从原图取得的颜色和字号完成修改，并提示调用方检查这一图层。
- **底稿会记住修改**：识别结果按图片像素缓存。再次对*原始*海报执行 `edit` 会在
  之前的改动上继续，请引用当前文字；若想当作全新海报，请对导出的 PNG 操作。
- **字体**：使用本机字体。品牌字体（`.ttf`、`.otf`、`.ttc`，文件名含字体族名）
  放入 `$HOOIMGEDIT_FONTS` 或 `<数据目录>/fonts` 会被优先使用。中文需要 CJK 字体，
  例如 Noto Sans CJK。

后台渲染器（`hooimgedit/render.py`）与编辑器的 PNG 导出遵循同一套方法，但是
独立实现，所以与浏览器导出的 PNG 可能有一两个像素的差别。

## 重组艺术字海报（实验性）

后台模式适合文字规整、版式规则的海报。对艺术字、贴纸风抠图、涂鸦装饰，`recompose`
换了一条路：**AI 看一遍海报，写出一份只含粗略框的清单；之后所有像素工作由工具完成，
不再调用模型。**

```bash
hooimgedit recompose poster.jpg manifest.json -o out.png
```

```json
{"subjects": [{"box": [140,770,585,1185]},
              {"box": [640,600,885,1175], "mode": "color"}],
 "texts":    [{"box": [190,88,715,455], "styleBox": [195,95,700,205],
               "text": "冬天去罗浮敦\n过圣诞", "place": [90,110,810,420]}],
 "background": {"path": "scene.jpg", "focus": [0.96, 0.5]},
 "decor":    [{"source": [90,50,830,470], "mode": "keep"}]}
```

- **subjects**：要保留的主体，每个给一个粗框。工具用小型显著性模型作先验、白色贴纸描边作
  线索，再用 GrabCut 精修得到像素级边缘。`mode: "rect"` / `"color"` 处理先验漏掉的东西
  （道具、树枝）；`exclude` 用来排除旧背景的残留。
- **texts**：`box` 是旧文字，`styleBox` 是用来取样式的一行干净文字。工具量出填充色、描边色
  和描边宽度，擦掉旧字（修复），再按该样式写新字。使用的是本机已安装的中日韩字体，所以字形
  只是**接近**手绘字，不会完全相同。
- **background**：替换主体以外的全部内容，`focus` 指定照片保留哪一部分。
- **decor**：把火花、雪花这类细线条涂鸦提成小贴纸，原位保留，或重新随机撒布
  （`"mode": "scatter"`，配合 `area`、`count`）。
- **outline**：`{"width": 7, "inner": {...}}` 按主体蒙版重画贴纸描边，用于换人之后。已实现并有
  单元测试，尚未在真实换人案例上验证。

安装抠图依赖：`pip install "hooimgedit[cutout]"`。首次运行会下载 44 MB 模型（silueta，带校验）
到 `<数据目录>/models`。没有 `onnxruntime` 或没有网络时，`recompose` 仍可运行，只用框内抠图，
并在 `warnings` 里说明。MCP 工具名：`recompose_poster`（现共 8 个工具）。

**一张海报上的实测**（[详情](case-study-lofoten.md)）：AI 自己写图像代码约用 1.7 万输出
token；清单方式约 0.3 万，结果接近但不完全相同，仍有小残留需要 AI 检查。请按实验功能看待。

## 可点击编辑的图层，以及 AI 对话里的编辑器（实验性）

同一份清单也可以生成**可编辑图层**，而不是直接出 PNG，让人来做最后的修改：

```bash
hooimgedit layers poster.png manifest.json   # texts 里写海报上“当前”的文字
```

浏览器编辑器里：点文字框直接打字（不调用模型）；左侧“图片”区可上传或粘贴图片，把缩略图拖到图位上，或先选中图位再点缩略图。贴纸、标签和撕边因为不在图位蒙版内，会保留在照片上方。

给 AI 平台用的两种方式，都不需要本地服务：

- `hooimgedit html 文档ID -o editor.html`：为一份图层文档生成单个 HTML 页面（我们用它发布过 Claude 页面）。
- MCP 工具 **`open_poster_editor`**（`path`、`manifest`）：把图层文档放在返回值的 `_meta` 里，并声明 `ui://hooimgedit/editor` 资源（`text/html;profile=mcp-app`），支持 MCP Apps 的宿主可以在对话里显示编辑器，并传入任意海报。同一页面也可以通过“打开图层文件”打开任何图层 `.json`。

**状态：** 页面和协议消息有测试和模拟宿主覆盖，但没有在真实的 Claude 或 ChatGPT 客户端里验证。沙箱页面的下载被拦截，所以导出会弹出图片，长按/右键保存。任意新海报的图层，仍然需要 AI 先写一次清单，页面本身不做 OCR。实测成本见[菜单海报案例](case-study-menu.md)。

## 在线服务

`hooimgedit serve-remote` 是在线模式：HTTP 方式的 MCP、一次性上传地址、可分享的编辑器链接、API 密钥。AI 先调用 `create_upload`，把图送到该地址，再用上传 ID 和清单调用 `open_poster_editor`；所有像素处理都在服务里完成，返回一个链接。部署、安全规则和尚未完成的部分（账号、OAuth、配额、清理）见 [docs/hosted.md](hosted.md)。

## 安装和编辑器

需要 Python 3.10+。macOS 需要 Xcode Command Line Tools；Linux 需要安装
Tesseract 与 `eng`、`chi_sim` 语言包。字体使用本机已有字体，不分发字体文件。

```bash
git clone https://github.com/bakerstreethi/hooimgedit.git
cd hooimgedit
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
hooimgedit serve
```

打开终端显示的本机链接，上传 `examples/slow-days.png` 或自己的海报。点击选中
图层，双击文字直接输入；右侧调整字体、字号、字色和对齐；拖动框或角点调整位置
和大小。把新图片拖进识别到的图位即可替换。点击空白取消选中，“预览”隐藏控件。
“保存”保留图层与成图，“导出 PNG”下载当前结果。右上角切换中英文。

原图、图层、局部修复、蒙版、原始色盘和导出图保存在
`~/.local/share/hooimgedit`，可通过 `HOOIMGEDIT_DATA` 更改目录。普通编辑不调用
AI 模型；再次打开已有底稿也不会重新清理。首次本地 OCR 和字体拟合可能需要数十秒。

## 给 AI 助手调用

在支持本地 stdio MCP 的客户端中添加：

```json
{"mcpServers":{"hooimgedit":{"command":"/绝对路径/hooimgedit/.venv/bin/hooimgedit","args":["mcp"]}}}
```

工具包括识别图片、打开编辑器、读取精简图层信息、更新文字、替换图位、导出 PNG，
`recompose_poster`，以及 **`edit_poster`**。后台改图请用 `edit_poster`：一次调用完成识别（有缓存）、
替换文字或照片并返回 PNG 路径，不需要浏览器。`export_png` 在编辑器没有保存当前
PNG 时会自动无界面渲染。`open_editor` 以及 `edit_poster` 返回的 `editor` 链接可用于
手动微调；MCP 进程运行期间链接可用。它是本机浏览器界面，尚非所有平台内嵌的
MCP App。

示例请求：“用 HooImgEdit 把这张海报的标题改成……，其余设计保持不变。”助手只调用
一次 `edit_poster`，返回的是精简信息而不是图片数据，每次修改只需几百 tokens，而不是
重新生成一张图。`output` 必须是新的 `.png` 路径（默认不覆盖已有文件，除非设置
`overwrite`），不指定则写入数据目录。参数示例：

```json
{"path": "/本机路径/poster.png",
 "edits": [{"find": "MAKE ROOM", "replace": "慢下来"},
           {"layer": "t3", "text": "新的说明文字", "color": "#21483f"}],
 "images": [{"frame": "image-0", "path": "/本机路径/new-photo.png"}],
 "output": "/本机路径/poster-v2.png", "autoFit": true}
```

Skill 位于 `skills/hooimgedit`，写明了触发场景和调用流程；仅安装 Skill 不会自动安装
或启动 Python 工具。配置和完整工具名见英文说明。

## 适用范围和边界

适合 AI 海报完成后的局部修改、社媒配图文字调整，以及自有图片的局部替换。
未修改区域保留原图像素；改字时使用原位置补丁，再绘制新文字。

字体是本机渲染比对得到的候选，不能保证等于生成模型“使用的字体”。图片框目前
主要识别纯色表面包围的大块摄影区域，复杂拼贴并非通用识别。异型窗口可使用固定
透明蒙版，边框装饰作为独立透明层保留；新照片内部的手绘效果不会自动重画。
复杂背景仍可能残影。暂不含多人云同步、完整撤销历史或生产级远程身份认证。

Linux + Tesseract 的识别比 macOS + Apple Vision 粗糙：小字号或低对比度文字可能漏识别
或被拆开（一行字的一部分可能仍留在原图像素中），字体拟合也可能失败。后台模式会把
这类图层作为警告返回，发布前请检查。所有处理都在你自己的机器上运行，目前没有托管或
多用户服务。

## 开源范围

代码采用 AGPL-3.0（此前版本为 MIT）；随包两张海报及替换插画为本项目程序绘制的 CC0 原创示例。
没有包含商业模板、客户作品、品牌文件、私有海报、API 密钥或字体二进制。
第三方依赖遵循各自许可证，早期私有原型未被分发或重新授权。

欢迎提交有使用权的失败样例和明确复现步骤。希望这个小工具，让“生成之后还能
轻松修改”成为常规工作方式。觉得有帮助，也欢迎 Star 和参与改进。
