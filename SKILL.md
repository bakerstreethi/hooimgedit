---
name: hooimgedit
description: Edit text or swap photos in an existing poster / social-media image (usually AI-generated) without regenerating it. Use when the user has an image and asks to change a headline, a word, a price, a date, a caption or a colour in it, or to replace a photo in it — "把标题改成…", "把图上的…改成…", "改个字", "换一张图", "change the text on this poster", "fix the typo in the image" — or to open it for hand editing. Runs a local tool; no image model, so the rest of the design stays pixel-identical.
---

# HooImgEdit

Local tool for raster posters: recognize text once, then edit text and detected
photo frames locally and export a PNG. **It never calls an image model**, so a
one-word change does not regenerate (or redraw, or garble) the rest of the image.

Use the installed `hooimgedit` MCP server, or the `hooimgedit` command. If the command is missing, run `pip install -q <this skill folder>` (or `pip install -q git+https://github.com/bakerstreethi/hooimgedit`). Installation
and runtime requirements are in [the project README](README.md). If neither is
available, say so and give the install steps from the README; do not fall back to
regenerating the image with a model unless the user asks for that.

## Chat route: no server, no upload (works in Claude.ai web/mobile, Claude Code, Codex)

The picture the person attached is already a file in your sandbox, so nothing needs to be uploaded anywhere.

1. Install once per session: `pip install -q git+https://github.com/bakerstreethi/hooimgedit` (add `--break-system-packages` if pip asks).
2. Look at the picture once and write `manifest.json` (see "Editable layers" below for the shape; coordinates are pixels of the picture as you see it).
3. Run `hooimgedit page POSTER.png manifest.json -o poster-editor.html --image-size W H`. It builds the layers and writes ONE self-contained HTML page.
4. Show `poster-editor.html` in the chat (publish it as an artifact if you have an artifact tool, otherwise send the file). The person taps text to retype it, taps a photo area to swap the picture, and exports a PNG, all inside the page.

If pip or GitHub is blocked, say so plainly and fall back to the hosted MCP service below. Do not regenerate the image.

## When to use it

Use it when **all** of these hold:

- there is a finished image the user wants to keep (generated or supplied), and
- the change is to text in it, a colour of that text, or a photo inside it.

For stylised lettering, or to swap the whole background behind people or objects
that stay, use **`recompose_poster`** (below; experimental). Do **not** use either
tool to restyle, add new objects, or make a new design: those need generation or a
design tool. If the user asks for both ("change the title, and make the sky pink"),
do the text here and say plainly what this tool does not cover.

## Background mode (default): one call, no browser

For a text or photo change, call **`edit_poster`** (or `hooimgedit edit`) once:

```json
{"path": "/local/poster.png",
 "edits": [{"find": "MAKE ROOM", "replace": "慢下来"}],
 "images": [{"frame": "image-0", "path": "/local/new-photo.png"}]}
```

- `find` is the text as it appears in the image — a whole line or just the part
  to change. Only the matched part is replaced. Use `{"layer": "t3", "text": "…"}`
  when the layer ID is known. Add `color`, `fs`, `align`, `weight` only when the
  user asks for that style change.
- Send every change for one poster in **one** call: it is all-or-nothing.
- Pass the image **path** the user gave (or the file attached to the chat). Do not
  read the image yourself and do not paste image bytes into any call; the result
  is compact JSON.
- First call analyzes the poster (up to a minute on CPU) and caches it by pixels;
  later calls on the same image are instant.

Read the result before answering:

- `output` is the new PNG. Send that file to the user.
- `changed` lists what was replaced; check each `from → to` is what the user meant.
- `warnings` must be passed on, briefly and in plain words. Typical ones: a
  font could not be matched for a small layer, the new text was shrunk, an
  approximate match was used. Never hide them and never call the result verified.
- On failure the error lists `candidates` (layer IDs and their text). Pick the right
  one only if it is unambiguous from the user's request; otherwise ask the user
  which line they meant, quoting the candidates.

