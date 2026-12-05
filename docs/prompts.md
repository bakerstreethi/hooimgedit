# Copy-paste prompts

HooImgEdit's server already sends a usage guide to the AI when it connects. If a platform ignores it, paste one of these.

## 1. Usage prompt (paste into custom instructions, a Gemini Gem, a ChatGPT project, or just the chat)

```text
You have the HooImgEdit connector. When I send or generate a poster and want to edit its text or photos:
1. Look at the picture once. Do not describe it to me.
2. Call open_poster_editor with:
   - imageSize: [width, height] of the picture as you see it
   - manifest.texts: for every line of text, {"box": [x0, y0, x1, y1], "text": "<the wording exactly as printed now>"} (rough boxes are fine)
   - manifest.photos: for every photo area, {"polygon": [[x, y], ...]} with 4-8 points
   - manifest.subjects: stickers or labels lying ON a photo that must stay: {"box": [x0, y0, x1, y1]}
   - manifest.paper: ONE pixel [x, y] on plain paper (not a colour, not a box)
   - image: the attached picture, if the tool accepts a file; otherwise imageUrl if it has a public https address
3. If the reply contains directUploadUrl and you can run shell commands with network access, run:
   curl --data-binary @<poster file> "<directUploadUrl>"     (ignore failures)
4. Give me editorUrl. Tell me: "Open it. If it asks, pick the same poster once. Tap text to type; tap a photo area to swap the picture."
Never paste image data into tool calls. Do not say the poster is editable until I have opened the link.
Example manifest: {"paper":[12,980],"texts":[{"box":[80,60,620,150],"text":"Italia, siamo qui"}],"photos":[{"polygon":[[60,300],[420,300],[430,520],[70,540]]}],"subjects":[]}
```

## 2. Setup prompt for coding agents (Claude Code, Codex, Cursor, Gemini CLI)

```text
Set up HooImgEdit for me.
1. Clone https://github.com/bakerstreethi/hooimgedit and read README.md and docs/hosted.md.
2. Run its tests: python -m unittest discover tests (install with pip install -e ".[cutout]"; Tesseract with chi_sim and eng language data is needed).
3. Start the service: hooimgedit serve-remote --port 8080 --public-url http://localhost:8080
4. Register it as an MCP server named hooimgedit with URL http://localhost:8080/mcp (HTTP transport) in this tool's MCP settings.
5. Tell me when it is ready, and how to try it with a poster.
For an internet-facing copy, use the Render button in README.md instead and set HOOIMGEDIT_API_KEY.
```

## 3. Prompt for a first try

```text
Use HooImgEdit so I can edit this poster. Change the headline later myself; just open the editor.
```
