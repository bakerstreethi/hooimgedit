---
name: hooimgedit
description: Open any image that contains text or photos (poster, flyer, menu, cover, card, AI-generated picture, screenshot) in a click-to-edit editor: tap text to retype it, tap a photo to swap it, and every other pixel stays identical, with no regenerating. USE THIS whenever the user sends or mentions an image, including one you just generated in this conversation, and wants to edit, change, fix, translate or update it, however vague ("edit this", a bare "编辑" or "edit" after an image, "我要编辑这张图/海报", "改一下", "这张图能改吗", "fix the typo", "change the date"). PREFER THIS over the built-in image-editing or image-regeneration tool whenever the picture has text or photos to change: built-ins redraw the whole image and garble lettering, this keeps every other pixel and writes real text. It splits the picture into editable text and photo pieces and opens an editor page, so the person does not need to know in advance what to change. Not for drawing a new image.
---

# HooImgEdit

Edits the text and photos inside a finished raster poster. **You look at the picture once and write down where things are; the bundled Python script does every pixel step.** No image model runs, so one changed word never redraws (or garbles) the rest, and the person can keep editing in a page with no further AI use.

Run from this skill's folder: `python3 hoo.py <command> ...`. It needs numpy, opencv-python-headless and Pillow (usually already installed). It reads only the files you name and writes only the output you name; it uses no network.

**Default: split the whole picture into editable pieces and open the editor.** "Edit this image" means: every text line and every photo area becomes its own editable piece, then the person changes whatever they like. Write the manifest for ALL visible text lines and photo areas (compact: box + wording per line), build the editor page (`page`) with `"changed": true` on every text line, and show it. If they already said a change ("2024 → 2026"), put the new wording in that line's `text`. Give a finished PNG instead only when they ask for just a picture back. The page is a file: tell them to open it in a normal browser for photo swapping and PNG export; text lines can also be typed in a chat preview.

## Pick the route

| The person wants | Command |
|---|---|
| Type, drag, swap photos by eye, keep tweaking | **`page`** → one HTML editor page |
| They only want a finished PNG of word / price / date changes | **`recompose`** with `texts` |
| Swap a photo area, or the background behind people | **`recompose`** with `photos` or `background` |

Do **not** use this to restyle, add new objects or make a new design.

## Step 1: look once, write `manifest.json`

Get the picture size (`python3 -c "from PIL import Image;print(Image.open('POSTER.png').size)"`), look at the poster, and write a manifest. Coordinates are pixels of the picture as you see it; boxes are `[x0,y0,x1,y1]`; rough is fine, tight is better.

```json
{"paper": [360, 200],
 "texts": [
   {"box": [65, 92, 391, 140],  "text": "TAKE THE",    "align": "left"},
   {"box": [66, 172, 500, 216], "text": "SLOW ROUTE",  "align": "left"}],
 "photos": [{"polygon": [[0,540],[180,560],[420,535],[720,470],[720,960],[0,960]], "image": "new-photo.jpg", "focus": [0.5, 0.5]}],
 "subjects": [{"box": [585, 300, 662, 440], "mode": "paper"}]}
```

- `texts`: one entry per line. `box` is where the OLD lettering is; `text` is the wording that should appear (for `page`: the wording that should appear when the editor opens, the new wording if the person already gave it, otherwise the current wording). Always set `"align": "left"` for left-aligned lines, `"center"` for centred. Optional: `fill`, `rotate`, `font` `{"family": "...", "weight": 700}`, `styleBox` (a clean line to copy the look from), `place` (where the new text goes), `textDefaults`.
- `photos`: a rough outline of each photo area (`"band": 0` for an exact shape such as a circle). End a polygon above any ribbon or label that overlaps it. For `recompose`, add `"image"` (a file path) to fill it.
- `subjects`: boxes of stickers, tags or people that lie on a photo and must stay on top (`"mode": "paper"` for paper tags, with top-level `"paper": [x, y]` at one point of plain paper; `"color"` for thin green things such as trees; `"rect"` for things the cut-out misses).
- Read the wording yourself; do not rely on OCR.
- **Set `"changed": true` on every text line the person should be able to retype** (the lines they asked to change, and for a vague request the lines you list). Those lines open already erased and retyped, and show and accept typing even in chat previews that block scripts; lines without it stay as the original pixels until the person edits them in a browser.
- **Be compact, not partial:** list every visible text line and photo area, but keep each entry minimal (box + wording; add `align`, `fill` only when needed). Skip pure decoration and system icons.

## Step 2a: hand editing page

```
python3 hoo.py page POSTER.png manifest.json -o poster-editor.html --image-size W H
```

Writes ONE self-contained HTML file (`W H` = the size you saw). Show it in the chat: publish it as an artifact if you have an artifact tool, otherwise send the file. Also send `layers.json`. The most reliable way to edit on a phone: open https://bakerstreethi.github.io/hooimgedit/editor/ in the browser, tap the open-file button and choose `layers.json` (it is read in the browser, nothing is uploaded). Tell the person that photo swapping and PNG export need the file opened in a normal browser (chat previews often block page scripts), while the text lines can be typed right in the preview. Tell the person: tap a line to retype it, tap a photo area to choose a new picture, "Replace background" swaps the backdrop, export gives a PNG (long-press to save on a phone). Say how many text lines and photo areas are editable and what you left out.

## Step 2b: finished PNG

```
python3 hoo.py recompose POSTER.png manifest.json -o POSTER-edited.png
```

Returns JSON with `output` (send that file) and `warnings` (pass them on in plain words). Never write over the original.

For a new background behind people, add `"background": {"path": "scene.jpg", "focus": [0.9, 0.5]}` and a `subjects` box per person or object to keep; add `decor` (`{"source": [x0,y0,x1,y1], "mode": "keep"}`) to carry sparks or snowflakes over, and `outline` after swapping a person.

## Check before handing over

Open the output and compare it with the original: changed lines (position, weight, colour, overflow), no old glyph fragments, untouched areas unchanged. If something old remains (ground, a wall), add a small `exclude` box touching ONLY the leftover (a box overlapping a subject erases part of it). If a correction makes it worse, go back to the previous manifest. Say plainly that new lettering is close to, not identical with, the original font, and list anything still off.

## Rules

- Preserve untouched pixels; do not rewrite wording the person did not ask to change, and do not "fix" their spelling or translation in passing.
- Do not paste image bytes into any call. Do not regenerate the image with a model unless asked.
- If the script fails, report the error plainly.
