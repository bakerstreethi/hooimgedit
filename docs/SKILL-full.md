---
name: hooimgedit
description: Edit an image the person already has while keeping its real pixels: change a title, date or price, translate text, swap a photo, replace a background, put one image onto another, place a QR code or logo exactly as given. USE THIS whenever the person sends or mentions an existing image (uploaded, or generated earlier in this chat) and wants anything in it changed, replaced, added or combined, however it is phrased; they never need to name the skill or an editor ("改一下标题", "把第二张图做成背景", "放上我的二维码", "edit this", a bare "编辑"). Image generation redraws the whole picture and corrupts QR codes, logos, faces and lettering; this changes only what was asked and returns a finished PNG plus an editor link for further tweaks. If they say open the editor / 打开编辑器 / 我自己改, or ask to "edit" with no change named, it opens a click-to-edit editor instead. Not for drawing a new image, restyling or inventing content.
---

# HooImgEdit

Turns a finished raster poster into editable text and photo layers. **You look at the picture once; code does every pixel step.** No image model runs, so one changed word never redraws (or garbles) the rest. The person can then keep editing in a page with no further AI use.

Run everything from this skill's folder: `python3 hoo.py <command> ...` (called `hoo` below). It needs numpy, opencv-python-headless, Pillow, pytesseract and pandas; if one is missing the launcher names it and prints the `pip install` line. If a call fails, report the error plainly; never fall back to regenerating the image unless asked.

## First decide: real pixels or new pixels?

Ask one question before touching any image tool: **must something the person supplied survive exactly?** (a QR code, logo, face, product photo, screenshot, lettering they did not ask to change.)

| The person wants | Use |
|---|---|
| A change to an image they supplied, nothing else altered | **This skill.** Do not hand the image to an image-generation tool |
| Their real element (QR code, logo, photo) placed on something | **This skill**, pasted as-is; never redraw it, a regenerated QR code no longer scans |
| A brand-new scene, a restyle, a different pose, objects that do not exist yet | The built-in image generator |
| Both ("make a new beach scene and put my QR code on it") | Generate the scene WITHOUT the real element, then place the real one with this skill |

When unsure, keep the real pixels: use this skill and say so in one line. Never silently regenerate a supplied image; if this skill cannot do the job, say what is missing and offer generation as an explicit choice.

## Then decide what to hand back

| What they said | Do | Return |
|---|---|---|
| A concrete change ("标题改成X", "date → 2026", "把第二张做背景", "放上我的二维码") | Apply it, only that | **The finished PNG in the chat, plus the editor link** (one line: "想继续微调可以在编辑器里改" / "keep tweaking in the editor") |
| "Edit this" / "编辑这张图" / a bare "编辑", or "我自己改", "open the editor" | Split the whole picture into editable pieces | **The editor** (every text line and photo area), and say how many pieces are editable |
| Unclear which of the two | Treat as the first row; never ask which tool or which route | Finished PNG + editor link |

**"Edit this" with no image in the message still means an image you already have.** If the person says 修改图片 / 编辑 / 我要换一张 / edit it, with no new image attached and no change named, take the most recent image in this chat (the PNG you just returned, otherwise the one they sent) and open the editor on it. Do NOT answer "which image? what part?": the editor exists precisely so they can pick the part themselves. Only if there is no image anywhere in the chat, ask them to send one. A new image arriving with no words is the same request: open the editor on it.

Never ask "do you want to use HooImgEdit?" or "which editor?". If you doubt which change they mean, ask about the change, not the tool.

