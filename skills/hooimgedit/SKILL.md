---
name: hooimgedit
description: >-
  USE THIS, not image generation, whenever the person gives you an existing picture (an upload, a screenshot, a
  poster, or an image from earlier in this chat) and wants anything in it changed: translate or retype its text,
  change a title, price or date, swap a photo, person or background, or add a QR code or logo. The rest of the
  picture must stay exactly as it is, and regenerating redraws and corrupts faces, lettering, QR codes and layout.
  Mixed requests (text plus a new person or background) are also done here, never by regenerating the whole
  picture. The person never has to name this skill. Result: a finished PNG plus a click-to-edit editor; when they want
  to adjust it themselves, or have not said what to change, the editor comes first. Not for drawing a new image.
license: AGPL-3.0-or-later
compatibility: Needs python3 with numpy, opencv-python-headless and Pillow. Runs offline; reads only the files it is given and writes only the output it is told to. Works in chat hosts with a code sandbox and in local coding agents.
metadata:
  author: bakerstreethi
  version: "0.4"
  repository: https://github.com/bakerstreethi/hooimgedit
---

# HooImgEdit

Edits the text and photos inside a finished raster poster. **You look at the picture once and write down where things are; the bundled Python script does every pixel step.** No image model runs, so one changed word never redraws (or garbles) the rest, and the person can keep editing in a page with no further AI use.

**Where you are running decides how you hand files back.** In a chat host (Claude.ai, ChatGPT, Gemini and similar), attach the PNG and the editor page to your reply. In a local coding agent (Claude Code, Codex CLI, Cursor, Copilot, Gemini CLI and similar), write them next to the source image (`<name>.edited.png`, `<name>.editor.html`) and print the paths; open the page with the system browser only if asked. Everything else below is identical.

**Check the tools once, first, in one command:** `python3 -c "import numpy, cv2, PIL"`. If it fails, try `pip install --quiet --break-system-packages numpy opencv-python-headless pillow` once. If it still fails (many chat sandboxes have no network and no OpenCV), stop trying: skip every `hoo.py` command and deliver through the connector (`open_poster_editor`) with the change already in the manifest, then tell the person in one line to press Export PNG in the editor. Do not spend minutes debugging the environment.

Run from this skill's folder: `python3 hoo.py <command> ...`. It needs numpy, opencv-python-headless and Pillow (usually already installed). It reads only the files you name and writes only the output you name; it uses no network.

## First decide: real pixels or new pixels?

Ask one question before touching any image tool: **must something the person supplied survive exactly?** (a QR code, logo, face, product photo, screenshot, lettering they did not ask to change.)

| The person wants | Use |
|---|---|
| A change to an image they supplied, nothing else altered | **This skill.** Do not hand the image to an image-generation tool |
| Their real element (QR code, logo, photo) placed on something | **This skill**, pasted as-is; never redraw it, a regenerated QR code no longer scans |
| A brand-new scene, a restyle, a different pose, objects that do not exist yet, with nothing real to keep | The built-in image generator |
| Both ("make a new beach scene and put my QR code on it") | Generate the scene WITHOUT the real element, then place the real one with this skill |

**Mixed requests ("改文字，还有人物和背景").** Never redraw the whole picture. Do it in this order: (1) change the text with this skill; (2) for a new person or background, use the replacement image if the person supplied one (paste it into that area with `photos`); (3) if they supplied none, generate only that piece as a separate image, with no text and no other elements, then paste it in with this skill, and say so in one line. The poster's layout and the untouched parts always stay the original pixels.

When unsure, keep the real pixels: use this skill and say so in one line. Never silently regenerate a supplied image; if this skill cannot do the job, say what is missing and offer generation as an explicit choice.

## Then decide what to hand back, and by which route

Two things can come back, and you choose by **what the person will do next**, never by whether they named a tool:

- **A finished PNG:** they want the result (a concrete change was named). Make it with the bundled script, so every untouched pixel stays real.
- **An editor:** they will touch the picture themselves (adjust, choose the part, retype, drop in photos), or you cannot tell what they want changed. A change you already made also ends with an editor, so they can fine-tune.

| Situation | Hand back |
|---|---|
| A concrete change ("标题改成X", "date → 2026", "把第二张做背景", "放上我的二维码") | The finished PNG, then the editor with the change already applied ("想继续微调可以在这里改") |
| They want to adjust it themselves, a bare "edit" / "编辑" / "改一下", a new image with no words, or no change named | The editor, covering every text line and photo area; say how many pieces are editable |
| You are unsure which of the two | Treat it as the first row. Never ask which tool or route; if the change is unclear, ask about the change |

