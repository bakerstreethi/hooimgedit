<p align="center"><img src="docs/banner.svg" alt="HooImgEdit — Edit the image. Keep the design." width="100%"></p>

<p align="center">
  <img alt="License" src="https://img.shields.io/badge/license-AGPL--3.0-7950d1">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-4b2fa0">
  <img alt="MCP" src="https://img.shields.io/badge/MCP-remote%20server-172135">
  <img alt="Status" src="https://img.shields.io/badge/status-experimental-e0a800">
</p>

<p align="center"><b>English</b> · <a href="README.zh-CN.md">中文</a> · <a href="docs/quickstart.md">Quick start for every AI platform</a> · <a href="docs/prompts.md">Copy-paste prompts</a> · <a href="docs/guide.md">Reference</a></p>

---

AI image models make gorgeous posters, but the words are baked into the pixels. Fix one typo and you regenerate the whole picture, and the design drifts.

**HooImgEdit turns a finished poster into an editor.** Text becomes click-to-type. Photos become areas you can swap. Your AI looks at the poster once; everything else is ordinary code on a server you control, so editing costs no further AI tokens.

![How it works](docs/flow.svg)

## Two ways to use it

**A. Install as a skill (picture never leaves the chat).** The skill runs in your AI's own sandbox, so the poster you attached is already there. The result is a single editor page that opens inside the chat.

- **Claude Code:** `/plugin marketplace add bakerstreethi/hooimgedit` then `/plugin install hooimgedit@hooimgedit`
- **Claude Code, Codex, Cursor and others:** `npx add-skill bakerstreethi/hooimgedit`
- **Claude.ai (web, mobile):** Settings → Capabilities → Skills → upload [`dist/hooimgedit-skill.zip`](dist/hooimgedit-skill.zip)
- **Any agent:** paste the repo address and say *“install the skill in skills/hooimgedit from this repo”*

**B. Connect the online service (MCP).** See below; best when the platform can pass the picture itself or you want a shareable editor link.

## Use it in three minutes (online service)

No install, no server. HooImgEdit is an online service your AI connects to.

1. **Add the connector** in your AI: the address is `https://hooimgedit.onrender.com/mcp` (per-platform steps below).
2. **Send a poster and say** *“Use HooImgEdit so I can edit this poster.”*
3. **Open the link it returns**, tap a line of text, type. Tap a photo area to swap the picture.

> **Preview service.** The address above is a free preview: it may take up to a minute to wake up, files are not kept after a restart, and it is not yet protected by accounts or quotas. Do not send anything confidential. Paid plans and a stable address are planned.

<details>
<summary><b>Run your own copy</b> (optional: for privacy-sensitive use or development)</summary>

The code is open (AGPL-3.0), so you can host it yourself.
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/bakerstreethi/hooimgedit)
Or run the Docker image anywhere: `docker build -t hooimgedit . && docker run -p 8080:8080 -v hoo:/data hooimgedit`.
Set `HOOIMGEDIT_API_KEY` and use `https://YOUR-ADDRESS/mcp/<key>` as the connector URL when a platform only accepts a URL. Details: [docs/quickstart.md](docs/quickstart.md), [docs/hosted.md](docs/hosted.md).
</details>

## Connect your AI platform

| Platform | Where to add it | How the picture reaches the editor | Our test status |
|---|---|---|---|
| **Claude** (web, desktop, mobile) | Settings → Connectors → *Add custom connector* → `https://hooimgedit.onrender.com/mcp` | Claude uploads from its sandbox if you add `hooimgedit.onrender.com` under Settings → Capabilities → *Allowed websites*; otherwise you pick the same file once in the editor | Connector loads, tools run, editor opens in the browser. Direct upload from the sandbox is being verified |
| **ChatGPT** | Settings → Apps/Connectors → developer mode → add an MCP server URL | The attached picture is passed as a file parameter (`openai/fileParams`). Reports say the mobile app may send an incomplete reference; the editor-pick fallback then applies | Implemented from OpenAI's documentation, **not yet tested by us** |
| **Gemini** | Settings → Connected apps → *Add a custom app* with the MCP URL (Google lists it as English-only, personal accounts) | Editor-pick fallback | **Not yet tested by us** |
| **Claude Code, Codex, Cursor, Gemini CLI** | `claude mcp add --transport http hooimgedit https://hooimgedit.onrender.com/mcp` (other clients: same URL in their MCP settings) | The assistant has a shell, so it can `curl` the file straight to the service | Works the same way as the Claude flow; not separately tested |

The server returns a short usage guide at connect time, so platforms without “skills” still know how to call it. If a platform needs more help, paste a prompt from [docs/prompts.md](docs/prompts.md).

## What you can do in the editor

- **Tap text and type.** Original colour, size and position are measured from the pixels; the old wording is erased cleanly behind it.
- **Tap a photo area** to swap the picture, or drop, paste or pick pictures into the tray. Irregular, torn-paper and rounded shapes keep their edge.
- **Replace the whole background** in one tap; text and photo areas stay editable.
- **Move and resize** with round handles, edit size, colour, font and line spacing, then **export a PNG**.
- **Phone-friendly:** one-column layout, bottom tabs, touch handles. English and 中文 interface.
- **Private by design:** documents live on your server; pictures never go through the model.

## What it costs

The assistant sends one short request (coordinates and the current wording), a few hundred to a couple of thousand tokens depending on how much text the poster has, instead of regenerating an image for every change. See the measured comparison in [docs/case-study-menu.md](docs/case-study-menu.md).

## Honest limits

- **Experimental (v0.1).** Not a promise of lossless source recovery. OCR, cut-outs and font matching are approximate; review before publishing.
- **The AI writes the coordinates.** Sloppy boxes give sloppy layers; the manifest is checked for shape, not for accuracy.
- **The preview service sleeps when idle and forgets files on restart.** Editor links and uploads disappear; download your PNG when you are done.
- **No accounts, quotas or OAuth yet.** They come with the paid service; until then treat it as a public demo.
- **In-chat embedding** (MCP Apps) is implemented but is not shown by every client; the link always works.
- A built-in vision model (so that users can upload straight into the editor with no chat platform) is planned, not built.

## Documentation

| | |
|---|---|
| [Quick start for every platform](docs/quickstart.md) | step-by-step connection, setup prompts |
| [Copy-paste prompts](docs/prompts.md) | for chat platforms without skills |
| [Hosted service](docs/hosted.md) | endpoints, environment variables, safety rules |
| [Reference guide](docs/guide.md) | CLI, local editor, stdio MCP, manifest keys |
| [Architecture](docs/architecture.md) | how layers are built |
| [Open-source plan](docs/open-source-strategy.md) | what is open, what stays private, licence options |
| [Skill for AI assistants](skills/hooimgedit/SKILL.md) | the instructions an assistant follows |

## Development

```bash
git clone https://github.com/bakerstreethi/hooimgedit.git && cd hooimgedit
python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[cutout]"
python -m unittest discover tests      # 40+ tests
hooimgedit serve-remote --port 8080    # the hosted service, locally
```

## Licence and ownership

Source code: **AGPL-3.0** (see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md)): free to use, study, modify and self-host; if you offer a modified version as an online service you must publish your changes. Earlier versions were MIT and stay MIT for those who received them. The demonstration posters in `examples/` are generated by this project and dedicated to the public domain. Dependencies keep their own licences. See the [open-source plan](docs/open-source-strategy.md) and [TRADEMARK.md](TRADEMARK.md).
