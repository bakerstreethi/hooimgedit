# Hosted service (online, for AI platforms and SaaS)

`hooimgedit serve-remote` runs one web service. An AI assistant adds it by URL as an MCP server; a person opens
the editor link it returns. The picture never passes through the model.

```bash
export HOOIMGEDIT_API_KEY=choose-a-long-random-string
export HOOIMGEDIT_PUBLIC_URL=https://hoo.example.com     # used in the links the tools return
hooimgedit serve-remote --host 0.0.0.0 --port 8080       # put TLS in front (reverse proxy)
# or: docker build -t hooimgedit . && docker run -p 8080:8080 -v hoo-data:/data -e HOOIMGEDIT_API_KEY -e HOOIMGEDIT_PUBLIC_URL hooimgedit
```

## Get a public test link

1. Deploy: Render dashboard > New > Blueprint > pick this repo (`render.yaml` is included), or any host that runs the Dockerfile
   (Fly.io, Railway, a VPS with `docker run`). Port 8080, health check `/healthz`.
2. `HOOIMGEDIT_PUBLIC_URL` is optional: without it, links use the address the request came in on (https behind a proxy). Keep `HOOIMGEDIT_SECRET` fixed (the blueprint generates one), or editor links stop working after a restart.
   Free Render instances have an ephemeral disk: uploads and saved documents are lost whenever the service sleeps, restarts or redeploys.
3. Check it: open `https://<your-address>/healthz` (should show `{"ok": true}`).
4. Add it to an assistant as a custom MCP connector with URL `https://<your-address>/mcp`. Static Bearer keys are not accepted by
   every platform's connector form (unverified here); for a short connector test leave `HOOIMGEDIT_API_KEY` empty and delete the
   service afterwards. OAuth is not implemented yet.
5. Ask the assistant to make a poster editable: it should call `create_upload`, post the image, then `open_poster_editor`.

## What the assistant does

1. `create_upload` returns a one-time address (15 minutes). The image goes to it as a plain HTTP POST
   (`curl --data-binary @poster.png URL`), or the person opens the address in a browser and picks the file.
   The reply holds an `uploadId`. (An `https` `imageUrl` also works in place of an upload.)
2. The assistant looks at the poster once and writes the manifest (see the skill): text boxes with the current wording,
   photo polygons, stickers/tags to keep.
3. `open_poster_editor` with `uploadId` (or `imageUrl`) and the manifest. The service does the cut-out, measuring, erasing and
   layer building itself and returns `editorUrl`. The result is a few hundred bytes of text.
4. The person opens `editorUrl`: click text to type, drop or paste pictures onto photo areas, Save, Export.

## Endpoints

| | |
|---|---|
| `POST /mcp` | MCP over Streamable HTTP (JSON replies, no streaming); needs `Authorization: Bearer <HOOIMGEDIT_API_KEY>` when set |
| `POST /upload/<ticket>`, `GET /upload/<ticket>` | raw bytes in, `{uploadId}` out; or a file-picker page |
| `GET /e/<docId>?k=<key>` | the editor; the key is an HMAC of the document ID with a server secret |
| `GET /healthz` | liveness |

## Safety rules the service enforces

- No server paths: tools take `uploadId` or `imageUrl` only, and photo paths inside a manifest are dropped.
- `imageUrl`: http(s) only, public addresses only, no redirects, 12 MB limit. (Known gap: DNS is resolved once for the
  check and again for the download; run the service in a network that cannot reach private ranges.)
- Uploads: real images only, 12 MB (`HOOIMGEDIT_MAX_UPLOAD_MB`), 8000 px a side.
- Editor links are unguessable but are bearer links: anyone with the link can edit that document.
- Without `HOOIMGEDIT_API_KEY` anyone who can reach `/mcp` can use it; the server prints a warning.

## Not done yet

- OAuth, per-user accounts, quotas and clean-up of old uploads and documents (a SaaS needs all of these).
- Opening an arbitrary poster from the editor itself; `/api/analyze` is switched off here.
- Rendering the editor inside the chat (MCP Apps) from the hosted service; it returns a link instead.
- The Dockerfile has not been built in CI. Platform file hand-over (ChatGPT file parameters, Gemini) is untested; the upload address is the portable route.
- Integrated vision model that writes the manifest itself (so no assistant is needed).


## Opening a poster without any upload from the assistant

`open_poster_editor` with only `manifest` (and `imageSize`) stores the manifest and returns an editor link. The person opens it,
picks the poster file once (`POST /api/pending`), and the service builds the layers then. This is the default because many
assistant sandboxes cannot reach a third-party host. The editor also works on phones: tap text to type, tap a photo area to
choose a picture, use the round handles to move or resize, and the tabs at the bottom open photos, layers and properties.

## Inside the chat (MCP Apps)

`open_poster_editor` declares a `ui://hooimgedit/editor` view. Hosts that support MCP Apps show the hosted editor inside the
conversation (the view is a thin frame around `editorUrl`; the server declares its own origin as the allowed frame and connect
domain). Hosts that do not will just show the `editorUrl` link. Tested only against a mock host so far, not in real Claude,
ChatGPT or Gemini clients. If a host's sandbox blocks file pickers in nested frames, use "Open in browser".

## Handing the picture over (all routes)

1. `image` — a file object `{download_url, file_id, ...}` (ChatGPT, `_meta["openai/fileParams"]`). Download URLs may redirect; they are fetched with the same size limit.
2. `imageUrl` — any public https image.
3. `uploadId` — from `create_upload` and a POST of the bytes.
4. Nothing — the reply holds `editorUrl` and `directUploadUrl`. A shell with network access can `curl --data-binary @poster.png "<directUploadUrl>"`, after which `editorUrl` opens finished layers; otherwise the person picks the file in the editor.

`initialize` returns an `instructions` text so assistants without skills still know the flow. If `HOOIMGEDIT_API_KEY` is set, `/mcp/<key>` and `/mcp?key=<key>` work as well as the `Authorization: Bearer` header (connector forms often only take a URL).