If the user gave no edit but asks what can be changed, call `edit_poster` without
`edits` (or `analyze_image`) and answer from the layer list.

The same poster remembers earlier edits. To change a line that was already
changed, `find` its **current** text. To start from a different baseline, edit the
exported PNG as a new poster.

## Recompose: stylised lettering, swapped backgrounds (experimental)

Use `recompose_poster` (or `hooimgedit recompose poster.jpg manifest.json`) when OCR
cannot read the lettering, or the background must change while people or objects stay.
Unlike `edit_poster`, **you look at the poster once** and write a manifest of rough
pixel boxes `[x0,y0,x1,y1]`; the tool does the exact pixel work.

```json
{"path": "/local/poster.jpg",
 "subjects": [{"box": [140,770,585,1185]}, {"box": [640,600,885,1175], "mode": "color"}],
 "texts": [{"box": [190,88,715,455], "styleBox": [195,95,700,205], "text": "New\ntitle"}],
 "background": {"path": "/local/scene.jpg", "focus": [0.96, 0.5]},
 "decor": [{"source": [90,50,830,470], "mode": "keep"}]}
```

- One box per subject or group; use `"mode": "color"` for trees and other thin green
  things, `"rect"` for other things the cut-out misses. Boxes may be rough.
- `box` is the old lettering, `styleBox` one clean line to copy the look from, `place`
  where the new text goes. Lines are split on `\n`.
- `focus` ([0..1, 0..1]) decides which part of the new photo stays in frame: pick the
  part that sits well behind the subjects.
- Add `decor` to carry sparks and snowflakes to the new background. After swapping a
  person, add `outline` so the sticker edge follows the new shape.
- **Look at the output** and compare with the original. If something old remains
  (a patch of ground, a wall), give a small `exclude` box that touches **only** the
  leftover; a box that overlaps a subject erases part of it. If the result got worse,
  go back to the previous manifest instead of piling on fixes.
- Pass on `warnings`. Say plainly that the new lettering is close to, not identical
  with, the original, and list any leftovers you can see.

### Collage posters, and handing the last touches to the person

- `photos`: `{"polygon": [...], "image": "new.jpg", "focus": [x, y]}` per photo area; add `"paper": [x, y]` (a point of plain paper) so torn edges survive. Keep stickers and tags that lie on a photo in `subjects` (`"mode": "paper"` for paper tags).
- Text: `align`, `rotate`, `fill`, `stroke: "none"`, `font`; shared defaults in `textDefaults`.
- Keep ribbons and labels out of a photo polygon: end the polygon just above them rather than relying on the cut-out.
- If the person wants to type text and drop pictures themselves, call `open_poster_editor` with the same manifest (texts hold the CURRENT wording). Without MCP Apps support, fall back to `recompose_poster`.

## Look at the result

Verify visually before handing it over: open the output PNG and compare it with
the original. Check the changed lines for position, weight, colour and overflow,
that no old glyph fragments remain, and that untouched areas are unchanged. If a
line looks wrong, adjust it (`fs`, `color`, `weight`, `align`, or a shorter text)
and call again, or offer editor mode. State anything that still looks off.

Known limits you should expect on the output: Linux + Tesseract can miss small
text or split a line (the missed part stays in the pixels), complex or photo
backgrounds can leave faint ghosts after text removal, and the matched font is a
look-alike, not the font the image was made with.

## Editable layers: from a picture to a click-to-edit editor

Use this when the person wants to type into the text and drop pictures onto photo areas
themselves. **You only look and give positions; the tool does every pixel and model step**
(cut-out, measuring colour and size, erasing old lettering, building layers). Never hand the
person a layer file; they give you a picture and get an editor.

1. Get the image size (`python3 -c "from PIL import Image;print(Image.open('IMG').size)"`), then look at
   the picture once. Coordinates are pixels of the original image, `[x0, y0, x1, y1]`.
