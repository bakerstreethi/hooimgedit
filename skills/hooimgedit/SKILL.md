---
name: hooimgedit
description: Turn an existing raster poster into locally editable text and photo-frame candidates with HooImgEdit's actual OCR tool and browser editor, or edit a saved HooImgEdit document without regenerating the poster.
---

# HooImgEdit

Use the installed `hooimgedit` MCP server or `hooimgedit serve`. Installation and
runtime requirements are in [the project README](../../README.md).

For a new poster, call `analyze_image` with the user-selected local path. It runs
OCR and real local-font rendering, then saves an immutable source and candidate
layers. Record detection provenance; source manifests can verify content but do
not prove recognition. This release never calls an image model.

Call `open_editor` with the returned document ID. The link opens the minimal local
editor; it is not a hosted app or an embedded MCP App. Keep the MCP process running
while the browser is open. Reopen saved documents rather than reanalyzing them.

Use `read_document` for compact metadata, `update_text` for text/style/geometry,
and `replace_image` for detected photo frames. These are ordinary local edits;
do not spend model tokens on each keystroke or rerun cleanup on navigation.
Open/reload the editor after external tool changes. Save/export in the browser
before calling `export_png`; stale cached PNGs are explicitly rejected.

Preserve untouched source pixels. Keep cleanup patches at the original glyph
location when moving text. Keep the alpha mask fixed to the photo frame and its
border decoration separate from the replacement photo. Candidate fonts may differ
from the source: generated raster text does not carry reliable font metadata.

Verify visually: unchanged source, all visible text including small labels,
baseline/line breaks, original-location repair, moved/resized text, masked photo
replacement, reopened document and full-size PNG. Complex masks, handwriting,
photo-background repair and exact font identity remain review items. Never label
manual coordinates or example drawing geometry as automatic OCR results.
