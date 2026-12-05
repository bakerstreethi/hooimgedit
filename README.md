<p align="center"><img src="docs/banner.svg" alt="HooImgEdit — Edit the image. Keep the design." width="100%"></p>

<p align="center">
  <img alt="License" src="https://img.shields.io/badge/license-AGPL--3.0-7950d1">
  <img alt="Type" src="https://img.shields.io/badge/type-agent%20skill-4b2fa0">
  <img alt="Image model" src="https://img.shields.io/badge/image%20model-none-172135">
  <img alt="Status" src="https://img.shields.io/badge/status-experimental-e0a800">
</p>

<p align="center"><b>English</b> · <a href="#中文说明">中文说明</a></p>

# HooImgEdit: edit the text and photos inside an AI-generated poster, without regenerating it

**An agent skill for Claude, Codex and other AI assistants.** Send a poster, say what to change. The words change; every other pixel stays exactly as it was.

| Before (what the AI gave you) | After (one sentence to your AI, about 3 seconds) |
|---|---|
| <img src="docs/cases/zh-before.png" width="300"> | <img src="docs/cases/zh-after.png" width="300"> |

*Three lines of lettering translated to Chinese. Photo, colours and layout untouched. Real output, 720×960 px, [how it was made](docs/cases/README.md).*

## The problem

AI image models draw text as pixels. One typo, one wrong price, one date that changed, and the usual fix is to ask for the whole picture again. Then the layout drifts, the faces change, the new text has a new typo, and every try costs time and tokens.

HooImgEdit works the other way round. Your AI **looks at the poster once** and says where the text and photos are. Ordinary code then erases the old lettering, matches colour and size, and puts the new words in place. Nothing is redrawn, so nothing else can change.

## What it can do

| You say | What happens | Page |
|---|---|---|
| "Fix the typo in the title" / "change 2024 to 2025" / "new price is £12" | Only that text is replaced, in matching colour and size | [Fix text](docs/scenarios/fix-text.md) |
| "Translate this poster into Chinese" | Every line is replaced, layout kept | [Translate](docs/scenarios/translate-poster.md) |
| "Swap this photo for mine" | The photo area is replaced; torn edges, frames and stickers stay | [Swap a photo](docs/scenarios/swap-photo.md) |
| "I want to type it myself" | You get one page: tap a line to retype, tap a photo to replace it, export a PNG | [Hand editor](docs/scenarios/hand-editor.md) |
| "New background, keep the people" (experimental) | Subjects are cut out and put on the new scene | [Change background](docs/scenarios/change-background.md) |

Works on posters, menus, flyers, covers, event cards and social-media images, in Latin and Chinese lettering.

## See it work

**Change a word.** "SCENIC ROUTE" → "SLOW ROUTE", "MORE ROOM" → "MORE VIEW". Colour and weight carried over; the new font is a close look-alike, not the original typeface.

| Before | After |
|---|---|
| <img src="docs/cases/text-before.png" width="300"> | <img src="docs/cases/text-after.png" width="300"> |

**Swap a photo, keep the torn paper edge and the red sticker.** The new picture is original CC0 art made for this demo.

| Before | New photo | After |
|---|---|---|
| <img src="docs/cases/photo-before.png" width="230"> | <img src="docs/cases/new-photo.png" width="230"> | <img src="docs/cases/photo-after.png" width="230"> |

**Edit it yourself.** The skill can also hand you one page where you tap and type, with no more AI use.

<img src="docs/editor.png" width="640" alt="The click-to-type editor page">

## Why not just regenerate, or open Photoshop or Canva

| | Ask the image model again | Photoshop / Canva by hand | **HooImgEdit** |
|---|---|---|---|
| Rest of the design | Redrawn, usually drifts | Unchanged | **Unchanged (same pixels)** |
| New text correct | Often garbled, especially Chinese | Correct | **Correct (it is real text)** |
| Effort | One prompt, many retries | Rebuild the text layers by hand, match the font | **One sentence; layers are built for you** |
| Works from a chat | Yes | No | **Yes, including on a phone** |
| AI cost per extra tweak | A whole new image | None | **None** |

Measured cost of one hard job (swap the background and title of a stylised poster): the assistant writing its own image code needed 11 requests and 16,943 output tokens; with `recompose` it needed 3 requests and 3,586. The saving comes from the AI no longer writing segmentation code and retrying. Full numbers and an honest case where there was no saving: [docs/case-study-lofoten.md](docs/case-study-lofoten.md), [docs/case-study-menu.md](docs/case-study-menu.md).

## Install

It is a skill: one self-contained folder (`skills/hooimgedit/`) with a `SKILL.md` and the code it runs. Pick the line that matches where you use AI:

