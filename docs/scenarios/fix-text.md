# Fix a typo, a price or a date in an AI-generated image / 改 AI 图里的错字、价格、日期

**English** · [中文](#中文)

You have a finished poster, menu or flyer from an AI image model and one thing is wrong: a misspelled word, an old price, last year's date, a wrong phone number. Regenerating redraws everything. With HooImgEdit only that text changes.

| Before | After |
|---|---|
| <img src="../cases/text-before.png" width="280"> | <img src="../cases/text-after.png" width="280"> |

## Say this to your AI
> Use HooImgEdit. In this poster change "SCENIC ROUTE" to "SLOW ROUTE" and "MORE ROOM" to "MORE VIEW". Keep everything else.

## What the AI runs
```bash
python3 hoo.py edit poster.png -r "SCENIC ROUTE" "SLOW ROUTE" -r "MORE ROOM" "MORE VIEW" -o poster-edited.png
```
`-r OLD NEW` takes the text as it appears; a whole line or just the part to change. All edits go in one command. Under a second after the first analysis.

## Good to know
- Colour, size and weight are measured from the original. The typeface is a close look-alike, so a longer or shorter word may sit slightly differently; the tool shrinks text that would overflow and says so in `warnings`.
- If the text is stylised lettering OCR cannot read, the AI gives the lines itself ([hand editor](hand-editor.md)) or uses [recompose](change-background.md).
- Changing a line you already changed: use its current text.
- Always compare the result with the original before publishing.

---

## 中文

AI 画图模型给你一张做好的海报、菜单或传单，只错了一处：拼错的词、旧价格、去年的日期、不对的电话。重新生成会把整张图重画；用 HooImgEdit 只有那段文字会变。

### 对 AI 说
> 用 HooImgEdit。把这张海报里的"SCENIC ROUTE"改成"SLOW ROUTE"，"MORE ROOM"改成"MORE VIEW"，其他保持不变。

### AI 会执行
```bash
python3 hoo.py edit poster.png -r "SCENIC ROUTE" "SLOW ROUTE" -r "MORE ROOM" "MORE VIEW" -o poster-edited.png
```
`-r 旧 新`：旧文字写成图上现有的样子，可以是整行或其中一部分；所有修改放在同一条命令里。首次分析后不到一秒。

### 注意
- 颜色、字号、粗细是从原图测量的；字体是相近的，所以字数变化后位置会略有差异，会溢出的文字会自动缩小并在 `warnings` 里说明。
- 如果是 OCR 读不出的风格化字体，让 AI 自己给出文字行（见[手动编辑器](hand-editor.md)）或用 [recompose](change-background.md)。
- 再次修改已改过的一行：用它现在的文字。
- 发布前请对照原图检查。