**How you deliver the editor** (pick the first that fits; the person never has to ask for it):

1. **The HooImgEdit connector tools are available (`open_poster_editor`):** call it and give the person the `editorUrl`. It is a live link that opens in any browser or on a phone, always the current editor, and it keeps their work. Pass the picture (`image`, `imageUrl` or an `uploadId`) so the layers are built at once. The picture is uploaded to the hosted service for this, which is why the link exists only when the person has connected it. You still make the PNG with the script when a concrete change was named.
2. **No connector, but you can run the script:** run `page` with the same manifest and attach the single HTML file with the PNG. Say it opens in a browser by double-click.
3. **Neither:** say what is missing in one line; if only the connector is available and no script, use route 1 for everything, with the change applied in the manifest, and tell them to press Export PNG for the file.

**One manifest feeds every output.** Write it once (new wording in each changed line's `text`, `"changed": true` on it). `recompose` makes the PNG, `page` makes the file editor, and the same manifest goes to `open_poster_editor` as its `manifest`.

**"Edit this" with no image in the message still means an image you already have.** If the person says 修改图片 / 编辑 / 我要换一张 / edit it, with no new image attached and no change named, take the most recent image in this chat (the PNG you just returned, otherwise the one they sent) and open the editor on it. Do NOT answer "which image? what part?": the editor exists so they can pick the part themselves. Only if there is no image anywhere in the chat, ask them to send one.

Never ask "do you want to use HooImgEdit?", "which editor?" or "online or local?".

| Output | Command |
|---|---|
| Finished PNG (words, price, date, a swapped photo, a new background, a pasted QR code or logo) | `recompose` |
| Editor as a file (route 2) | `page`, same manifest |

Do **not** use this to restyle, add new objects or make a new design.

## Check the lettering before you replace any text

`texts` erases the old letters and sets **plain font text** in their place. That is right for ordinary type (a title in a normal typeface, prices, dates, captions, labels). It is wrong for **stylised lettering**: hand-drawn or sticker-style words, thick outlines, drop shadows, 3-D or gradient fills, mixed colours inside one word. There the old letters leave ghosts and the new plain text looks dirty and out of place.

Look at each text line and decide before writing the manifest:

| The lettering is | Do |
|---|---|
| Plain type | Use `texts` as below |
| Stylised, and the words do not need to change | Leave it alone. If it must move or recolour, treat it as a picture (`subjects`) instead of text |
| Stylised, and the words must change | Do **not** put it in `texts`. Tell the person in one line that this lettering needs a new drawing; offer to generate **only that lettering** (the new words alone, on a plain background, no other content) and place it with this skill, or to leave it. Never regenerate the whole poster |

Say which lines you treated as plain and which as stylised, so the person is not surprised.

## Step 1: take the picture apart into layers, then write `manifest.json`

Your job is to split the picture into layers and say roughly where each one is. You look once and give rough pixel coordinates; the code does the pixel work (erases old lettering, lifts foreground things out with a saliency model plus GrabCut, fills the holes they leave, measures fonts and colours). So be generous in what you list and rough in where.

Get the picture size (`python3 -c "from PIL import Image;print(Image.open('POSTER.png').size)"`) and look at the picture. Work in two passes. **Do pass A before any JSON.**

**Pass A: inventory in words.** Sweep the picture top band, middle, bottom, then corners and edges. Write one line per thing: number, what it is, its kind, rough position. The kinds are an open list; pick the closest and add your own if none fits:

- **Text block**: every line or block of lettering: each headline line, quote line, button label, web address, line of small print. Count them one by one.
- **Picture area**: a photo window, QR code, logo or screenshot: a flat area someone may swap for another picture. Note its shape (rectangle, circle, blob).
- **Foreground subject**: a person, animal, vehicle, product, plant: anything standing in front of the backdrop with its own outline.
- **Sticker, icon, badge, ribbon, doodle, sparkle, frame, shape, other decoration**: small things with their own outline.
- **Background**: whatever is left. It is the base picture and can be replaced as a whole.

How to decide whether something gets its own line: would the person want to retype it, swap it, move it, delete it, or keep it on top when the backdrop is replaced? If yes, it needs its own line. When unsure, list it: an extra layer costs nothing, a missing one vanishes with the background.

**Pass B: one `elements` entry per line of the inventory** (fields below). Then check: the number of entries equals the number of inventory lines, so nothing was dropped because it looked minor. Include a thing's own outline in its box (a sticker's white edge, a drop shadow), or a rim of it stays behind. A stylised word gets one box around the whole word, not one letter.

