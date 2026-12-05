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
