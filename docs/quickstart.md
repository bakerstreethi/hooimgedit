# Quick start for every AI platform

Everything below uses the hosted preview service at `https://hooimgedit.onrender.com` (connector address `https://hooimgedit.onrender.com/mcp`). It is free for now, may take up to a minute to wake up, and does not keep files after a restart.

## Optional: run your own copy

Only needed for privacy-sensitive use or development. Use the *Deploy to Render* button in the [README](../README.md), or run the Docker image (`docker build -t hooimgedit . && docker run -p 8080:8080 -v hoo:/data hooimgedit`). Then replace `https://hooimgedit.onrender.com` below with your address and check `/healthz` answers `{"ok": true}`.
Free Render instances sleep after 15 minutes and lose their disk on restart; for lasting use take a paid instance with a disk, or a VPS with Docker plus Caddy for HTTPS.
Own domain on Render: Settings → Custom Domains → add it, create the CNAME record shown, wait for verification, then set `HOOIMGEDIT_PUBLIC_URL`.
Protect your copy: set `HOOIMGEDIT_API_KEY` and use `https://YOUR-ADDRESS/mcp/<key>` where a platform only asks for a URL; keep `HOOIMGEDIT_SECRET` fixed (the blueprint generates one).

## Claude (web, desktop, mobile)

1. Settings → Connectors → **Add custom connector**. URL: `https://hooimgedit.onrender.com/mcp` (or `/mcp/<key>`). A warning that the connector is unverified is normal for custom connectors.
2. Optional but recommended: Settings → Capabilities → **Allowed websites** → add `hooimgedit.onrender.com` (domain only). This lets Claude's sandbox send the picture straight to the service.
3. New chat → send the poster → *“Use HooImgEdit so I can edit this poster.”*
4. Open the link. If the layers are not built yet, pick the same poster once. Tap text to type.

Note: Claude can show the editor inside the chat on some clients; if you see an empty frame, use *Open in browser*.

## ChatGPT

1. Settings → Apps / Connectors → enable developer mode → add an MCP server: `https://hooimgedit.onrender.com/mcp`.
2. Attach the poster in the chat and ask the same sentence. ChatGPT passes attached files to tools that declare a file parameter, and HooImgEdit does (`image`, `openai/fileParams`). Some mobile builds reportedly send only an ID without a download URL; the editor then asks you to pick the file.
3. Not yet tested by the maintainers: please report what you see.

## Gemini

1. On gemini.google.com → Settings → Connected apps → **Add a custom app** → the MCP URL. Google's help page says this is currently English-only and for personal accounts with Keep Activity on; it then also shows in the mobile app.
2. Ask in English: *“Use HooImgEdit so I can edit this poster.”* Gemini cannot hand your picture to the tool, so open the link and pick the poster once.
3. Not yet tested by the maintainers.

## Coding agents (Claude Code, Codex, Cursor, Gemini CLI)

```bash
claude mcp add --transport http hooimgedit https://hooimgedit.onrender.com/mcp
```
Other clients: add an HTTP MCP server with the same URL. These agents have a shell, so they can `curl` the file to the `directUploadUrl` the tool returns. See the setup prompt in [prompts.md](prompts.md).

## If something fails

| Symptom | Likely cause |
|---|---|
| Connector cannot connect | Service asleep (wait 60 s, retry) or wrong URL; open `/healthz` in a browser |
| “Network blocked” when the AI uploads | Domain not in the platform's allowed list; use the editor-pick fallback |
| Editor link says invalid or not found | Free instance restarted; ask the AI for a new link |
| Error about `paper`, `box` or `polygon` | The AI wrote the manifest in the wrong shape; the error tells it what to fix, ask it to retry |
| Build runs out of memory on Render free | 512 MB is tight for the cut-out model; use a larger instance |
