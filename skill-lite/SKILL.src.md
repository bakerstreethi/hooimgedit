---
name: hooimgedit
description: >-
  USE THIS, not image generation, whenever the person gives you an existing picture (an upload, a screenshot, a
  poster, or an image from earlier in this chat) and wants anything in it changed: translate or retype its text,
  change a title, price or date, swap a photo, person or background, put a person into a round or odd-shaped
  window, reorder pictures, or add a QR code or logo. The rest of the picture must stay exactly as it is, and
  regenerating, cropping or compositing it yourself redraws and corrupts faces, lettering, QR codes and layout.
  Mixed requests (text plus a new person or background) are also done here, never by regenerating the whole
  picture. The person never has to name this skill or pick it from a menu. Result: the finished picture plus a
  click-to-edit editor for fine tuning. Not for drawing a new image.
license: AGPL-3.0-or-later
compatibility: Works only through the HooImgEdit connector (tool edit_poster). It needs no code sandbox, no OpenCV and no local scripts.
metadata:
  author: bakerstreethi
  version: "0.6"
  repository: https://github.com/bakerstreethi/hooimgedit
---

# HooImgEdit

Edits the text and pictures inside a finished picture. **You look at it once and write down what is where; the service does every pixel step.** No image model runs, so one changed word never redraws the rest, and the person can keep editing in a click-to-edit page afterwards.

## The one route

1. **Decide.** Must something the person supplied survive exactly (a face, QR code, logo, product photo, lettering they did not name)? Then this skill, always. A brand-new scene with nothing real to keep may use the image generator; a mixed request generates only the missing piece (no text, no other content) and places it here.
2. **Look once and write the inventory** (below). Take the picture apart in your head into layers: every line of text, every picture area, every distinct thing, the background.
3. **Make ONE call to `edit_poster`** with that inventory. Pass the picture (`image` = the attached file, or `imageUrl`, or an `uploadId` from `create_upload`) and `imageSize` [width, height]. Pictures to place go in `photos`, and you refer to them as `"attachment:1"`, `"attachment:2"`.
4. **The reply holds both results.** `imageUrl` is the finished picture: show it to the person as an image. `editorUrl` is the same layers in an editor: offer it for fine tuning. Then read `unlistedPictures` and `warnings`: each unlisted box is a picture-like area you missed; add it as `image` or `cutout` and call again before handing over.
5. **To change anything afterwards,** change the inventory and call again.

**You never crop, resize, mask, composite or draw any picture yourself, and never write your own editor page.** That includes making a round portrait: say `"shape": "ellipse"` on the picture area and give the whole new picture; the service keeps it complete and uses the shape only as a window (the person can move and zoom the picture inside it in the editor).

**If the tool is blocked, missing or fails:** say plainly what happened (quote the error in one line) and stop. Do not regenerate the picture, do not run any script or code in your sandbox (it has no OpenCV and is not part of this route), do not build a substitute with PIL/HTML and call it the result, and do not write your own editor. Only the connector does the work.

Never ask "do you want to use HooImgEdit?", "which editor?" or "image or editor?". "Edit this" with no new image means the most recent image in this chat.

## Check the lettering before you replace any text

`text` erases the old letters and sets plain font text in their place. Right for ordinary type (titles, prices, dates, labels). Wrong for **stylised lettering** (hand-drawn, thick outlines, shadows, 3-D, gradient, mixed colours in one word): mark it `"stylised": true`; it is then kept as a movable picture, not retyped. If its words must change, say in one line that this lettering needs a new drawing, and offer to generate only that lettering and place it here. Say which lines you treated as plain and which as stylised.

## The inventory

Work in two passes; finish pass A before writing any JSON.

**Pass A, in words.** Sweep top band, middle, bottom, corners and edges. One line per thing: what it is, its kind, rough position. Kinds (an open list): text block (EVERY line counted one by one: headlines, quotes, button labels, web addresses, small print); picture area (photo window, QR code, logo; note its shape: rectangle, circle, tilted); foreground subject (person, animal, vehicle, product, plant); sticker, icon, badge, ribbon, doodle, sparkle, frame, other decoration; background (the rest). Would the person want to retype it, swap it, move it, delete it, or keep it on top when the backdrop changes? Then it needs its own line. When unsure, list it.

