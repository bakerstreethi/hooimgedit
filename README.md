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

## Where it fits in your work

You already have the picture: a poster an AI made, a flyer a designer sent as a PNG, a screenshot. Something in it has to change, and you do not have the source file. This is for that moment.

| Your situation | What you tell your AI | What you get back |
|---|---|---|
| A price, date or typo changed after the poster was made | "Change the price to £12 and the date to 14 March" | The same poster with only those words replaced, as a PNG, plus an editor link |
| One poster, several languages | "Translate every line into Chinese" | A localised poster with the layout, photos and colours of the original |
| A real QR code, logo or product photo must appear exactly | "Put my QR code in the bottom-right corner" | Your file placed as it is, never redrawn, so the QR code still scans |
| Social media cover or event card needs a new photo | "Use my photo instead of this one, keep the frame and stickers" | The photo area replaced; borders, torn edges and stickers stay |
| A colleague wants to adjust it themselves, with no AI | "Open it in the editor" | One page: click a line to retype it, pick a font and colour, drop in pictures, export a PNG |

**Why not just ask the AI to regenerate the image?** An image model redraws the whole picture every time. The layout drifts, faces change, new text often has a new typo (Chinese especially), and a QR code or logo you supplied comes back only approximately right, which for a QR code means it no longer scans. HooImgEdit changes only what you named and keeps every other pixel, so there is nothing to recheck except the part you asked about.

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

**Edit it yourself.** The skill can also hand you one page where you click and type, with no more AI use. Layers are on the left. The panel on the right follows what you select: for text, the font, size, weight, alignment and a short list of colours taken from the poster's own palette; for an image, replace or restore it; with nothing selected, whole-design colour schemes (analogous, complementary, soft, deep) that recolour all the text while keeping light and dark relationships. Drag a picture onto an image to replace it, or onto empty space to place it as a new image.

<img src="docs/editor.png" width="640" alt="HooImgEdit editor: layers on the left, a context-aware adjust panel on the right, poster in the middle">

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

One skill, one install line per platform. Pick yours:

