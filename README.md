# HooImgEdit

**Edit the image. Keep the design.**

Local-first image-to-editable-layer tools for AI-generated posters: recognize
text, adjust it inline, replace detected photo frames, and export a PNG without
regenerating the whole poster for every change.

[中文说明](README.zh-CN.md) · [Skill](skills/hooimgedit/SKILL.md) ·
[Architecture and limits](docs/architecture.md) · [Verification](docs/verification.json)

> Experimental v0.1.0. A working local editor and stdio MCP tool, **not** a promise
> of lossless source-file recovery. OCR, masks, repair and font matching need review.

![Local bilingual editor with automatically recognized original demo artwork](docs/editor.png)

## Run locally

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
`replace_image`, `export_png`. The server returns a browser editor URL; this is
not an iframe integration with every AI platform. The process must stay running.
Protocol target: MCP `2025-11-25`, newline-delimited JSON-RPC over stdio.
Only explicitly supplied local image paths are read. A client can install the
included `skills/hooimgedit` folder in its own skill directory; installing the
Skill alone does not install Python or start the tool server.

Example request: “Use HooImgEdit to change the headline in this poster, keep the
rest of the design, and let me replace the photo locally.” Read compact metadata
rather than sending full image bytes back into a model on each edit.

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

## Examples and ownership

Only two simple, original programmatically drawn demonstration posters and one
replacement illustration are included. Their drawing code is in
`examples/generate.py`; the recognition pipeline is **not given** their geometry.
Demo artwork is CC0. Code is MIT. No commercial/customer templates, brand files,
private source posters, credentials, or font binaries are distributed. Third-party
libraries retain their own licenses. An earlier private prototype is not included
or relicensed; this package uses its own raster primitives.

## Development

```bash
python examples/generate.py
python -m unittest discover -s tests
```

See [architecture](docs/architecture.md) for the source/patch/edit/cache lifecycle,
integration hooks and evidence boundaries. Contributions with a small original
or permission-cleared failing image and observable expected behavior are welcome.
If this solves a recurring edit-after-generation problem for you, a GitHub star
helps others discover the project.