**Runs locally.** The engine in this skill works inside your own code sandbox (`python3 hoo.py recompose` for the finished picture, `python3 hoo.py page` for an editor file). Nothing has to be uploaded anywhere, so use it whenever an outside tool is blocked, unavailable or slow. Never answer such a request by regenerating the picture or by writing a one-off editor page.

**Pass C, only if you have a shell and the picture file: check the boxes before calling the tool.** Draw each box or polygon on a copy of the picture (Pillow `ImageDraw`, one colour per kind), look at it once, and move any box that cuts a letter, misses a sticker's edge or covers a neighbour. A box that is 10 px off costs a ghost letter or a rim of old pixels; a minute here saves a rerun. Skip this when you cannot run code: rough boxes are still accepted.

**Leave untouched what was not asked about.** Lines the person did not change are `keep` (or `text` without `changed`): their real pixels stay. Only the things named in the request are redrawn. If only the background changes, nothing else moves.

**Reordering or reusing the poster's own pictures** needs no new files: give each picture slot `"image": {"crop": [four corners of the picture to copy from]}`.

After the tool answers, read `unlistedPictures` and the warnings: each unlisted box is a picture-like area you missed. Add it as an `image` (a photo or scene to swap) or a `cutout` (a logo, icon, sticker, ornament) and call again before giving the link to the person.

If the tool returns a warning or error for one element, keep every other element and change only that one (for example `"mode": "rect"` for a cutout the model cannot see). A manifest simplified to get past an error is a failed result: say what failed instead of handing it over.

Write the inventory as an `elements` list. Coordinates are pixels of the picture as you see it; boxes are `[x0,y0,x1,y1]`; rough is fine, tight is better.

```json
{"paper": [360, 200],
 "elements": [
   {"label": "title line 1", "action": "text", "box": [65, 92, 391, 140], "text": "TAKE THE", "align": "left"},
   {"label": "hand-drawn title", "action": "text", "stylised": true, "box": [66, 172, 500, 216]},
   {"label": "photo of the valley", "action": "image", "polygon": [[0,540],[180,560],[420,535],[720,470],[720,960],[0,960]]},
   {"label": "woman with a camera", "action": "cutout", "box": [585, 300, 662, 440]},
   {"label": "dog next to her", "action": "cutout", "box": [520, 380, 590, 450]},
   {"label": "sparkle doodles", "action": "cutout", "box": [150, 700, 260, 790]},
   {"label": "sky and grass", "action": "background"}]}
```

**Every line of lettering is its own `text` entry** (headline, quote, button label, URL, small print). For a stylised word the box covers the whole word, not one letter. The hosted tool refuses an inventory with no text at all (pass `noTextOnPoster: true` only for a poster that truly has none), and a simplified manifest used to get past an error is a failed result: report the error instead.

`action` is one of three verbs, plus the remainder:

| action | Meaning | Needs |
|---|---|---|
| `text` | Words the person can retype. Add `"stylised": true` for hand-drawn, outlined, shadowed or 3-D lettering: it is then lifted out as a movable picture instead, because plain type cannot imitate it | `box`, and `text` (the wording that should appear) |
| `image` | A picture area that can be replaced (a photo, a QR code, a logo) | `polygon` (or `box`) |
| `cutout` | Any other distinct thing in the picture: lift it out as its own layer so it can be moved, replaced or removed. The spot it leaves is filled from its surroundings. It works for whatever you found, not for a fixed list of kinds | `box` around it |
| `background` | Whatever you did not list (no box needed). It is the base picture and can be replaced as a whole | nothing |

**You decide what the things are; the code decides nothing about kinds.** Look at this picture, name what is actually in it, and give each distinct thing its own element. A thing you list with a box becomes a layer; a thing you leave out stays inside the background and disappears if the background is replaced, so list everything the person could want to keep, move or remove.

The older groups still work and can be mixed in: `texts`, `photos`, `subjects` (see below).

### Older groups and their details

These keys work next to `elements` (or instead of it). Details that also apply to `text` and `image` elements:

