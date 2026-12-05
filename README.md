<p align="center"><img src="docs/banner.svg" alt="HooImgEdit — Edit the image. Keep the design." width="100%"></p>

<p align="center">
  <img alt="License" src="https://img.shields.io/badge/license-AGPL--3.0-7950d1">
  <img alt="Type" src="https://img.shields.io/badge/type-agent%20skill%20%2B%20MCP-4b2fa0">
  <img alt="Status" src="https://img.shields.io/badge/status-experimental-e0a800">
</p>

<p align="center"><b>English</b> · <a href="#中文说明">中文说明</a></p>

**Turn a finished AI poster into an editor. Tap the text to retype it. Tap a photo to swap it. Nothing else changes.**

AI image models make gorgeous posters, but the words are baked into the pixels: fix one typo and the whole picture is regenerated. HooImgEdit lets your AI look at the poster **once**, then builds editable text and photo layers with ordinary code. Editing afterwards costs no AI tokens.

![How it works](docs/flow.svg)

## Install

HooImgEdit is a skill: one folder with a `SKILL.md`. Put it where your agent reads skills.

```bash
# Claude Code
git clone https://github.com/bakerstreethi/hooimgedit.git ~/.claude/skills/hooimgedit

# Codex / other agents that read skills
git clone https://github.com/bakerstreethi/hooimgedit.git ~/.agents/skills/hooimgedit
```

**Claude.ai (web or phone):** Settings → Capabilities → Skills → upload [`dist/hooimgedit-skill.zip`](dist/hooimgedit-skill.zip).
**ChatGPT, Gemini, anything else:** paste this repo address and say *"Read SKILL.md in this repo and follow it."*

Then send a poster and say: *"Use HooImgEdit so I can edit this poster."* The skill installs its own Python package the first time it runs.

### No skills on your platform? Use the online service

Add this as an MCP connector: `https://hooimgedit.onrender.com/mcp` (free preview; may take a minute to wake; files are not kept; do not send confidential material). Per-platform steps: [docs/quickstart.md](docs/quickstart.md) · copy-paste prompts: [docs/prompts.md](docs/prompts.md).

## How it works

1. You send a poster. The AI looks at it once and writes rough coordinates (a *manifest*: text lines, photo areas).
2. `hooimgedit page poster.png manifest.json` does every pixel step (erase old lettering, measure colour and size, cut out photo areas) and writes **one HTML editor page**.
3. The page opens in the chat or in your browser. Edit, then export a PNG.

## Honest limits

- Experimental (v0.1). OCR, cut-outs and font matching are approximate; review before publishing.
- The AI writes the coordinates; sloppy boxes give sloppy layers.
- The online preview has no accounts or quotas and forgets files on restart.
- Not every chat client can display the page inline; the file or link always works.
- Our test status: the engine and the hosted service pass our automated tests; the install routes above have **not yet been tried on real Claude.ai, ChatGPT or Gemini**.

## More

[Reference](docs/guide.md) · [Hosted service](docs/hosted.md) · [Architecture](docs/architecture.md) · [Open-source plan](docs/open-source-strategy.md) · [Licence notes](NOTICE.md) · [Trademark](TRADEMARK.md)

Development: `pip install -e ".[cutout]" && python -m pytest tests`. Licence: **AGPL-3.0** (see [LICENSE](LICENSE)); earlier versions were MIT.

---

## 中文说明

**把 AI 生成的海报变成可编辑的页面：点文字直接改字，点照片直接换图，其余部分一像素不变。**

AI 画图模型做的海报很好看，但字是画进像素里的，改一个错别字就要整张重画。HooImgEdit 让你的 AI 只看一遍海报，之后的拆图层、擦旧字、抠图都由普通代码完成，后续编辑不再消耗 AI。

### 安装

HooImgEdit 是一个 skill：一个带 `SKILL.md` 的文件夹，放到你的 AI 读取 skill 的位置即可。

```bash
# Claude Code
git clone https://github.com/bakerstreethi/hooimgedit.git ~/.claude/skills/hooimgedit

# Codex 或其他支持 skill 的助手
git clone https://github.com/bakerstreethi/hooimgedit.git ~/.agents/skills/hooimgedit
```

**Claude.ai（网页或手机）：** 设置 → 功能 → Skills → 上传 [`dist/hooimgedit-skill.zip`](dist/hooimgedit-skill.zip)。
**ChatGPT、Gemini 或其他：** 把本仓库地址发给它，说"读取这个仓库里的 SKILL.md 并照做"。

然后发一张海报，说："用 HooImgEdit 让我能编辑这张海报。" 第一次运行时 skill 会自己安装所需的 Python 包。

### 平台不支持 skill？用在线服务

添加 MCP 连接器：`https://hooimgedit.onrender.com/mcp`（免费预览版，首次可能要等一分钟唤醒；文件不会长期保存；请勿发送机密内容）。各平台步骤见 [docs/quickstart.md](docs/quickstart.md)，可复制的提示词见 [docs/prompts.md](docs/prompts.md)。

### 原理

1. 你发海报，AI 只看一遍，写出大致坐标（文字行、照片区域）。
2. `hooimgedit page poster.png manifest.json` 完成所有像素工作（擦旧字、测颜色和字号、抠照片区），生成**一个 HTML 编辑页**。
3. 页面在对话里或浏览器里打开，改完导出 PNG。

### 现阶段的限制

- 实验版（v0.1）。文字识别、抠图、字体匹配都是近似的，发布前请检查。
- 坐标由 AI 给出，框画得粗，图层就粗。
- 在线预览版没有账号和配额，重启后文件会丢失。
- 并非所有聊天客户端都能在对话里直接显示页面；文件或链接始终可用。
- 测试状态：引擎和在线服务已通过自动测试；上面的安装方式**尚未在真实的 Claude.ai、ChatGPT、Gemini 上试过**。

### 更多

[参考手册](docs/guide.zh-CN.md) · [在线服务](docs/hosted.md) · [架构](docs/architecture.md) · [开源策略](docs/open-source-strategy.md)

许可证：**AGPL-3.0**（见 [LICENSE](LICENSE)）；早期版本为 MIT。
