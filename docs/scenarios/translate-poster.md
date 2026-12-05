# Translate the text in a poster image / 把海报图里的文字翻译成另一种语言

**English** · [中文](#中文)

Same design, another language. Useful for event posters, menus, product cards and social posts that must go out in two languages. Image models are bad at drawing Chinese and other non-Latin text correctly; HooImgEdit writes real text, so the characters are right.

| Before | After (3 lines, 3.1 s) |
|---|---|
| <img src="../cases/zh-before.png" width="280"> | <img src="../cases/zh-after.png" width="280"> |

## Say this to your AI
> Use HooImgEdit. Translate the three big lines of this poster into Chinese, keep the small print.

## What the AI runs
```bash
python3 hoo.py edit poster.png -r "MAKE ROOM" "慢下来" -r "FOR SLOW DAYS" "给慢日子留白" \
  -r "WALK / REST / BEGIN AGAIN" "散步 / 休息 / 重新开始" -o poster-zh.png
```

## Good to know
- You decide the translation, or the AI proposes one and you approve it; the tool never rewrites wording you did not ask to change.
- Chinese has no letter case or word spacing, so widths differ from English; long lines are shrunk to fit and reported.
- For a bilingual poster (both languages at once) use the [hand editor](hand-editor.md) to add or move lines.

---

## 中文

保持同一个设计，换一种语言。适合要中英双语发布的活动海报、菜单、产品卡片、社交媒体图。画图模型很难把中文等非拉丁文字画对；HooImgEdit 写入的是真实文字，所以字一定是对的。

### 对 AI 说
> 用 HooImgEdit，把这张海报上三行大字翻译成中文，小字保留。

### AI 会执行
同上面的命令。

### 注意
- 翻译由你定，或让 AI 先给方案你确认；没让改的文字，工具不会动。
- 中文没有大小写和词间空格，宽度和英文不同；太长的行会缩小并在结果里提示。
- 要做成双语（两种语言同时出现）：用[手动编辑器](hand-editor.md)增加或移动行。
