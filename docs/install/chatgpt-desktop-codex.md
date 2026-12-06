# Install in the ChatGPT desktop app

Two different targets, two different messages. Send one of them in a coding chat of the desktop app.

**Into ChatGPT itself (all your chats; the skill shows in Plugins, Skills):**
```
Install the skill from https://github.com/bakerstreethi/hooimgedit into ChatGPT.
```
(We ran it as "安装到chatgpt" and it used Plugin Creator to add the latest skill to our HooImgEdit plugin.) Afterwards open Plugins, Skills; if it sits under "Created by me" with a "+", click the "+" to enable it.

**Into Codex only (coding agent in the same app):**
```
npx skills add bakerstreethi/hooimgedit
```
This writes to `~/.agents/skills/hooimgedit`, which only Codex reads.

Then send a picture and say what to change. If it does not use the skill, add "use hooimgedit".

**Status:** both verified on the author's account (the ChatGPT route reported version 1.0.1 added; enabling and a first real edit still to confirm). Other accounts and plans not tested.

## If ChatGPT regenerates the picture instead of using HooImgEdit

ChatGPT decides by itself between its built-in image generator and an installed skill, and a skill cannot force that choice. When it picks generation (you see the dotted loading animation instead of a tool call), use one of these:

1. Start the message with `@hooimgedit` (or "use hooimgedit"). This always works.
2. Make it the default for yourself: Settings, Personalization, Custom instructions, and add:
   `When I upload an image and ask to change anything in it (text, a person, the background, a QR code), use the HooImgEdit plugin. Never regenerate the whole image.`

---

---

# 在 ChatGPT 桌面端里安装

两个不同的目标，两句不同的话，在桌面端的编程对话里发其中一句。

**装进 ChatGPT 本身（所有对话都能用，在 Plugins → Skills 里能看到）：**
```
把 https://github.com/bakerstreethi/hooimgedit 的 skill 安装到 ChatGPT。
```
（我们实际发的是“安装到chatgpt”，它用 Plugin Creator 把最新版 skill 加进了我们的 HooImgEdit 插件。）之后打开 Plugins → Skills，如果它在“Created by me”里、旁边有“+”，点“+”启用。

**只装给 Codex（同一个应用里的编程助手）：**
```
npx skills add bakerstreethi/hooimgedit
```
它写进 `~/.agents/skills/hooimgedit`，只有 Codex 会读。

装好后发图并说要改什么；如果没用上 skill，就加一句“用 hooimgedit”。

**状态：** 两条都在作者账号上验证过（ChatGPT 这条返回已加入 1.0.1 版；启用和第一次真实编辑还要确认）。其他账号和套餐没测过。

## 如果 ChatGPT 没用 HooImgEdit，而是重新生成了图片

ChatGPT 自己决定用内置生图还是已安装的 skill，skill 没法强制它。看到的是圆点加载动画而不是工具调用，就是它选了生图。可以这样做：

1. 消息开头写 `@hooimgedit`（或“用 hooimgedit”），这样一定会用。
2. 给自己设成默认：设置 → 个性化 → 自定义指令，加一句：`当我上传图片并要求修改其中任何内容（文字、人物、背景、二维码）时，使用 HooImgEdit 插件，不要重新生成整张图。`
