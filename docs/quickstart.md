# Quick start for every AI platform

You need one thing first: a running HooImgEdit service with a public **https** address. Everything below uses `https://YOUR-ADDRESS`.

## Step 0 — get an address

**Render (free, 5 minutes).** Press *Deploy to Render* in the [README](../README.md), sign in with GitHub, apply the blueprint, wait for the Docker build. Open `https://YOUR-ADDRESS/healthz`; it must answer `{"ok": true}`. The first request after a nap takes 30–60 s.
Free instances sleep after 15 minutes and lose their disk on restart (editor links stop working). For lasting use pick a paid instance with a disk, or any VPS with Docker plus Caddy for HTTPS (`poster.example.com { reverse_proxy localhost:8080 }`).

**Own domain.** In Render: service → Settings → Custom Domains → add `poster.example.com`, create the CNAME record Render shows, wait for verification, then set `HOOIMGEDIT_PUBLIC_URL=https://poster.example.com` and redeploy.

**Protect it.** Set `HOOIMGEDIT_API_KEY` to a long random string. Then use `https://YOUR-ADDRESS/mcp/<key>` wherever a platform only asks for a URL. Keep `HOOIMGEDIT_SECRET` fixed (the blueprint generates one).

## Claude (web, desktop, mobile)

1. Settings → Connectors → **Add custom connector**. URL: `https://YOUR-ADDRESS/mcp` (or `/mcp/<key>`). A warning that the connector is unverified is normal for custom connectors.
2. Optional but recommended: Settings → Capabilities → **Allowed websites** → add `YOUR-ADDRESS` (domain only). This lets Claude's sandbox send the picture straight to the service.
3. New chat → send the poster → *“Use HooImgEdit so I can edit this poster.”*
4. Open the link. If the layers are not built yet, pick the same poster once. Tap text to type.

Note: Claude can show the editor inside the chat on some clients; if you see an empty frame, use *Open in browser*.

## ChatGPT

1. Settings → Apps / Connectors → enable developer mode → add an MCP server: `https://YOUR-ADDRESS/mcp`.
2. Attach the poster in the chat and ask the same sentence. ChatGPT passes attached files to tools that declare a file parameter, and HooImgEdit does (`image`, `openai/fileParams`). Some mobile builds reportedly send only an ID without a download URL; the editor then asks you to pick the file.
3. Not yet tested by the maintainers: please report what you see.

## Gemini

1. On gemini.google.com → Settings → Connected apps → **Add a custom app** → the MCP URL. Google's help page says this is currently English-only and for personal accounts with Keep Activity on; it then also shows in the mobile app.
2. Ask in English: *“Use HooImgEdit so I can edit this poster.”* Gemini cannot hand your picture to the tool, so open the link and pick the poster once.
3. Not yet tested by the maintainers.

## Coding agents (Claude Code, Codex, Cursor, Gemini CLI)

```bash
claude mcp add --transport http hooimgedit https://YOUR-ADDRESS/mcp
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