**Coding agents (Claude Code, Codex, Cursor, Copilot, Gemini CLI and more): one command**
```bash
npx skills add bakerstreethi/hooimgedit
```
or, with the GitHub CLI: `gh skill install bakerstreethi/hooimgedit`. Both copy the skill into the right folder for your agent. *(These are the standard installers of the open Agent Skills ecosystem; we have not yet run them against this repository ourselves, so tell us if one fails.)*

**Claude.ai and ChatGPT (web, iPhone, Android): upload once**
Download [`dist/hooimgedit-skill.zip`](https://github.com/bakerstreethi/hooimgedit/raw/main/dist/hooimgedit-skill.zip) and upload it in the skills settings (ChatGPT: Plugins, Skills). Updating means uploading the new zip.

**Claude Code plugin marketplace**
```
/plugin marketplace add bakerstreethi/hooimgedit
/plugin install hooimgedit@hooimgedit
```

**Manual, any agent that reads `SKILL.md`:** copy the folder `skills/hooimgedit/` into that agent's skills folder (for example `~/.claude/skills/`, `~/.codex/skills/`, `.agents/skills/` in a project). The format is the open [Agent Skills](https://agentskills.io) standard: a folder named like the skill, with `SKILL.md` (`name`, `description`) plus its files; nothing is specific to one vendor.

**What we have actually run:** the skill folder copied to a fresh location and run with `python3 -I hoo.py recompose|page` (works); the front matter checked against the standard by a test on every change. **Not yet run by us:** `npx skills add`, `gh skill install`, the Claude Code marketplace, and uploads to Claude.ai / ChatGPT / Gemini. If one fails, send us the error text.

**A `git clone` alone is not an install.** It only copies files; an assistant sees them only if they sit in the folder it reads skills from, and a chat sandbox forgets them when the conversation ends.

This is the **lean build**: pure Python, no web server, no network, no subprocess, so a host can approve it. It builds the editor page (`page`) or a PNG (`recompose`) from the positions your AI writes. The automatic text recognition (`edit`, needs Tesseract) is in the full package: `pip install .` then `hooimgedit edit`; its instructions are in [docs/SKILL-full.md](docs/SKILL-full.md).

Then send a picture and just say what you want ("change 2024 to 2026", "edit this poster"). The skill is chosen automatically; if your assistant does not pick it, add "use HooImgEdit". It needs Python with numpy, opencv-python-headless and Pillow; if one is missing, the launcher tells the AI the `pip install` line. Rebuild the folder and the zip with `python3 scripts/build_skill.py`.

## How it works

1. **The AI looks once.** It writes a short manifest: where each line of text is and what it says, where the photo areas are.
2. **Code does the pixel work** (erase old lettering, measure colour and size, build layers, cut photo areas). No image model is called.
3. **You get a PNG or an editor page.** `hoo edit` writes a PNG; `hoo page` writes one HTML file you can open in the chat or in any browser.

More: [docs/architecture.md](docs/architecture.md) · [reference](docs/guide.md).

## FAQ

**Can I edit text in an AI-generated image without regenerating it?** Yes, that is what this does: it replaces the text pixels locally and leaves everything else untouched.

**Does it use an image model?** No. After the AI reads the poster once, everything is ordinary image processing, so there is no per-edit AI cost.

**Does it work on my phone?** Yes where your assistant offers skills in a cloud environment (Claude.ai on web and phone, Claude Code on the web). You send the poster in the chat; nothing is uploaded elsewhere.

**Will the font match?** Colour, size and weight are measured and carried over; the font is a close look-alike, not the original typeface. Stylised lettering can be redone with `recompose`.

**Does it work with Chinese text?** Yes, both directions. See the [translation example](docs/scenarios/translate-poster.md).

**Is it free?** The code is open source under AGPL-3.0 and free to use.

## Honest limits

- Experimental (v0.1). Not lossless recovery of the original design file; always look at the result.
- OCR can miss small text or split a line; the AI can give the lines instead (route B).
- Busy photo backgrounds can leave faint ghosts after the old text is removed.
- The AI writes the coordinates; sloppy boxes give sloppy layers.
- Tested here: the engine (automated tests plus the demos above). **Not yet tested by us on real Claude.ai, ChatGPT or Gemini installs.**

## More

[Scenarios](docs/scenarios/) · [Case studies](docs/cases/README.md) · [Reference guide](docs/guide.md) · [Architecture](docs/architecture.md) · [Open-source plan](docs/open-source-strategy.md) · [Notice](NOTICE.md) · [Trademark](TRADEMARK.md)

Development: `pip install -e ".[cutout]" && python -m pytest tests`. Licence: **AGPL-3.0** ([LICENSE](LICENSE)); earlier versions were MIT.

---

## 中文说明

# HooImgEdit：改 AI 生成海报里的文字和照片，不用重新生成

**给 Claude、Codex 等 AI 助手用的技能（skill）。** 发一张海报，说要改什么。文字改掉，其他像素一个都不动。

| 改之前（AI 给你的图） | 改之后（对 AI 说一句话，约 3 秒） |
|---|---|
| <img src="docs/cases/zh-before.png" width="300"> | <img src="docs/cases/zh-after.png" width="300"> |

*三行文字译成中文，照片、颜色、版式都没动。真实输出，720×960 像素，[制作过程](docs/cases/README.md)。*

### 解决什么问题

AI 画图模型把文字画成像素。错一个字、价格变了、日期改了，常见办法就是让它重新画一张。结果版式漂移、人脸变了、新文字又错一个字，每试一次都花时间和 token。

HooImgEdit 反过来做：AI **只看一遍海报**，说出文字和照片在哪，之后由普通代码擦掉旧字、匹配颜色和字号、把新字放回去。没有任何地方被重画，所以其他部分不可能变。

### 能做什么

| 你说 | 发生什么 | 页面 |
|---|---|---|
| "把标题的错字改掉"/"2024 改成 2025"/"价格改成 ¥88" | 只替换那段文字，颜色和字号匹配 | [改文字](docs/scenarios/fix-text.md) |
| "把这张海报翻译成中文" | 每一行都替换，版式保留 | [翻译海报](docs/scenarios/translate-poster.md) |
| "把这张照片换成我的" | 换掉照片区域，撕纸边、边框、贴纸保留 | [换照片](docs/scenarios/swap-photo.md) |
| "我想自己改" | 得到一个页面：点文字直接改，点照片直接换，导出 PNG | [手动编辑器](docs/scenarios/hand-editor.md) |
| "换背景，人物保留"（实验） | 抠出人物放到新场景 | [换背景](docs/scenarios/change-background.md) |

适用于海报、菜单、传单、封面、活动卡片、社交媒体图，支持中英文字。

### 效果

**改文字。** "SCENIC ROUTE" → "SLOW ROUTE"，"MORE ROOM" → "MORE VIEW"。颜色、粗细保留，新字体是相近的字体，不是原字体。

| 之前 | 之后 |
|---|---|
| <img src="docs/cases/text-before.png" width="300"> | <img src="docs/cases/text-after.png" width="300"> |

**换照片，保留撕纸边和红色圆环。** 新图片是为演示原创的 CC0 画作。

| 之前 | 新照片 | 之后 |
|---|---|---|
| <img src="docs/cases/photo-before.png" width="230"> | <img src="docs/cases/new-photo.png" width="230"> | <img src="docs/cases/photo-after.png" width="230"> |

**自己动手改。** 技能也能交给你一个页面，点文字改字，之后不再消耗 AI。

<img src="docs/editor.zh-CN.png" width="640" alt="点击即可改字的编辑页面">

### 为什么不直接重新生成，或用 Photoshop、Canva

| | 让画图模型再生成 | Photoshop / Canva 手工改 | **HooImgEdit** |
|---|---|---|---|
| 其余设计 | 被重画，通常会变 | 不变 | **不变（同样的像素）** |
| 新文字是否正确 | 常常乱码，中文尤其 | 正确 | **正确（是真实文字）** |
| 工作量 | 一句话，但要反复试 | 手工重建文字层、找字体 | **一句话，图层自动建好** |
| 能在聊天里用 | 能 | 不能 | **能，手机也行** |
| 再改一处的 AI 成本 | 又一张新图 | 无 | **无** |

实测一个较难的任务（给风格化海报换背景和标题）：助手自己写图像代码用了 11 次请求、16,943 个输出 token；用 `recompose` 是 3 次请求、3,586 个 token。省在 AI 不用再写抠图代码和反复试错。完整数据，以及一个没省下 token 的案例：[案例一](docs/case-study-lofoten.md)、[案例二](docs/case-study-menu.md)。

### 安装

它是一个 skill：一个自包含的文件夹（`skills/hooimgedit/`），里面有 `SKILL.md` 和它运行的代码。按你用 AI 的地方选一行：

**编程类助手（Claude Code、Codex、Cursor、Copilot、Gemini CLI 等）：一条命令**
```bash
npx skills add bakerstreethi/hooimgedit
```
或用 GitHub CLI：`gh skill install bakerstreethi/hooimgedit`。两者都会把 skill 放进你的助手读取的文件夹。*（这是开放 Agent Skills 生态的标准安装器；我们还没有亲自对这个仓库跑过，如果失败请告诉我们。）*

**Claude.ai、ChatGPT（网页、iPhone、Android）：上传一次**
下载 [`dist/hooimgedit-skill.zip`](https://github.com/bakerstreethi/hooimgedit/raw/main/dist/hooimgedit-skill.zip)，在 skill 设置里上传（ChatGPT：Plugins → Skills）。更新就是再传新的 zip。

**Claude Code 插件市场**
```
/plugin marketplace add bakerstreethi/hooimgedit
/plugin install hooimgedit@hooimgedit
```

**手动安装，任何读取 `SKILL.md` 的助手：** 把 `skills/hooimgedit/` 整个文件夹复制到该助手的 skills 目录（例如 `~/.claude/skills/`、`~/.codex/skills/`，或项目里的 `.agents/skills/`）。格式是开放的 [Agent Skills](https://agentskills.io) 标准：文件夹名等于 skill 名，里面有 `SKILL.md`（`name`、`description`）和它用到的文件，没有任何一家专有的东西。

**我们实际验证过的：** 把 skill 文件夹复制到全新位置，用 `python3 -I hoo.py recompose|page` 运行（正常）；每次改动都有测试按标准检查 front matter。**我们还没亲自跑过：** `npx skills add`、`gh skill install`、Claude Code 市场，以及上传到 Claude.ai / ChatGPT / Gemini。哪个失败了，把报错发给我们。

**只 `git clone` 不算安装。** 它只是复制文件；助手只有在文件放进它读取 skill 的文件夹时才看得到，而对话沙盒在对话结束后就会忘掉。

这是**精简版**：纯 Python，没有网页服务、不联网、不起子进程，平台更容易放行。它根据 AI 给出的位置生成编辑页（`page`）或 PNG（`recompose`）。自动文字识别（`edit`，需要 Tesseract）在完整包里：`pip install .` 后用 `hooimgedit edit`，说明见 [docs/SKILL-full.md](docs/SKILL-full.md)。

然后发一张图，直接说需求（"把 2024 改成 2026"、"我要编辑这张海报"）。skill 会被自动选中；没选就加一句"用 HooImgEdit"。需要 Python 和 numpy、opencv-python-headless、Pillow；缺什么，启动脚本会告诉 AI 要装什么。重新生成文件夹和 zip：`python3 scripts/build_skill.py`。

### 原理

1. **AI 看一遍。** 写一份简短清单：每行文字在哪、写的是什么，照片区域在哪。
2. **代码做像素工作**（擦旧字、测颜色和字号、建图层、抠照片区），不调用画图模型。
3. **得到 PNG 或编辑页。** `hoo edit` 输出 PNG；`hoo page` 输出一个 HTML 文件，可在对话里或任何浏览器里打开。

更多：[架构](docs/architecture.md) · [参考手册](docs/guide.zh-CN.md)。

### 常见问题

**能不重新生成就改 AI 图里的字吗？** 能，这正是它做的事：本地替换文字像素，其他部分不动。

**用到画图模型吗？** 没有。AI 读完海报后，全部是普通图像处理，所以每次修改没有 AI 成本。

**手机上能用吗？** 能，前提是你的助手提供云端环境里的 skill（Claude.ai 网页和手机、网页版 Claude Code）。你在对话里发海报，不用传到别处。

**字体会一样吗？** 颜色、字号、粗细是测量后保留的；字体是相近的，不是原字体。风格化字体可以用 `recompose` 重做。

**支持中文吗？** 支持，两个方向都可以，见[翻译示例](docs/scenarios/translate-poster.md)。

**免费吗？** 代码以 AGPL-3.0 开源，可免费使用。

### 现阶段的限制

- 实验版（v0.1）。不是对原设计文件的无损还原，请务必检查结果。
- 文字识别可能漏掉小字或把一行拆开；可以改由 AI 直接给出文字行（路线 B）。
- 复杂照片背景上擦字后可能留下淡淡的痕迹。
- 坐标由 AI 给出，框画得粗，图层就粗。
- 测试情况：引擎（自动测试加上面的示例）。**尚未在真实的 Claude.ai、ChatGPT、Gemini 上试过。**

### 更多

[场景](docs/scenarios/) · [案例](docs/cases/README.md) · [参考手册](docs/guide.zh-CN.md) · [架构](docs/architecture.md) · [开源策略](docs/open-source-strategy.md)

许可证：**AGPL-3.0**（见 [LICENSE](LICENSE)）；早期版本为 MIT。