| Where you use AI | How | Guide |
|---|---|---|
| ChatGPT desktop app, into ChatGPT | say: "Install the skill from github.com/bakerstreethi/hooimgedit into ChatGPT" (Codex: `npx skills add bakerstreethi/hooimgedit`) | [guide](docs/install/chatgpt-desktop-codex.md) |
| ChatGPT web / mobile, Claude.ai | upload [`hooimgedit-skill.zip`](https://github.com/bakerstreethi/hooimgedit/raw/main/dist/hooimgedit-skill.zip) | [guide](docs/install/chatgpt-web-claude-ai.md) |
| Claude Code | `/plugin marketplace add bakerstreethi/hooimgedit` | [guide](docs/install/claude-code.md) |
| Cursor, Copilot, Gemini CLI, others | `npx skills add bakerstreethi/hooimgedit` | [guide](docs/install/other-agents.md) |

Then send a picture and say what to change. It needs Python with numpy, opencv-python-headless and Pillow. This is the lean build (no web server, no network); the full package with automatic text recognition is described in [docs/SKILL-full.md](docs/SKILL-full.md). Rebuild the folder and zip with `python3 scripts/build_skill.py`.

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

**How do I stop ChatGPT or Claude from changing my QR code when I edit an image?** Do not hand the image to an image generator. A generator redraws everything, so a QR code comes back approximately right and may not scan. This skill pastes your QR code file in as it is; the test suite decodes the pasted code to check that it still scans.

**How do I translate the text in a poster image and keep the design?** Ask your assistant to translate every line with this skill installed. Each line is erased and replaced with real text in matching colour and size; photos and layout are untouched. See [Translate a poster](docs/scenarios/translate-poster.md).

**How is this different from generative fill in Photoshop or Canva?** Generative fill asks an image model to invent new pixels for a region. This does not use an image model: it erases the old lettering and sets real text, or places a picture you supply, so what you did not touch is identical.

**Can I use it without any AI?** Yes, after the first step. The editor page works offline in a browser: click text to retype, choose font and colour, replace pictures, export a PNG.

**Is it free?** The code is open source under AGPL-3.0 and free to use.

## Honest limits

- Experimental (v0.1). Not lossless recovery of the original design file; always look at the result.
- OCR can miss small text or split a line; the AI can give the lines instead (route B).
- Busy photo backgrounds can leave faint ghosts after the old text is removed.
- Stylised lettering (hand-drawn, thick outlines, shadows, 3-D) cannot be replaced by plain text: the old letters leave ghosts and the typeface does not match. The skill now tells you when a line is like that; changing the words needs a newly drawn lettering piece (an image model, for that piece only), which the skill then places.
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

### 用在哪些工作场景

你手上已经有图：AI 生成的海报、设计师发来的 PNG、一张截图。里面有个地方要改，但手里没有源文件。就是这种时候用它。

| 你的情况 | 对 AI 说 | 你拿到什么 |
|---|---|---|
| 海报做完后价格、日期变了，或发现错别字 | “把价格改成 12 英镑，日期改成 3 月 14 日” | 只换了这几处文字的同一张海报（PNG），再加一个编辑器链接 |
| 同一张海报要出多个语言版本 | “把每一行都翻成英文” | 版式、照片、颜色都和原图一样的本地化海报 |
| 必须原样出现的二维码、logo、产品照 | “把我的二维码放在右下角” | 你的文件原样贴上，不重画，二维码照样能扫 |
| 小红书封面、活动卡要换成自己的照片 | “用我的照片换掉这张，边框和贴纸留着” | 只替换照片区域，边框、撕纸边和贴纸保留 |
| 同事想自己动手改，不想再用 AI | “打开编辑器” | 一个页面：点文字直接改，选字体和颜色，拖入图片，导出 PNG |

**为什么不直接让 AI 重新生成？** 画图模型每次都把整张图重画一遍：版式漂移、人脸变样、新文字常常又错一个字（中文尤其），你给的二维码或 logo 只会被画成“差不多”，而二维码“差不多”就已经扫不出来了。HooImgEdit 只改你点名的地方，其余像素原样保留，所以只需要检查你要改的那一处。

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

**自己动手改。** 技能也能交给你一个页面，点文字改字，之后不再消耗 AI。左侧是图层；右侧面板跟着你选中的东西变：选文字，就调字体、字号、字重、对齐，以及从海报自身色板里取出的一小组颜色；选图片，就替换或还原；什么都不选，就是整体配色方案（邻近色、互补色、柔和、深沉），一键给所有文字换色，同时保持明暗层级。把图片拖到某张图上就是替换，拖到空白处就是新放一张。

<img src="docs/editor.zh-CN.png" width="640" alt="HooImgEdit 编辑器：左侧图层，右侧随选中对象变化的调整面板，中间是海报">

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

一个 skill，每个平台一条独立的安装方式，选你用的那行：

| 你在哪里用 AI | 怎么装 | 说明 |
|---|---|---|
| ChatGPT 桌面端，装进 ChatGPT | 对它说：“把 github.com/bakerstreethi/hooimgedit 的 skill 安装到 ChatGPT”（只装给 Codex：`npx skills add bakerstreethi/hooimgedit`） | [说明](docs/install/chatgpt-desktop-codex.md) |
| ChatGPT 网页/手机、Claude.ai | 上传 [`hooimgedit-skill.zip`](https://github.com/bakerstreethi/hooimgedit/raw/main/dist/hooimgedit-skill.zip) | [说明](docs/install/chatgpt-web-claude-ai.md) |
| Claude Code | `/plugin marketplace add bakerstreethi/hooimgedit` | [说明](docs/install/claude-code.md) |
| Cursor、Copilot、Gemini CLI 等 | `npx skills add bakerstreethi/hooimgedit` | [说明](docs/install/other-agents.md) |

The skill is a copy made at install time and does not update itself; the hosted service does. How to update each: [docs/updating.md](docs/updating.md).

装好后发图并说要改什么。需要 Python 和 numpy、opencv-python-headless、Pillow。这是精简版（无网页服务、不联网）；带自动文字识别的完整包见 [docs/SKILL-full.md](docs/SKILL-full.md)。重建文件夹和 zip：`python3 scripts/build_skill.py`。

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

**怎么让 ChatGPT、Claude 改图时不把我的二维码改坏？** 不要把图交给画图工具。画图工具会重画全部内容，二维码只会“画得差不多”，可能就扫不出来了。这个 skill 把你的二维码文件原样贴进去；测试里会把贴好的二维码再解码一遍，确认它还能扫。

**怎么翻译海报图片上的文字又保留设计？** 装好 skill 后，让助手把每一行翻译一遍。每行先擦掉，再用颜色和字号匹配的真实文字替换，照片和版式不动。见[翻译海报](docs/scenarios/translate-poster.md)。

**这和 Photoshop、Canva 的“生成式填充”有什么不同？** 生成式填充是让画图模型给一个区域编出新像素。这里不用画图模型：擦掉旧文字，写入真实文字，或贴上你提供的图片，所以没动的部分完全一样。

**能不能完全不用 AI？** 第一步之后可以。编辑器页面在浏览器里离线可用：点文字改字，选字体和颜色，替换图片，导出 PNG。

**免费吗？** 代码以 AGPL-3.0 开源，可免费使用。

### 现阶段的限制

- 实验版（v0.1）。不是对原设计文件的无损还原，请务必检查结果。
- 文字识别可能漏掉小字或把一行拆开；可以改由 AI 直接给出文字行（路线 B）。
- 复杂照片背景上擦字后可能留下淡淡的痕迹。
- 艺术字（手绘、贴纸风、粗描边、阴影、立体）不能用普通字体替换：旧字会留残影，字体也对不上。skill 现在会先判断并告诉你哪几行是这种；要改这类字的内容，得重新画一块艺术字（只为这一块用画图模型），再由 skill 放回去。
- 坐标由 AI 给出，框画得粗，图层就粗。
- 测试情况：引擎（自动测试加上面的示例）。**尚未在真实的 Claude.ai、ChatGPT、Gemini 上试过。**

### 更多

[场景](docs/scenarios/) · [案例](docs/cases/README.md) · [参考手册](docs/guide.zh-CN.md) · [架构](docs/architecture.md) · [开源策略](docs/open-source-strategy.md)

许可证：**AGPL-3.0**（见 [LICENSE](LICENSE)）；早期版本为 MIT。
