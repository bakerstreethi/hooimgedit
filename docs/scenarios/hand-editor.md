# A click-to-type editor for your poster, in the chat or in a browser / 点一下就能改字的海报编辑页

**English** · [中文](#中文)

When you want to type the words yourself, drag them, or try several photos, the skill can hand you **one HTML page** instead of a finished PNG. Tap a line to retype it. Tap a photo area to choose a picture. "Replace background" swaps the backdrop. Export gives a PNG (long-press to save on a phone). After the first look, **no more AI is used**, however many tweaks you make.

<img src="../editor.png" width="640" alt="Editor page">

## Say this to your AI
> Use HooImgEdit and give me an editor page for this poster, so I can change the text and the photo myself.

## What the AI runs
It looks at the poster once, writes the manifest (where each line is and what it says, where the photo areas are), then:
```bash
python3 hoo.py page poster.png manifest.json -o poster-editor.html --image-size 720 960
```
The page is one self-contained file: it works inside a chat artifact or in any browser, with no server.

## Good to know
- The AI reads the current wording itself, so stylised lettering is fine.
- Not every chat client can display the page inline; the file always opens in a browser.

---

## 中文

想自己打字、拖动位置、多试几张照片时，技能可以给你**一个 HTML 页面**，而不是成品 PNG。点一行文字就能改，点照片区域就能选图，"替换背景"换整个底图，导出得到 PNG（手机上长按保存）。AI 看完第一遍之后，无论你怎么调整，**都不再消耗 AI**。

### 对 AI 说
> 用 HooImgEdit，给我这张海报的编辑页，我想自己改文字和照片。

### AI 会执行
先看一遍海报，写出清单（每行文字在哪、写的是什么，照片区域在哪），然后运行上面的命令。页面是一个独立文件：可以在对话里作为产物打开，也可以用任何浏览器打开，不需要服务器。

### 注意
- 文字由 AI 直接读出，所以风格化字体也没问题。
- 不是所有聊天客户端都能在对话里直接显示页面；文件始终可以用浏览器打开。
