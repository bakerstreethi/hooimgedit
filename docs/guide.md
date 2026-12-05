# HooImgEdit reference guide

> The short project page is the [README](../README.md). This is the full reference (background mode, local editor, stdio MCP, recompose manifests).

# HooImgEdit

**Edit the image. Keep the design.**

Local-first image-to-editable-layer tools for AI-generated posters: recognize
text, adjust it inline, replace detected photo frames, and export a PNG without
regenerating the whole poster for every change.

[中文说明](../README.zh-CN.md) · [Skill](../skills/hooimgedit/SKILL.md) ·
[Architecture and limits](architecture.md) · [Verification](verification.json)

> Experimental v0.1.0. A working local editor and stdio MCP tool, **not** a promise
> of lossless source-file recovery. OCR, masks, repair and font matching need review.

![Local bilingual editor with automatically recognized original demo artwork](editor.png)

## Two ways to work

| | **Background mode** | **Editor mode** |
|---|---|---|
| Driven by | an AI assistant (Skill / MCP) or one command | you, in the browser |
| Interface | none: old text → new text in, PNG out | local editor: click, type, drag, drop a photo |
| Best for | "change the headline to …", many variants of one poster | fine layout, choosing photos by eye |
| Model calls | none (the assistant sends one short request) | none |

Both work on the same saved document, so a background edit can be opened in the
editor afterwards (`hooimgedit serve --doc <id>`) for hand adjustment.

## Background mode (no browser)

```bash
# Recognize once (cached), replace text, write a new PNG next to the original:
hooimgedit edit poster.png -r "MAKE ROOM" "慢下来" -r "SLOW DAYS" "好日子"
# Choose the output, set a layer by ID, swap a detected photo frame:
hooimgedit edit poster.png -l t1 "New title" -i image-0 new-photo.jpg -o out.png
# List what is editable (layer IDs, text, geometry; no image bytes):
hooimgedit analyze poster.png
```

Every command prints one JSON object (`output`, `changed`, `warnings`; on failure
`error` plus the `candidates` to choose from) so an assistant can read it cheaply.

- **Matching.** `-r OLD NEW` finds the text layer by exact line, then by a part of
  a line (only that part is replaced: `SLOW DAYS` inside `FOR SLOW DAYS` gives
  `FOR 好日子`), then by close approximation (reported as a warning). An ambiguous
  or missing match fails and lists the layers, instead of guessing.
- **All or nothing.** If any replacement in one call cannot be applied, none is
  saved.
- **Looks like the original.** New text sits on the baseline of the old text, keeps
  its colour, and picks regular or bold by comparing the original's ink density.
  Text longer than the old box is shrunk (to at most half size) unless you pass
  `--no-fit`; a warning says when that happened or when it still does not fit.
- **Honest about weak spots.** When the recognizer could not match a font (small or
  low-contrast text), the edit still runs with colour and size taken from the
  source, and a warning tells the caller to check that layer.
- **Documents remember edits.** Analysis is cached by image pixels. Running `edit`
  on the *original* poster again continues from the earlier edits, so refer to the
  current text. Edit the exported PNG instead to treat it as a new poster.
- **Fonts.** Installed fonts are used. Put brand fonts (`.ttf`, `.otf`, `.ttc`
  named like the font family) in `$HOOIMGEDIT_FONTS` or `<data folder>/fonts`; they
  are searched first. Chinese text needs a CJK font such as Noto Sans CJK.

The headless renderer (`hooimgedit/render.py`) follows the same recipe as the
editor's PNG export, but it is a separate implementation, so a PNG from background
mode can differ by a pixel or two from one exported in the browser.

## Recompose a stylised poster (experimental)

Background mode works when the poster's text is ordinary and the layout is regular.
For stylised lettering, sticker-style cut-outs and doodles, `recompose` takes a
different route: **the AI looks at the poster once and writes a short manifest of
rough boxes; the tool does all pixel work with no further model call.**

```bash
hooimgedit recompose poster.jpg manifest.json -o out.png
```

```json
{"subjects": [{"box": [140,770,585,1185]},
              {"box": [640,600,885,1175], "mode": "color"}],
 "texts":    [{"box": [190,88,715,455], "styleBox": [195,95,700,205],
               "text": "冬天去罗浮敦\n过圣诞", "place": [90,110,810,420]}],
 "background": {"path": "scene.jpg", "focus": [0.96, 0.5]},
 "decor":    [{"source": [90,50,830,470], "mode": "keep"}]}
```

- **subjects**: things to keep, one rough box each. The tool cuts them out precisely
  (a small saliency model as a prior, the white sticker outline as a cue, GrabCut to
  refine). `mode: "rect"` / `"color"` handle things the prior misses (props, tree
  branches); `exclude` removes leftovers of the old background.
