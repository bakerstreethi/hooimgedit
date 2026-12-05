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

## Source package

- `hooimgedit/engine`: executable Python JSON tool, OCR host, font fitting, masks.
- `hooimgedit/service.py`: durable documents, loopback HTTP and stdio MCP adapter.
- `hooimgedit/web`: small bilingual DOM editor and browser PNG renderer.
- `skills/hooimgedit`: decisions and verification rules for a calling assistant.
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
