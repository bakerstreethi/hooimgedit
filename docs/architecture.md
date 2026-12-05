# From poster to editable document

HooImgEdit separates recognition, editing and image caching. The reusable unit is
a tool and a saved document; a new autonomous agent is not required.

1. **Recognize once.** Read user-selected image bytes. Apple Vision or Tesseract
   supplies automatic text candidates. Optional host observations are separately
   calibrated against OCR. Render local font candidates and compare glyph pixels.
   Compare source manifests without silently substituting their wording for OCR.
2. **Persist the source.** Keep original pixels, hash, source palette, font-face
   candidates, immutable removal patch bounds and independent element bounds.
   Photo candidates carry fixed alpha masks and optional original-pixel border
   overlays. Documents remain `needs_review`.
3. **Edit locally.** Text input, dimensions, positions, color and replacement
   image bytes update the document. No OCR, repair or image model runs here.
   The original source stays visible for unchanged elements. A changed element
   activates its patch at its original position and draws its new content.
4. **Cache and export.** Debounced browser saving persists JSON and a revisioned
   PNG. An assistant reads compact layer metadata, not megabytes of image data
   on every turn. Export refuses a stale PNG after an MCP change; reopen and save
   in the editor. Editor entry restores saved data, never triggers cleanup.

## Background mode

The same saved document can be edited and rendered with no browser. `edit_poster`
(MCP) and `hooimgedit edit` (CLI) analyze a poster (cached by pixels), apply text and
photo replacements to the document in memory, save it as a new revision, and render a
PNG with `hooimgedit/render.py`. Either every replacement in a call is applied or none.

1. **Match.** A replacement names text, not coordinates. `find_layer` tries an exact
   line, then a part of one line, then a close approximation (always reported). Any
   ambiguity or miss raises `EditError` carrying candidate layers, never a guess.
2. **Edit.** `set_text` stores `originalText` once, then updates `text` and sets
   `changed`. Before the first edit of a layer, two things are estimated from the
   immutable source pixels: regular or bold (ink density of the source against real
   renderings of both weights) and, when the recognizer's font fit failed, colour and
   em size. A layer without a fit is reported as a warning.
3. **Render.** Same recipe as the browser export: source, patches of changed layers
   at their original boxes, then changed text and photos. Differences are deliberate:
   the first baseline is derived from the ink top of `originalText`, so new text sits
   where the old one sat; letter spacing is applied; `autoFit` layers shrink (down to
   half size) rather than wrap or clip, and warn. Fonts come from `$HOOIMGEDIT_FONTS`,
   `<data>/fonts`, then fontconfig, then a short list of system fallbacks.
4. **Write.** Exports go to `<data>/exports` unless a new `.png` path is given;
   existing files are not overwritten without an explicit flag.

The renderer is a second implementation of the compositing recipe (the first lives in
`web/app.js`), so the two can differ by a pixel. The browser editor stays the reference
for manual work; `export_png` prefers its saved PNG when that is current.

## Recompose

`hooimgedit/recompose.py` does not use the layer document. It takes a poster plus a
manifest written by the host AI and returns a PNG in one pass. The split is deliberate:
the AI supplies *what is where* (a handful of rough boxes, a string, a focus point);
the tool supplies *the exact pixels*.

1. **Subjects.** A saliency model (silueta, ONNX, 44 MB, downloaded once and checksum
   pinned) gives a soft prior. The prior, the interior of closed white sticker outlines
   and the sure-foreground core seed one GrabCut run. `rect` and `color` subjects run in
   their own GrabCut so their colours do not leak into the others' models. `exclude`
   boxes force background. Without the model the same code runs from boxes alone.
2. **Text.** In the style box, pixels far from the surrounding backdrop are lettering;
   the fill is the median colour of its eroded interior, the stroke the dominant rim
   colour, the stroke width rim area over fill perimeter. The old text mask is inpainted
   (when the background is kept) and new text is fitted into `place` with PIL.
3. **Decor.** A 41 px median blur estimates the paper without thin strokes; connected
   components of the difference become RGBA sprites (old backdrop removed from soft
   edges). They are pasted back in place or re-scattered with a seeded RNG, away from
   subjects and text.