- **texts**: `box` is the old lettering; `styleBox` is one clean line to copy from.
  The tool measures fill, stroke colour and stroke width, erases the old text
  (inpainting) and draws the new text in that style. It uses an installed CJK font, so
  the glyph shapes are *close*, not identical, to hand-drawn lettering.
- **background**: replaces everything except the subjects. `focus` chooses which part
  of the photo stays in frame.
- **decor**: thin doodles (sparks, snowflakes) are lifted into sprites and either
  kept where they were or re-scattered (`"mode": "scatter"`, with `area`, `count`).
- **photos** (collage posters with torn-paper edges): `{"polygon": [...], "image": "new.jpg", "focus": [0.5, 0.3], "zoom": 1}`.
  The polygon is rough; inside a band around it, anything that looks like the paper
  colour (`"paper": [x, y]` samples it) is left alone, so the torn edge survives.
  Stickers and tags that sit on a photo go in `subjects`; `"mode": "paper"` keeps a
  paper tag by its colour when a rectangle cut-out fails.
- **text options**: `align` (`left`/`center`), `rotate`, `fill`, `stroke` (`"none"`),
  `strokeWidth`, `font` (`{"family": "Noto Serif CJK SC", "weight": 700}`), and
  `textDefaults` / top-level `font` shared by all lines.
- **outline**: `{"width": 7, "inner": {...}}` redraws a sticker edge from the subject
  mask, for when a person has been swapped. Implemented and unit-tested; not yet
  exercised on a real swap.

Install the cut-out extra with `pip install "hooimgedit[cutout]"`. The first run
downloads a 44 MB model (silueta, checksum-checked) into `<data>/models`. Without
`onnxruntime` or without network, `recompose` still runs with box-only cut-outs and
says so in `warnings`. MCP tool: `recompose_poster` (9 tools in total).

**Measured on one poster** ([details](case-study-lofoten.md)): an assistant that
writes its own image code used about 17k output tokens; the manifest route used about
3k, with a result that is close but not identical, and it still leaves small
leftovers that the assistant has to look for. Treat it as experimental.

## Click-to-edit layers, and the editor inside an AI chat (experimental)

The same manifest can produce **editable layers** instead of a finished PNG, so a
person (not the model) does the last touches:

```bash
hooimgedit layers poster.png manifest.json   # texts hold the CURRENT wording
```

In the browser editor, click a text box to type in it (no model call), upload or paste
pictures into the **Photos** tray on the left, then drag a thumbnail onto a photo
frame (or select a frame and click a thumbnail). Stickers, tags and torn edges stay on
top because the frame's mask excludes them.

For AI platforms there are two routes, both without a local server:

- `hooimgedit html DOCUMENT_ID -o editor.html` writes one self-contained page for one
  layer document (what we published as a Claude artifact).
- The MCP tool **`open_poster_editor`** (`path`, `manifest`) returns the layer document
  in the result's `_meta` and declares the `ui://hooimgedit/editor` resource
  (`text/html;profile=mcp-app`), so MCP Apps hosts can render the editor in the chat and
  hand it any poster. The same page also opens any layer `.json` via "Open layers file".

**Status:** the page and the protocol messages are covered by tests and by a mock
host; I have *not* verified it in a real Claude or ChatGPT client. Known limits of
sandboxed frames: downloads are blocked, so export shows the PNG to long-press/right-click
save. Automatic layer detection for an arbitrary poster still needs the AI to write
the manifest once; nothing in the page does OCR. See
[the menu-poster case](case-study-menu.md) for measured costs.

## Hosted service (online)

`hooimgedit serve-remote` is the online mode: MCP over HTTP, one-time upload addresses, shareable editor links, API key.
An assistant calls `create_upload`, sends the picture to that address, then `open_poster_editor` with the upload ID and the
manifest; the service does all pixel work and returns a link. See [docs/hosted.md](hosted.md) for deployment, safety
rules and what is still missing (accounts, OAuth, quotas, clean-up).

## Run the editor locally

Python 3.10+; macOS with Xcode Command Line Tools, or Linux with Tesseract and the
language packs you need (`eng`, `chi_sim` by default). Installed fonts are used for
matching. No API key, hosted account, Canva, GPU or model subscription is required.

```bash
git clone https://github.com/bakerstreethi/hooimgedit.git
cd hooimgedit
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
hooimgedit serve
```

Open the printed loopback URL. Upload `examples/slow-days.png` or your poster.
Click a layer, double-click text to type, edit its properties, drag its frame or
corner, and drop a replacement image into a detected photo frame. Click outside
to deselect. Preview hides controls; Save persists editable layers and a PNG;
Export downloads the current PNG. English/中文 is selectable in the header.