2. Write a manifest (a JSON file next to the image):
   - `texts`: `[{"box": [...], "text": "wording as it is now", "align": "left|center"}]`, one tight box per
     line. Read the wording yourself: the tool's OCR (used only when `text` is omitted) mis-reads stylised
     lettering about half the time. Optional: `fill`, `rotate`, `font` `{"family": "...", "weight": 700}`,
     `textDefaults`.
   - `photos`: `[{"polygon": [[x, y], ...]}]`, rough outline of each photo area (add `"band": 0` for a
     shape that should be used exactly, such as a circle). End a polygon above any ribbon or label that
     overlaps it.
   - `subjects`: boxes of stickers, tags or labels that lie on a photo and must stay on top (`"mode":
     "paper"` for a paper tag, with top-level `"paper": [x, y]` pointing at plain paper).
3. Call MCP tool `open_poster_editor` with `path` and `manifest`; without MCP run
   `hooimgedit layers IMG manifest.json` (opens the local editor) or `hooimgedit html DOC_ID -o page.html`
   to get one self-contained page. Hosts that cannot show pages get a text summary only.
4. Tell the person what is editable (how many text lines and photo areas) and what you left out.

### Hosted service (MCP over HTTP)

If the connected server offers `open_poster_editor(manifest, imageSize?, uploadId? | imageUrl?)`, it is the hosted
service (docs/hosted.md). Default flow, which needs no network access from your shell:

1. Look at the poster once and write the manifest as above (no `path`, no photo `image` paths). Note the size of the
   picture as you saw it and pass it as `imageSize: [width, height]`; the service rescales to the real file.
2. Call `open_poster_editor` with just the manifest and `imageSize`. Give the person the returned `editorUrl` and say:
   "open it and pick the same poster file once". The layers are built when they pick it.
3. Hand over the picture when you can, in this order: pass `image` if the tool accepts an attached file (ChatGPT), pass
   `imageUrl` if the picture has a public https address, or, with a shell that has network access, run the
   `curl --data-binary @poster "<directUploadUrl>"` command from the reply (one try; never work around a refusal).
   Any of these gives finished layers at once. With none of them the person picks the file in the editor.

Do not paste image data into tool arguments. In the editor, tapping a photo area opens the picture chooser; "Replace
background" swaps the whole backdrop.

## Editor mode: when the user wants to adjust by hand

Offer it when the user wants to move things, pick a photo by eye, or fine-tune
after a background edit. `edit_poster` and `open_editor` return an `editor` URL
(local, tokenized; it works only while the MCP process runs and only on the
user's own machine). Tell the user to open it; do not claim it is a hosted app
or an embedded view. Unsaved browser work is saved with **Save**; afterwards
`export_png` returns the editor's PNG when it is current, and renders headlessly
otherwise. Reopen saved documents rather than reanalyzing them.

Command-line equivalents: `hooimgedit analyze IMG`, `hooimgedit edit IMG -r OLD NEW`,
`hooimgedit serve --doc ID`.

## Decisions to keep

- Preserve untouched source pixels. Cleanup patches stay at the original glyph
  location, even when text is moved or resized.
- Keep a photo's alpha mask fixed to its frame and its border decoration separate
  from the replacement photo.
- Do not rewrite wording the user did not ask to change, and do not "fix" their
  text, translation or spelling in passing.
- Never label manual coordinates, example drawing geometry or a guessed match as
  automatic recognition. Report how a layer was matched (`match`).
- Do not spend model tokens per keystroke or per tweak; one `edit_poster` call per
  batch of changes. Navigation and reopening never rerun OCR or cleanup.
- Never write the output over the user's original image. The tool refuses to
  overwrite an existing file unless `overwrite` is set; do not set it unasked.

Complex masks, handwriting, photo-background repair and exact font identity remain
review items; see the README's limits.
