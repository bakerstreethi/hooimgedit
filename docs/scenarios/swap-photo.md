# Swap a photo inside a poster / 换掉海报里的照片

**English** · [中文](#中文)

Keep the design, replace the picture: a venue photo, a product shot, a portrait. Torn paper edges, frames and stickers lying on the photo stay in place.

| Before | New photo | After |
|---|---|---|
| <img src="../cases/photo-before.png" width="210"> | <img src="../cases/new-photo.png" width="210"> | <img src="../cases/photo-after.png" width="210"> |

## Say this to your AI
> Use HooImgEdit. Replace the photo at the bottom of this poster with the picture I attached. Keep the torn paper edge and the red ring.

## What the AI does
It looks at the poster once and writes a rough outline of the photo area (and boxes for stickers that must stay on top), then runs:
```bash
python3 hoo.py recompose poster.png manifest.json -o poster-new-photo.png
```
Manifest and numbers: [docs/cases/README.md](../cases/README.md#3-swap-a-photo--换照片). 0.7 s.

## Good to know
- The outline may be rough; the tool repairs the edge. End it above any ribbon or label that overlaps the photo.
- `focus: [x, y]` (0 to 1) picks which part of the new photo stays in frame.
- If you want to choose the photo by eye, use the [hand editor](hand-editor.md): tap the photo area, pick a picture.

---

## 中文

设计不变，只换图片：场地照片、产品图、人像。撕纸边、边框、压在照片上的贴纸都留在原位。

### 对 AI 说
> 用 HooImgEdit，把这张海报下面的照片换成我发的这张，保留撕纸边和红圈。

### AI 做什么
先看一遍海报，写出照片区域的大致轮廓（以及必须保持在上面的贴纸框），然后运行上面的命令。清单和数据见[案例说明](../cases/README.md#3-swap-a-photo--换照片)。0.7 秒。

### 注意
- 轮廓可以画得粗，边缘由工具修整；遇到压在照片上的飘带或标签，轮廓要止于它们上方。
- `focus: [x, y]`（0 到 1）决定新照片保留哪一部分。
- 想自己挑图：用[手动编辑器](hand-editor.md)，点照片区域选图。