4. **Compose.** Background (cover-fit with focus/zoom) or the original with text erased,
   decor, subjects through a lightly feathered mask, optional redrawn outline, text.

Known weaknesses: thin structures against a pale sky (tree tops), subject boxes that
include foreground-coloured ground, glyph shapes that only approximate hand-drawn
lettering, and the font being fixed (a font-matching step is future work).

## Layers and the in-chat editor

`recompose.build_layers` reuses the recompose measurements but returns a layer document:
text layers (measured colour, fitted font size, an inpainted patch of the old lettering)
and photo frames (the photo polygon refined by paper colour, minus the `subjects`, as an
alpha mask). The editor renders frames first and text above them, so text stays clickable
over a frame's bounding box. `standalone.py` inlines the editor and, optionally, a document into
one HTML file; with no document it waits for a layer `.json` or for an MCP Apps host to deliver
one (`ui/initialize` handshake, then `ui/notifications/tool-result`, document in `_meta`).
Everything after the manifest runs in the browser, with no model call.

## Source package

- `hooimgedit/engine`: executable Python JSON tool, OCR host, font fitting, masks.
- `hooimgedit/service.py`: durable documents, layer matching and edits, CLI, loopback HTTP and stdio MCP adapter.
- `hooimgedit/render.py`: headless compositor (Pillow) used by background mode.
- `hooimgedit/web`: small bilingual DOM editor and browser PNG renderer.
- `skills/hooimgedit/SKILL.md`: decisions and verification rules for a calling assistant.
- `examples`: original source artwork; no commercial template library.

Engine request: `imageBase64` (PNG/JPEG/WebP bytes or data URL), optional `hostScene`
in percentage coordinates, optional `manifest` (`title`/`body`), `mode:"repair"`.
Engine output: `schemaVersion:"0.5"`, `width`, `height`, immutable `source`,
`sourceSha256`, `layers`, `imageFrames`, `surfaces`, OCR provenance and warnings.
Text uses pixel coordinates `x/y/w/h`, `fs`, `font`, optional `fontFace`, `weight`,
`color`, `align`, `lineHeight`, `letterSpacing`. `px/py/pw/ph` locate source patches.
Frames include `source`, `alphaMask`, `borderOverlay` and candidate provenance.
Engine stdin/stdout accepts bytes only; remote asset fetching belongs to the host.

An existing product can adapt these results to its own scene protocol and canvas,
while keeping domain state and UI separate. Keep brand logos and template libraries
in the host. For new designs created as native text/photo components, retain that
original structured document; reverse-engineering a PNG adds unnecessary ambiguity.

## What earlier integration taught us

Native template editors are predictable because content fields and photo slots
already exist. Raster conversion has extra unknowns: exact glyph bounds, actual
fonts, layers hidden behind text, and photo boundaries. Treating these unknowns
as solved and repeatedly repairing on editor entry makes editing both slow and
destructive. Preserve the good native interaction; make recognition a separate,
cached transition, and make uncertainty observable in evidence.

Role-based palette changes should distinguish heading, emphasized text, body,
caption, surface and accent container. Apply contrast against the actual container,
and preserve the source palette. This minimal public UI intentionally offers
source swatches for selected text rather than claiming a complete automatic
semantic recoloring system. More advanced host palettes are separate adapters.

## Fidelity boundaries

Flat background repair is a local reconstruction candidate. It can remove ink,
but it cannot recover the true hidden texture from one image. Font fitting is
limited by installed fonts and heuristic glyph segmentation. A torn edge can be
represented by a rectangular RGBA mask plus decoration overlay; an inaccurate
detector still produces an inaccurate boundary. Hand-drawn marks inside photos
cannot be reliably transferred to new photography by masking alone.

This release's own examples are controlled source drawings, not a benchmark for
arbitrary production posters. Their coordinates are used only to draw source PNGs,
never provided to the recognition pipeline. See the verification record for
actual checks and unverified platforms. No private/customer screenshots are used.

MCP reference: [tools](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-11-25/server/tools.mdx)
and [lifecycle](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-11-25/basic/lifecycle.mdx).
