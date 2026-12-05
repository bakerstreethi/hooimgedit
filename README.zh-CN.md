# HooImgEdit｜让 AI 成图继续可编辑

一张海报已经生成，只想改几个字、调整颜色或换张照片，不必每次重新生图。
HooImgEdit 提供本地文字识别、可编辑图层候选、Inline 编辑、图位替换和 PNG
导出，并可通过 MCP 被 AI 助手调用。

[English](README.md) · [Skill](skills/hooimgedit/SKILL.md) ·
[实际验收记录](docs/verification.json)

![双语本地编辑器与自动识别的原创示例](docs/editor.png)

**当前为实验版 0.1.0**。工具可以运行，不代表任何海报都能无损还原；复杂背景
清字、异型边界、细小文字和精确字体仍需检查。

## 安装和使用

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

工具包括识别图片、打开编辑器、读取精简图层信息、更新文字、替换图位和取得已保存
PNG 路径。MCP 进程运行期间，本地编辑器链接可用。它是本机浏览器界面，尚非所有
平台内嵌的 MCP App。Skill 位于 `skills/hooimgedit`；仅安装 Skill 不会自动安装或
启动 Python 工具。配置和完整工具名见英文说明。

## 适用范围和边界

适合 AI 海报完成后的局部修改、社媒配图文字调整，以及自有图片的局部替换。
未修改区域保留原图像素；改字时使用原位置补丁，再绘制新文字。

字体是本机渲染比对得到的候选，不能保证等于生成模型“使用的字体”。图片框目前
主要识别纯色表面包围的大块摄影区域，复杂拼贴并非通用识别。异型窗口可使用固定
透明蒙版，边框装饰作为独立透明层保留；新照片内部的手绘效果不会自动重画。
复杂背景仍可能残影。暂不含多人云同步、完整撤销历史或生产级远程身份认证。

## 开源范围

代码采用 MIT；随包两张海报及替换插画为本项目程序绘制的 CC0 原创示例。
没有包含商业模板、客户作品、品牌文件、私有海报、API 密钥或字体二进制。
第三方依赖遵循各自许可证，早期私有原型未被分发或重新授权。

欢迎提交有使用权的失败样例和明确复现步骤。希望这个小工具，让“生成之后还能
轻松修改”成为常规工作方式。觉得有帮助，也欢迎 Star 和参与改进。