Documents, original pixels, cleanup patches, masks, source colors and PNGs stay in
`~/.local/share/hooimgedit`; override with `HOOIMGEDIT_DATA`. Keep this directory
out of public repositories. The tokenized editor binds only to `127.0.0.1`.
The first recognition can take tens of seconds on CPU; ordinary edits do not run
OCR, background repair or a generative model again. Reuploading the same pixels
reopens the saved document.

## Connect an AI assistant through MCP

Configure a client that supports local stdio MCP servers:

```json
{
  "mcpServers": {
    "hooimgedit": {
      "command": "/absolute/path/hooimgedit/.venv/bin/hooimgedit",
      "args": ["mcp"]
    }
  }
}
```

Tools: `analyze_image`, `open_editor`, `read_document`, `update_text`,
`replace_image`, `export_png`, `edit_poster`, `recompose_poster` and `open_poster_editor`. **`edit_poster` is the one to use
for background edits**: one call analyzes (cached), replaces text and/or photos and
returns the PNG path, with no browser step. `export_png` now renders headlessly when
the editor has not saved a current PNG. `open_editor` and the `editor` URL returned
by `edit_poster` give a browser editor for manual fine-tuning; this is not an iframe
integration with every AI platform. The process must stay running while it is open.
Protocol target: MCP `2025-11-25`, newline-delimited JSON-RPC over stdio.
Only explicitly supplied local image paths are read. A client can install the
included `skills/hooimgedit` folder in its own skill directory; installing the
Skill alone does not install Python or start the tool server.

Example request: “Use HooImgEdit to change the headline in this poster to …, keep
the rest of the design.” The assistant calls `edit_poster` once; the result carries
compact metadata, never image bytes, so each edit costs a few hundred tokens rather
than a regenerated image. `output`, if given, must be a new `.png` path (existing
files are not overwritten unless `overwrite` is set); the default is the data
folder.

`edit_poster` arguments (all optional except one of `path` / `id`):

```json
{"path": "/local/poster.png",
 "edits": [{"find": "MAKE ROOM", "replace": "慢下来"},
           {"layer": "t3", "text": "New caption", "color": "#21483f"}],
 "images": [{"frame": "image-0", "path": "/local/new-photo.png"}],
 "output": "/local/poster-v2.png", "autoFit": true}
```

## What it does today

- Actual automatic OCR using Apple Vision on macOS or Tesseract on Linux.
- Candidate local-font fitting through real rendering and pixel comparison.
- Immutable source pixels, local text-removal patches, editable text geometry.
- Native inline text, font/size/color/alignment, frame drag/resize/rotation.
- Candidate photo frames, fixed raster alpha masks and separate edge overlays.
- Source palette, editable JSON persistence, browser PNG caching and export.
- Independent Python tool, minimal browser interface and a reusable Skill.

## Practical limits

Raster images do not include exact font files. A visually similar fitted font is
not proof of the font used in generation; missing fonts can cause substitution.
Fine print, vertical text and complex layouts may be missed or grouped badly.
Local inpainting can leave ghosts on textured/photo backgrounds. Photo detection
currently favors large textured windows bounded by flat surfaces; it is not a
general segmentation model. Decorative edge overlays retain observed pixels;
hand-drawn effects inside a new photo are **not** regenerated automatically.
No cloud multi-user sync, production auth, general undo history, or remote GPU
service is included. macOS behavior is exercised; Linux fallback and Windows
compatibility require further end-to-end validation.

Linux with Tesseract is rougher than macOS with Apple Vision: small or low-contrast
text can be missed or split (a visible fragment of a line may stay in the original
pixels) and font fitting may fail for it. Background mode reports such layers as
warnings; review them before publishing. Everything runs on your own machine;
there is no hosted or multi-user service yet.

## Examples and ownership

Only two simple, original programmatically drawn demonstration posters and one
replacement illustration are included. Their drawing code is in
`examples/generate.py`; the recognition pipeline is **not given** their geometry.
Demo artwork is CC0. Code is AGPL-3.0 (earlier versions were MIT). No commercial/customer templates, brand files,
private source posters, credentials, or font binaries are distributed. Third-party
libraries retain their own licenses. An earlier private prototype is not included
or relicensed; this package uses its own raster primitives.

## Development

```bash
python examples/generate.py
python -m unittest discover -s tests
```

See [architecture](architecture.md) for the source/patch/edit/cache lifecycle,
integration hooks and evidence boundaries. Contributions with a small original
or permission-cleared failing image and observable expected behavior are welcome.
If this solves a recurring edit-after-generation problem for you, a GitHub star
helps others discover the project.