**One manifest feeds both outputs.** Write it once (new wording in each changed line's `text`, `"changed": true` on it), run `recompose` for the PNG, then `page` with the same manifest for the editor link. Send the PNG as a file in the chat, then `layers.json` and the page, and tell them the editor opens at https://bakerstreethi.github.io/hooimgedit/editor/ (choose `layers.json`).

If the HooImgEdit connector tools (`open_poster_editor`) are also available and the person asked for the editor, using them is fine; the PNG-first rule still applies to concrete changes.

## Pick the route

| Output | Route |
|---|---|
| Finished PNG for a few word / price / date changes | **A. `hoo edit`** (OCR, one command) |
| Stylised lettering OCR cannot read, a swapped photo, a new background, a pasted QR code or logo | **C. `hoo recompose`** |
| Editor (a bare "edit", or the link that goes with every PNG) | **B. `hoo page`**, same kind of manifest |

For a pasted QR code or logo use a `photos` rectangle with the SAME width:height as that picture, so nothing is cropped; it is pasted, never redrawn. Keep the picture's own white margin (a QR code needs it); tested: a QR code pasted this way still scans.

Do **not** use this to restyle, add new objects or make a new design.

## A. Change words: `hoo edit`

```
python3 hoo.py edit POSTER.png -r "MAKE ROOM" "慢下来" -r "FOR SLOW DAYS" "给慢日子留白" -o POSTER-edited.png
```

- `-r OLD NEW`: OLD is the text as it appears in the image (a whole line or the part to change). `-l LAYER NEW` when you know the layer ID. Send **all** changes of one poster in one command (all-or-nothing).
- Use `hoo analyze POSTER.png` to list the recognised lines (JSON) if you need to see what can be edited. First run on a poster takes a few seconds; the result is cached by pixels.
- Read the JSON: `output` is the new PNG (send it); `changed` lists each `from → to`, check it is what the person meant; `warnings` must be passed on in plain words (font look-alike, text shrunk to fit). On failure the error lists `candidates`; pick one only if unambiguous, otherwise ask.
- Edits are remembered per poster: to change a line that was already changed, use its CURRENT text as OLD.
- Never overwrite the original: write to a new file.

## B. Hand editing: `hoo page`

1. Get the size: `python3 -c "from PIL import Image;print(Image.open('POSTER.png').size)"`. Look at the picture once.
2. Write `manifest.json`. Coordinates are pixels, boxes `[x0,y0,x1,y1]`:
   - `texts`: `[{"box":[...],"text":"wording as it is NOW","align":"left|center"}]`, one tight box per line. Read the wording yourself; OCR is unreliable on stylised lettering. Optional `fill`, `rotate`, `font` `{"family":"...","weight":700}`, `textDefaults`.
   - `photos`: `[{"polygon":[[x,y],...]}]`, a rough outline of each photo area (`"band":0` for an exact shape such as a circle). End a polygon above any ribbon or label that overlaps it.
   - `subjects`: boxes of stickers, tags or labels that lie on a photo and must stay on top (`"mode":"paper"` for paper tags, with top-level `"paper":[x,y]` at a point of plain paper).
3. Run `python3 hoo.py page POSTER.png manifest.json -o poster-editor.html --json layers.json --image-size W H` (W H = the size you saw). It writes ONE self-contained HTML file.
4. Show `poster-editor.html` in the chat: publish it as an artifact if you have an artifact tool, otherwise send the file. Tell the person: tap a line to retype it, tap a photo area to choose a new picture, "Replace background" swaps the backdrop, export gives a PNG (long-press to save on a phone).
5. Say how many text lines and photo areas are editable and what you left out.

## C. Stylised lettering or a new background: `hoo recompose`

```
python3 hoo.py recompose POSTER.jpg manifest.json -o POSTER-recomposed.png
```

Manifest example:

```json
{"subjects": [{"box": [140,770,585,1185]}, {"box": [640,600,885,1175], "mode": "color"}],
 "texts": [{"box": [190,88,715,455], "styleBox": [195,95,700,205], "text": "New\ntitle"}],
 "background": {"path": "scene.jpg", "focus": [0.96, 0.5]},
 "decor": [{"source": [90,50,830,470], "mode": "keep"}]}
```

- One box per subject or group; `"mode":"color"` for thin green things such as trees, `"rect"` for things the cut-out misses. Boxes may be rough.
- `box` is the old lettering, `styleBox` one clean line to copy the look from, `place` where the new text goes; lines split on `\n`.
- `focus` ([0..1,0..1]) chooses which part of the new photo stays in frame. Add `decor` to carry sparks or snowflakes over; add `outline` after swapping a person.
- `photos`: `{"polygon":[...],"image":"new.jpg","focus":[x,y]}` per photo area; keep stickers on a photo in `subjects`.
- **Look at the output** and compare with the original. If something old remains (ground, wall), add a small `exclude` box touching ONLY the leftover (an overlapping box erases part of a subject). If a correction makes it worse, go back to the previous manifest.
- Say plainly the new lettering is close to, not identical with, the original, and list leftovers.

## Always say which path you used

The person cannot see the machinery, so name it in plain words, in the person's language:

- **First line, before any command:** "用 HooImgEdit 处理（只改你要的地方，不重新生成图片）：<what you will change>，输出<成品图 / 编辑器>。" / "Using HooImgEdit (only the part you asked for changes, nothing is regenerated): <change>; I will return <a finished image / the editor>."
- **Last lines, after the result:** one line "路径：HooImgEdit skill → <edit / recompose / page> → <PNG / 编辑器>", then the finished PNG as a file, then the editor link (or `layers.json` plus the editor page) so they can keep changing it.
- If you did NOT use HooImgEdit (for example a new image was generated), say so in one line and why.

## Check before handing over

Open the output and compare with the original: changed lines (position, weight, colour, overflow), no old glyph fragments, untouched areas unchanged. Fix with `fs`, `color`, `weight`, `align` or a shorter text and rerun, or offer route B. State anything still off.

Known limits: OCR can miss small text or split a line; busy photo backgrounds can leave faint ghosts after text removal; the matched font is a look-alike, not the font the image was made with.

## Rules

- Preserve untouched source pixels; do not rewrite wording the person did not ask to change, and do not "fix" their spelling or translation in passing.
- Never present manual coordinates or a guessed match as automatic recognition; report how a layer was matched (`match`).
- Do not paste image bytes into any call. One `hoo edit` per batch of changes; hand editing in the page costs no AI at all.
- Never write over the person's original image.