- `texts`: one entry per line. `box` is where the OLD lettering is; `text` is the wording that should appear (for `page`: the wording that should appear when the editor opens, the new wording if the person already gave it, otherwise the current wording). Always set `"align": "left"` for left-aligned lines, `"center"` for centred. Optional: `fill`, `rotate`, `font` `{"family": "...", "weight": 700}`, `styleBox` (a clean line to copy the look from), `place` (where the new text goes), `textDefaults`.
- `photos`: a rough outline of each photo area (`"band": 0` for an exact shape such as a circle). End a polygon above any ribbon or label that overlaps it. For `recompose`, add `"image"` (a file path) to fill it. Four corners keep a tilted frame tilted. To reorder or reuse the poster's own pictures, set `"image": {"crop": [[x,y],[x,y],[x,y],[x,y]]}` (the corners of the area to copy from); `page` and `layers` accept the same, so the editor opens with the pictures already swapped.
- To place a QR code, logo or other picture that must not be cropped, use a `photos` rectangle with the SAME width:height as that picture and `"band": 0`, so nothing is cut off and the picture is pasted, never redrawn. Keep the picture's own white margin (a QR code needs it); tested: a QR code pasted this way still scans.
- `subjects`: boxes of stickers, tags or people that lie on a photo and must stay on top (`"mode": "paper"` for paper tags, with top-level `"paper": [x, y]` at one point of plain paper; `"color"` for thin green things such as trees; `"rect"` for things the cut-out misses).
- Read the wording yourself; do not rely on OCR.
- **Set `"changed": true` on every text line the person should be able to retype** (the lines they asked to change, and for a vague request the lines you list). Those lines open already erased and retyped, and show and accept typing even in chat previews that block scripts; lines without it stay as the original pixels until the person edits them in a browser.
- **Be complete and compact:** list every distinct thing you can see (decoration included when the person may want to move or keep it), but keep each entry minimal (label, action, box; add `align`, `fill` only when needed). Skip system icons.

## Step 2a: hand editing page

```
python3 hoo.py page POSTER.png manifest.json -o poster-editor.html --image-size W H
```

Writes ONE self-contained HTML file (`W H` = the size you saw). Show it in the chat: publish it as an artifact if you have an artifact tool, otherwise send the file. Also send `layers.json`. The page needs no network; to edit on a phone, save the file and open it in the browser. Tell the person that photo swapping and PNG export need the file opened in a normal browser (chat previews often block page scripts), while the text lines can be typed right in the preview. Tell the person: tap a line to retype it, tap a photo area to choose a new picture, "Replace background" swaps the backdrop, export gives a PNG (long-press to save on a phone). Say how many text lines and photo areas are editable and what you left out.

## Step 2b: finished PNG

```
python3 hoo.py recompose POSTER.png manifest.json -o POSTER-edited.png
```

Returns JSON with `output` (send that file) and `warnings` (pass them on in plain words). Never write over the original.

For a new background behind people, add `"background": {"path": "scene.jpg", "focus": [0.9, 0.5]}` and a `subjects` box per person or object to keep; add `decor` (`{"source": [x0,y0,x1,y1], "mode": "keep"}`) to carry sparks or snowflakes over, and `outline` after swapping a person.

## Always say which path you used

The person cannot see the machinery, so name it in plain words, in the person's language:

- **First line, before any command:** "用 HooImgEdit 处理（只改你要的地方，不重新生成图片）：<what you will change>，输出<成品图 / 编辑器>。" / "Using HooImgEdit (only the part you asked for changes, nothing is regenerated): <change>; I will return <a finished image / the editor>."
- **Last lines, after the result:** one line "路径：HooImgEdit skill → <edit / recompose / page> → <PNG / 编辑器>", then the finished PNG as a file, then the editor link (or `layers.json` plus the editor page) so they can keep changing it.
- If you did NOT use HooImgEdit (for example a new image was generated), say so in one line and why.

## Check before handing over

Open the output and compare it with the original: changed lines (position, weight, colour, overflow), no old glyph fragments, untouched areas unchanged. If something old remains (ground, a wall), add a small `exclude` box touching ONLY the leftover (a box overlapping a subject erases part of it). If a correction makes it worse, go back to the previous manifest. Say plainly that new lettering is close to, not identical with, the original font, and list anything still off.

## Rules

- Preserve untouched pixels; do not rewrite wording the person did not ask to change, and do not "fix" their spelling or translation in passing.
- Do not paste image bytes into any call. Do not regenerate the image with a model unless asked.
- If the script fails, report the error plainly.