**Pass B, `elements`: the ONLY format.** Send exactly `{"imageSize": [w,h], "elements": [...]}` as `manifest`, with exactly the fields listed in the table below: no other keys anywhere (no `instructions`, `notes`, `texts`, `photos`, `subjects`), each element carrying only its own fields. Coordinates are plain numbers in the pixels of the picture you were shown; `polygon` is a list of `[x, y]` pairs (four corners, clockwise from top-left); `box` is `[x0,y0,x1,y1]`. `image` is always a plain string: `"attachment:N"`, an https URL, or an uploadId; never an object (except `{"crop": polygon}`) and never a file path. One entry per line of pass A; check the counts match. Rough is fine, tight is better. Include a thing's own outline in its box.

```json
{"imageSize": [706, 1536],
 "elements": [
   {"label": "year", "action": "text", "box": [193, 388, 512, 468], "text": "2024"},
   {"label": "song line", "action": "text", "box": [263, 142, 486, 172], "text": "Born · Over the Rhine"},
   {"label": "round avatar", "action": "image", "shape": "ellipse",
    "polygon": [[520,880],[700,880],[700,1060],[520,1060]], "image": "attachment:2"},
   {"label": "album cover", "action": "image", "polygon": [[110,640],[470,640],[470,1010],[110,1010]]},
   {"label": "light rays", "action": "background"}]}
```

| action | Meaning | Needs |
|---|---|---|
| `text` | Words the person can retype. `text` = the wording the picture should show now. **`"changed": true` on every line whose wording differs from what is printed**; lines without it keep their original pixels. Optional `align`, `rotate`, `fill`, `font`, `stylised` | `box` |
| `image` | A picture area. `shape: "ellipse"` for a round or oval window. `image` = the new picture: `"attachment:N"`, an https URL, or `{"crop": [four corners]}` to reuse another area of the picture itself (reorder pictures without any new file). Without `image` it stays as it is and can be replaced in the editor | `polygon` (four corners keep a tilt) or `box` |
| `cutout` | Any other distinct thing (a person, an animal, a sticker, a logo): lifted out as its own movable layer; the spot it leaves is filled from its surroundings | `box` |
| `background` | Whatever you did not list; the base picture, replaceable as a whole | nothing |

You decide what the things are; the service only cuts and measures. A thing you list becomes a layer; a thing you leave out stays inside the background and disappears if the background is replaced.

Notes:

- Read the wording yourself; do not rely on OCR. Each line of lettering is its own `text` entry.
- To place a QR code or logo that must not be cropped, use an `image` rectangle with the SAME width:height as that picture and keep its white margin; it is pasted, never redrawn.
- A new background: `"background": {"path": "attachment:N", "focus": [0.9, 0.5]}` plus a `cutout` per person or thing that stays in front. Optional `decor` and `outline` as in the older groups below.
- If one element fails, keep all others and change only that one (for example `"mode": "rect"` for a cutout). A simplified inventory used to get past an error is a failed result: report the error instead.
- Optional fields on an `image` element: `focus` [0..1,0..1] and `zoom` (>=1) choose which part of the new picture shows in the window; `band` widens the edge cleanup. On a `cutout`: `mode` (`auto`, `rect`).

## Several pictures into several windows

One `image` element per window, each with its own `image`: `"attachment:1"`, `"attachment:2"`, … in the order you passed `photos`. If the person gives more pictures than windows (or fewer), say in one line how you matched them and go ahead; do not stop to ask unless it truly cannot be guessed. Do not crop pictures yourself to remove screenshot bars or phone UI; that is the person's call, afterwards, in the editor.

## Always say which path you used

First line, before the call: "用 HooImgEdit 处理（只改你要的地方，不重新生成图片）：<what changes>。" After the result: the finished picture, then one line "路径：HooImgEdit → edit_poster → 成品图 + 编辑器", then the editor link for fine tuning. If you did not use HooImgEdit (for example a new image was generated), say so and why.

## Check before handing over

Compare the result with the original: changed lines (position, weight, colour, overflow), no old fragments, untouched areas unchanged. Say plainly that new lettering is close to, not identical with, the original typeface.

## Rules

- Preserve untouched pixels; do not rewrite wording the person did not ask to change, and do not "fix" their spelling or translation.
- Do not paste image data into any call. Do not regenerate, crop or composite the picture yourself.
