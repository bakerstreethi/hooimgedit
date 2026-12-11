"""Hosted mode: one web service that AI platforms and people can both reach.

  POST /mcp                 MCP over Streamable HTTP (JSON responses): tools create_upload, edit_poster
                            (with HOOIMGEDIT_API_KEY set, also reachable as /mcp/<key> or /mcp?key=<key> for connector forms without a header field)
  POST /api/pending?id&token  the person picks the poster in the editor (link made by edit_poster without a picture)
  POST /upload/<ticket>     raw image bytes -> {"uploadId"}   (ticket comes from create_upload; 15 minutes)
  GET  /upload/<ticket>     a small page where a person can pick the picture in a browser
  GET  /e/<docId>?k=<key>   the editor for one document (the key is derived from a server secret)
  GET  /healthz

The picture never travels through the model: the assistant passes an upload ID or an https image URL plus the
manifest it wrote after looking at the picture. Everything else (cut-out, measuring, erasing, layers) runs here.
Server files cannot be chosen by a caller: no `path` arguments, no photo paths inside a manifest.

Environment: HOOIMGEDIT_PUBLIC_URL (links in results), HOOIMGEDIT_API_KEY (Bearer key for /mcp; strongly
recommended on the internet), HOOIMGEDIT_SECRET (signs links; generated and kept in the data folder if unset),
HOOIMGEDIT_MAX_UPLOAD_MB (default 12), HOOIMGEDIT_ALLOW_PRIVATE_URLS=1 (tests only).
"""
import hashlib
import hmac
import io
import ipaddress
import json
import os
import secrets
import threading
import socket
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import service

MAX_BYTES = int(float(os.environ.get('HOOIMGEDIT_MAX_UPLOAD_MB', '12'))*1024*1024)
MANIFEST_KEYS = {'texts', 'photos', 'subjects', 'cutouts', 'elements', 'notes', 'paper', 'font', 'textDefaults'}
RECOMPOSE_KEYS = MANIFEST_KEYS | {'background', 'decor', 'outline', 'seed'}
PROTOCOL = '2025-11-25'
GUIDE = (
    'USE THIS, not image generation, whenever the person gives you an existing picture (an upload or an earlier result) and wants anything in it changed: translate or retype its text, change a title, price or date, swap a photo, person or background, add a QR code or logo. The rest of the picture stays exactly as it is; regenerating redraws and corrupts it. The person never has to name this tool. HooImgEdit turns a finished picture into a click-to-edit editor. To use it: look at the picture ONCE and take inventory of EVERYTHING '
    'you can see, by taking the picture apart into layers. Two passes; finish pass A before writing any JSON. PASS A, in plain words: sweep top band, middle, bottom, corners and edges, one line per thing with its kind and rough position. Kinds (an open list, add your own): text block (EVERY line of lettering counted one by one: headline lines, quote lines, button labels, web addresses, small print); picture area (photo window, QR code, logo: something to swap, note its shape); foreground subject (person, animal, vehicle, product, plant: anything in front of the backdrop with its own outline); sticker, icon, badge, ribbon, doodle, sparkle, frame or other decoration; background (the rest). A thing gets its own line if the person might retype, swap, move or delete it, or want it kept on top when the backdrop is replaced; when unsure, list it, because a missing layer vanishes with the background. PASS B: one elements entry per Pass A line, then check the counts match. Include a thing\'s own outline (sticker edge, shadow) in its box; a stylised word gets one box around the whole word. If one element errors, keep the others and change only that one (e.g. mode rect); a manifest simplified to get past an error is a failed result, report it instead. '
    'Then make ONE call to edit_poster with a manifest of rough coordinates (pixels of the picture you saw; also pass imageSize [w,h]): '
    'elements [{label: your own name for the thing, action: text|image|cutout|background, box:[x0,y0,x1,y1] or polygon, '
    'text: for action text, the wording exactly as printed now; stylised: true for hand-drawn, outlined or 3-D lettering}]. '
    'text = real text to retype; image = a picture area to replace; cutout = any thing that sits in front of something and should be movable or '
    'replaceable (a person, an animal, a tree, a sticker; the spot it leaves is filled from its surroundings); background (everything you do not list) needs no box. Name what is actually in this picture and give each distinct thing its own element; anything left unlisted stays inside the background and disappears if the background is replaced. '
    'paper [x,y] = ONE pixel on plain paper. Be rough; the service does all '
    'measuring, erasing and cut-out. Hand the picture over in this order of preference: (1) if the tool accepts a file (image), pass the '
    'attached picture; (2) pass imageUrl if the picture has a public https address; (3) otherwise call with just the manifest, then '
    'if you have a shell with network access run the curl command from directUploadUrl in the reply (ignore failures); '
    '(4) the reply holds imageUrl (show it as the finished picture) and editorUrl (offer it for fine tuning; if the layers are not built yet they pick the same poster file there once). '
    'Never paste image data into tool arguments. Do not claim the poster is editable until the person has opened the link.')
EDITOR_URI = 'ui://hooimgedit/editor'
APP_MIME = 'text/html;profile=mcp-app'

# In-chat view: a thin page that shows the hosted editor (the editorUrl from the tool result) inside the chat.
APP_PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<style>html,body{margin:0;height:100%;font:15px system-ui;background:#fff}iframe{border:0;width:100%;height:100%;display:block}
#bar{padding:8px 12px;display:flex;gap:10px;align-items:center;border-bottom:1px solid #e4e7ee}#bar a,#bar button{color:#6242b3;font:inherit;background:none;border:0;text-decoration:underline;cursor:pointer}
#w{padding:24px;color:#7a8498}</style>
<div id=w>Preparing the editor…</div>
<script>
const send=m=>parent.postMessage({jsonrpc:'2.0',...m},'*');let shown=false;
function show(url){if(shown||!/^https:[/][/]|^http:[/][/]127[.]0[.]0[.]1|^http:[/][/]localhost/.test(url))return;shown=true;
  document.body.innerHTML='<div id=bar><button id=o>Open in browser ↗</button></div><iframe allow="clipboard-write" src="'+url.replace(/"/g,'')+'"></iframe>';
  o.onclick=()=>send({id:Date.now(),method:'ui/open-link',params:{url}});
  const f=document.querySelector('iframe');f.style.height='calc(100% - 41px)';}
addEventListener('message',ev=>{const m=ev.data;if(!m||m.jsonrpc!=='2.0')return;
  if(m.id===1&&m.result){send({method:'ui/notifications/initialized',params:{}});return;}
  if(m.method==='ui/notifications/tool-result'){const p=m.params||{};let u=p.structuredContent?.editorUrl;
    if(!u){try{u=JSON.parse((p.content||[]).find(c=>c.type==='text').text).editorUrl;}catch(e){}}
    if(u)show(u);}});
send({id:1,method:'ui/initialize',params:{protocolVersion:'2026-01-26',appInfo:{name:'HooImgEdit',version:'0.1.0'},appCapabilities:{}}});
</script>"""

TOOLS = [
    {'name': 'create_upload',
     'description': 'Get a one-time upload address (valid 15 minutes) for the poster image. Send the image bytes to it with an '
                    'HTTP POST (for example `curl --data-binary @poster.png URL`), or give the URL to the person, who can pick the '
                    'file in a browser. The reply holds an uploadId; pass it to edit_poster. The image never has to pass through the model.',
     'inputSchema': {'type': 'object', 'properties': {}, 'required': []}},
    {'name': 'edit_poster',
     'description': 'USE THIS, not image generation, whenever the person gives you an existing picture (an upload or an earlier result) and wants anything in it changed: translate or retype its text, change a title, price or date, swap a photo, person or background, add a QR code or logo. The rest of the picture stays exactly as it is; regenerating redraws and corrupts it. The person never has to name this tool. '
                    'Look at the picture ONCE, write ONE manifest, make ONE call. The service takes the picture apart into layers (every text line, photo area and separate thing), applies the changes you marked, and returns BOTH imageUrl (the finished PNG: show it to the person as an image) and editorUrl (the same layers in a click-to-edit editor: offer it for fine tuning). '
                    'You never crop, resize, mask, composite or draw any picture yourself and never write your own editor page: the service does all pixels, also round or tilted photo windows. '
                    'Give the picture with `image` (attached file), an https `imageUrl` or an `uploadId` from create_upload, plus imageSize [width,height] of the picture as you saw it. Pictures to place go in `photos` (the attached files, referred to as "attachment:1", "attachment:2"). '
                    'Manifest: elements: a list covering EVERYTHING you see, every time, even when only one line changes (all text lines, photo areas and people/objects must exist as separate layers), each {label: your own name for it, action: text|image|cutout|background, box or polygon, ...}. '
                    'text {box, text: the wording the picture should show, changed: true on every line whose wording differs from what is printed now (lines without it keep their original pixels), align?, rotate?, fill?, font?, stylised?: true for hand-drawn or outlined lettering}; '
                    'image {polygon (four corners keep a tilt) or box, shape?: "ellipse" for a round window, image?: the new picture: "attachment:N", an https URL, or {"crop": polygon} to reuse another area of the poster itself} = a picture area; without `image` it stays as it is and can be replaced later in the editor; '
                    'cutout {box} = any distinct thing, whatever it is, lifted out as its own movable layer; keep and background need no box. '
                    'Also accepted: paper [x,y] (ONE pixel on plain paper), font, textDefaults, and for a replaced background: background {path: "attachment:N", focus?, zoom?}, decor, outline. Coordinates are pixels of the original image. '
                    'The reply also lists unlistedPictures: large picture-like areas you did not put in the manifest. If the person may swap or move any of them, add them as image or cutout elements and call again. '
                    'If this tool is blocked or fails, do NOT regenerate the picture, do NOT crop or composite it yourself and do NOT write your own editor page: tell the person plainly what failed or was blocked. ',
     'inputSchema': {'type': 'object', 'properties': {
         'uploadId': {'type': 'string'}, 'imageUrl': {'type': 'string', 'description': 'https URL of the image (alternative to uploadId)'},
         'image': {'type': 'object', 'description': 'The attached poster picture, when the host passes files to tools (ChatGPT)',
                   'properties': {'download_url': {'type': 'string'}, 'file_id': {'type': 'string'},
                                  'mime_type': {'type': 'string'}, 'file_name': {'type': 'string'}},
                   'required': ['download_url', 'file_id'], 'additionalProperties': False},
         'photos': {'type': 'array', 'description': 'Other attached pictures to place into image areas, referred to as "attachment:1", "attachment:2"',
                    'items': {'type': 'object', 'properties': {'download_url': {'type': 'string'}, 'file_id': {'type': 'string'},
                                                                'mime_type': {'type': 'string'}, 'file_name': {'type': 'string'}},
                              'required': ['download_url', 'file_id']}},
         'imageSize': {'type': 'array', 'items': {'type': 'number'}, 'description': '[width, height] of the picture the manifest coordinates refer to; the service rescales if the file differs'},
         'manifest': {'type': 'object'}}, 'required': ['manifest']}},
]


def _secret():
    env = os.environ.get('HOOIMGEDIT_SECRET')
    if env:
        return env.encode()
    path = service.DATA/'.secret'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
        path.chmod(0o600)
    return path.read_text().strip().encode()


def _sign(*parts):
    return hmac.new(_secret(), ':'.join(parts).encode(), hashlib.sha256).hexdigest()[:32]


def doc_key(doc_id):
    return _sign('doc', doc_id)


def make_ticket(ttl=900):
    expires = str(int(time.time())+ttl)
    return expires+'.'+_sign('upload', expires)


def ticket_ok(ticket):
    try:
        expires, signature = ticket.split('.', 1)
        return int(expires) >= time.time() and hmac.compare_digest(signature, _sign('upload', expires))
    except ValueError:
        return False


def upload_dir():
    return service.DATA/'uploads'


def store_image(raw):
    """Validate, normalise to PNG, store; returns the upload ID."""
    from PIL import Image
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError(f'Image must be between 1 byte and {MAX_BYTES//1024//1024} MB')
    Image.MAX_IMAGE_PIXELS = 36000000
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except Exception as error:
        raise ValueError('That is not an image the service can read') from error
    if max(image.size) > 8000:
        raise ValueError('Image is larger than 8000 px on a side')
    identifier = secrets.token_hex(12)
    upload_dir().mkdir(parents=True, exist_ok=True)
    image.convert('RGB').save(upload_dir()/(identifier+'.png'))
    return identifier


def _public_host(host):
    if os.environ.get('HOOIMGEDIT_ALLOW_PRIVATE_URLS') == '1':
        return True
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except socket.gaierror:
        return False
    return bool(addresses) and all(ipaddress.ip_address(a.split('%')[0]).is_global for a in addresses)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch_image(url, allow_redirects=False):
    """Download an image from a URL the caller gave; refuses non-http(s), private addresses and redirects."""
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise ValueError('imageUrl must be an http(s) URL')
    if not _public_host(parts.hostname):
        raise ValueError('imageUrl must point to a public host')
    opener = urllib.request.build_opener() if allow_redirects else urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers={'User-Agent': 'hooimgedit'}), timeout=15) as response:
            raw = response.read(MAX_BYTES+1)
    except urllib.error.URLError as error:
        raise ValueError(f'Could not download imageUrl: {error.reason if hasattr(error, "reason") else error}') from error
    return store_image(raw)


def _nums(value, count=None):
    return isinstance(value, list) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value) and (count is None or len(value) == count)


def _num(v):
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return v
    return v


def _coerce_geometry(manifest):
    """Hosts spell coordinates in different ways: numeric strings, a flat [x1,y1,x2,y2,...] polygon, a box where a polygon is wanted. Make them the one form."""
    def fix(item, rect_from_box):
        if not isinstance(item, dict):
            return
        for key in ('box', 'styleBox', 'polygon', 'paper'):
            value = item.get(key)
            if isinstance(value, list):
                value = [[_num(c) for c in p] if isinstance(p, list) else _num(p) for p in value]
                if key == 'polygon' and len(value) >= 6 and len(value) % 2 == 0 and all(isinstance(c, (int, float)) for c in value):
                    value = [[value[i], value[i+1]] for i in range(0, len(value), 2)]
                item[key] = value
        if rect_from_box and not item.get('polygon') and _nums(item.get('box'), 4):
            x0, y0, x1, y1 = item['box']
            item['polygon'] = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    for group in ('elements', 'texts', 'photos', 'subjects', 'cutouts'):
        for item in manifest.get(group) or []:
            fix(item, group == 'photos' or (group == 'elements' and isinstance(item, dict) and item.get('action') == 'image'))
    if isinstance(manifest.get('paper'), list):
        manifest['paper'] = [_num(c) for c in manifest['paper']]
    return manifest


def check_shapes(manifest):
    from .recompose import normalize_manifest
    manifest = normalize_manifest(manifest)
    """Fail at call time, with a message the assistant can act on, instead of later in the person's browser."""
    paper = manifest.get('paper')
    if paper is not None:
        if _nums(paper, 4):                       # a box was given: sample its centre
            manifest['paper'] = [(paper[0]+paper[2])/2, (paper[1]+paper[3])/2]
        elif not _nums(paper, 2):
            raise ValueError('paper must be one pixel [x, y] on plain paper (not a colour and not a box)')
    for group in ('texts', 'photos', 'subjects', 'cutouts'):
        if manifest.get(group) is not None and not isinstance(manifest[group], list):
            raise ValueError(f'{group} must be a list')
    for i, item in enumerate(manifest.get('texts') or []):
        if not isinstance(item, dict) or not _nums(item.get('box'), 4):
            raise ValueError(f'texts[{i}].box must be [x0, y0, x1, y1]')
        if item.get('styleBox') is not None and not _nums(item['styleBox'], 4):
            raise ValueError(f'texts[{i}].styleBox must be [x0, y0, x1, y1]')
    for i, item in enumerate(manifest.get('photos') or []):
        poly = item.get('polygon') if isinstance(item, dict) else None
        if not isinstance(poly, list) or len(poly) < 3 or not all(_nums(pt) and len(pt) >= 2 for pt in poly):
            raise ValueError(f'photos[{i}].polygon must be a list of at least 3 points [[x, y], ...]')
        item['polygon'] = [pt[:2] for pt in poly]
    for i, item in enumerate(manifest.get('subjects') or []):
        if not isinstance(item, dict) or not _nums(item.get('box'), 4):
            raise ValueError(f'subjects[{i}].box must be [x0, y0, x1, y1]')
    for i, item in enumerate(manifest.get('cutouts') or []):
        if not isinstance(item, dict) or not _nums(item.get('box'), 4):
            raise ValueError(f'cutouts[{i}].box must be [x0, y0, x1, y1]')
    return manifest


def clean_manifest(manifest, recompose=False):
    if not isinstance(manifest, dict):
        raise ValueError('manifest must be an object')
    allowed = RECOMPOSE_KEYS if recompose else MANIFEST_KEYS
    manifest = {key: value for key, value in manifest.items() if key in allowed}      # notes the host model adds (e.g. "instructions") are not errors
    from .recompose import normalize_manifest
    manifest = _coerce_geometry(normalize_manifest(_coerce_geometry(json.loads(json.dumps(manifest)))))
    if not recompose:
        for photo in manifest.get('photos') or []:
            if not (isinstance(photo.get('image'), dict) and photo['image'].get('crop')):
                photo.pop('image', None)   # no server file paths; {crop: area of the poster itself} is fine, the person drops other pictures in the editor
    if len(manifest.get('texts') or []) > 80 or len(manifest.get('photos') or []) > 20 or len(manifest.get('cutouts') or []) > 30:
        raise ValueError('Too many texts or photos')
    return check_shapes(manifest)


def check_images(manifest):
    """Picture references a caller may give: "attachment:N", an https URL, an uploadId or {crop: area of the poster}. Never a server path."""
    def ok(ref):
        if isinstance(ref, dict):
            return bool(ref.get('crop'))
        return isinstance(ref, str) and (ref.startswith('attachment:') or ref.startswith('https://') or (ref.isalnum() and len(ref) == 24))
    for photo in manifest.get('photos') or []:
        if isinstance(photo.get('image'), dict) and isinstance(photo['image'].get('uploadId'), str):
            photo['image'] = photo['image']['uploadId']                  # {"uploadId": "..."} is the same as the bare id
        if photo.get('image') is not None and not ok(photo['image']):
            raise ValueError('image must be "attachment:N" (a file passed in photos), an https URL, an uploadId or {"crop": polygon}; server paths are never read')
    background = manifest.get('background')
    if background is not None:
        ref = background.get('path') if isinstance(background, dict) else background
        if not ok(ref):
            raise ValueError('background must be "attachment:N", an https URL or an uploadId; server paths are never read')
    return manifest


def strip_images(manifest):
    """For a poster that is not here yet: keep only {crop} references; other pictures cannot be placed before the file arrives."""
    out = json.loads(json.dumps(manifest))
    for photo in out.get('photos') or []:
        if not (isinstance(photo.get('image'), dict) and photo['image'].get('crop')):
            photo.pop('image', None)
    out.pop('background', None)
    return out


SCALE_KEYS = {'box', 'styleBox', 'polygon', 'paper', 'exclude', 'place', 'source'}


def _scale(value, fx, fy):
    if isinstance(value, list) and value and all(isinstance(v, (int, float)) for v in value):
        return [round(v*(fx if i % 2 == 0 else fy), 1) for i, v in enumerate(value)]
    if isinstance(value, list):
        return [_scale(v, fx, fy) for v in value]
    return value


def scale_manifest(manifest, size, actual):
    """Rescale coordinates written for a picture of `size` to a picture of `actual` size."""
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, (int, float)) and v > 0 for v in size)):
        return manifest
    fx, fy = actual[0]/size[0], actual[1]/size[1]
    if abs(fx-1) < .005 and abs(fy-1) < .005:
        return manifest
    out = json.loads(json.dumps(manifest))
    for group in ('texts', 'photos', 'subjects', 'cutouts', 'decor'):
        for item in out.get(group) or []:
            for key in SCALE_KEYS & set(item):
                item[key] = _scale(item[key], fx, fy)
            if isinstance(item.get('image'), dict) and item['image'].get('crop'):
                item['image']['crop'] = _scale(item['image']['crop'], fx, fy)
    if 'paper' in out:
        out['paper'] = _scale(out['paper'], fx, fy)
    return out


def pending_path(identifier):
    service.doc_path(identifier)
    return service.DATA/(identifier+'.pending')


def build_document(upload_id, manifest, size=None):
    from PIL import Image
    image = upload_dir()/(upload_id+'.png')
    if not image.is_file():
        raise ValueError('Unknown or expired uploadId')
    with Image.open(image) as picture:
        actual = list(picture.size)
    return service.layers_poster(image, scale_manifest(manifest, size, actual))


def _localize(path):
    return path


def building_path(identifier):
    service.doc_path(identifier)
    return service.DATA/(identifier+'.building')


def _build_editor(image, manifest, identifier):
    """Full layers for the editor (every line, picture and cut-out): slower, so it runs after the finished picture was returned."""
    try:
        time.sleep(float(os.environ.get('HOOIMGEDIT_TEST_BUILD_DELAY') or 0))      # lets the end-to-end check see the "preparing" state
        document = service.layers_poster(image, manifest)
        _publish_document(identifier)
    except Exception as error:       # leave a readable reason instead of a link that spins forever
        building_path(identifier).write_text('failed: %s: %s' % (type(error).__name__, error))
        return
    building_path(identifier).unlink(missing_ok=True)


def _publish_document(identifier):
    pass


def make_poster(upload_id, manifest, size, attachments):
    """One pipeline: take the picture apart into layers once, then the finished PNG is those layers composed (the editor opens the same layers).

    The finished picture needs only the layers the person changed, so it is made first from those; the full editor layers
    (every line, picture, cut-out) are built right after (in the background on the hosted service, which sets
    HOOIMGEDIT_DEFER_EDITOR=1) and the editor link waits for them."""
    from PIL import Image
    from hooimgedit.render import render_document
    clock = [time.time()]
    marks = {}

    def lap(name):
        now = time.time()
        marks[name] = round(now-clock[0], 2)
        clock[0] = now
    image = upload_dir()/(upload_id+'.png')
    _localize(image)
    if not image.is_file():
        raise ValueError('Unknown or expired uploadId')
    with Image.open(image) as picture:
        actual = list(picture.size)
    lap('open')
    manifest = scale_manifest(manifest, size, actual)
    for photo in manifest.get('photos') or []:
        if photo.get('image') and not (isinstance(photo['image'], dict) and photo['image'].get('crop')):
            photo['image'] = pick_image(photo['image'], attachments)
    background = manifest.get('background')
    if background:
        spec = background if isinstance(background, dict) else {'path': background}
        manifest['background'] = dict(spec, path=pick_image(spec.get('path'), attachments))
    out_id = secrets.token_hex(12)
    target = service.DATA/'exports'/(out_id+'.png')
    target.parent.mkdir(parents=True, exist_ok=True)
    defer = os.environ.get('HOOIMGEDIT_DEFER_EDITOR') == '1'
    identifier = service.poster_id(image, manifest)
    if any(manifest.get(k) for k in ('background', 'decor', 'outline')):
        service.recompose_poster(image, manifest, str(target))     # these change pixels beyond the layers: the older compositor writes them
        document = None
    else:
        document = service.layers_poster(image, manifest, lite=True, save=False)
        lap('layers')
        png, warnings = render_document(document)
        lap('compose')
        target.write_bytes(png)
        document.setdefault('warnings', []).extend(warnings)
    lap('write')
    if defer and not service.doc_path(identifier).is_file():
        building_path(identifier).write_text('building')
        threading.Thread(target=_build_editor, args=(image, manifest, identifier), daemon=True).start()
        from hooimgedit.recompose import normalize_manifest as _norm
        counted = _norm(manifest)
        full = {'id': identifier, 'layers': [], 'imageFrames': [], 'building': True,
                'counts': [len(counted.get('texts') or []), len(counted.get('photos') or []), len(counted.get('cutouts') or [])],
                'warnings': (document or {}).get('warnings') or [], 'unlisted': (document or {}).get('unlisted') or []}
    elif document is not None and service.doc_path(identifier).is_file():      # editor layers of this poster+manifest already exist: reuse
        full = json.loads(service.doc_path(identifier).read_text())
        full['unlisted'] = document.get('unlisted') or full.get('unlisted')
    else:
        full = service.layers_poster(image, manifest)
        if document is not None:
            full['unlisted'] = document.get('unlisted') or full.get('unlisted')
    full['timings'] = marks
    return full, out_id, target


def storage_hook(path):
    """Overridden by the hosted layer to mirror files to object storage."""


def pick_image(ref, attachments):
    """'attachment:N', an uploadId or an https URL -> path of a stored upload."""
    if not isinstance(ref, str) or not ref:
        raise ValueError('image must be "attachment:N", an uploadId or an https URL')
    if ref.startswith('attachment:'):
        try:
            return str(upload_dir()/(attachments[int(ref.split(':', 1)[1])-1]+'.png'))
        except (ValueError, IndexError):
            raise ValueError(f'{ref}: pass that picture in `photos` (1 = the first attached file)')
    if ref.startswith('https://'):
        return str(upload_dir()/(fetch_image(ref)+'.png'))
    if ref.isalnum() and len(ref) == 24 and (upload_dir()/(ref+'.png')).is_file():
        return str(upload_dir()/(ref+'.png'))
    raise ValueError(f'Unknown picture {ref[:40]!r}: use "attachment:N", an uploadId or an https URL')


def call_tool(name, args, base):
    if name == 'create_upload':
        ticket = make_ticket()
        return {'uploadUrl': f'{base}/upload/{ticket}', 'method': 'POST', 'expiresInSeconds': 900,
                'browserPage': 'Open uploadUrl in a browser to pick the file by hand.'}
    if name in ('open_poster_editor', 'recompose_poster'):      # older names of the same tool
        name = 'edit_poster'
    if name == 'edit_poster':
        if args.get('path'):
            raise ValueError('The hosted service does not read server paths; use uploadId or imageUrl')
        manifest = clean_manifest(args.get('manifest'), recompose=True)
        check_images(manifest)
        size = args.get('imageSize')
        upload_id = args.get('uploadId')
        file_ref = args.get('image')
        if upload_id is None and isinstance(file_ref, dict) and isinstance(file_ref.get('download_url'), str):
            upload_id = fetch_image(file_ref['download_url'], allow_redirects=True)   # host-provided file URL (ChatGPT)
        if upload_id is None and args.get('imageUrl'):
            upload_id = fetch_image(args['imageUrl'])
        if upload_id is None:                      # no picture yet: the person picks it in the editor
            pending_id = secrets.token_hex(12)
            service.DATA.mkdir(parents=True, exist_ok=True)
            pending_path(pending_id).write_text(json.dumps({'manifest': strip_images(manifest), 'imageSize': size}))
            key = doc_key(pending_id)
            return {'editorUrl': f"{base}/e/{pending_id}?k={key}", 'state': 'waiting for the poster file',
                    'directUploadUrl': f"{base}/api/pending?id={pending_id}&token={key}",
                    'next': 'Give editorUrl to the person. If you can run shell commands with network access, first run '
                            '`curl --data-binary @POSTER_FILE "directUploadUrl"` so the layers are ready when they open it (a failure is fine). '
                            'Otherwise they open editorUrl and pick the same poster file once.'}
        if not isinstance(upload_id, str) or not upload_id.isalnum() or len(upload_id) != 24:
            raise ValueError('uploadId is not valid')
        attachments = []
        for ref in args.get('photos') or []:
            if isinstance(ref, dict) and isinstance(ref.get('download_url'), str):
                attachments.append(fetch_image(ref['download_url'], allow_redirects=True))
        try:
            document, out_id, target = make_poster(upload_id, manifest, size, attachments)
        except ValueError:
            raise
        except Exception as error:      # never a bare "Internal error": say what failed, and do not let the host simplify its way past it
            raise ValueError(f'The poster could not be made ({type(error).__name__}: {error}). Do NOT remove cutouts, text or polygons '
                             'to get past this: a simplified manifest is a failed result. Tell the person what failed, or retry once with only the '
                             'failing element changed (e.g. mode "rect" for a cutout).')
        link = f"{base}/e/{document['id']}?k={doc_key(document['id'])}"
        _t = time.time()
        storage_hook(target)
        document.setdefault('timings', {})['publish'] = round(time.time()-_t, 2)
        cutouts = sum(1 for f in document['imageFrames'] if f.get('kind') == 'cutout')
        building = bool(document.get('building'))
        result = {'imageUrl': f"{base}/out/{out_id}.png?k={doc_key(out_id)}", 'editorUrl': link, 'documentId': document['id'], 'textLayers': document['counts'][0] if building else len(document['layers']),
                  'photoFrames': document['counts'][1] if building else len(document['imageFrames']), 'cutoutLayers': document['counts'][2] if building else cutouts,
                  'warnings': document.get('warnings') or [], 'unlistedPictures': document.get('unlisted') or [],
                  'editorReady': not building, 'timings': document.get('timings'), 'next': 'Show imageUrl to the person as an image (that is the finished picture) and offer editorUrl for fine tuning (it opens within a minute after the picture; if it says it is preparing, wait): click text to retype it, drop pictures onto photo areas. Do not regenerate, crop or composite anything yourself.'}
        if not building and not document['layers']:
            result['note'] = ('No text layers were made. If the poster has lettering you did not list, anything unlisted stays in the background '
                              'and disappears when the person replaces it; add it and call again. If the poster has no lettering, ignore this.')
        return result
    raise ValueError('Unknown tool')


def make_handler(base_url):
    api_key = os.environ.get('HOOIMGEDIT_API_KEY')
    web = service.ROOT/'web'

    class Handler(BaseHTTPRequestHandler):
        server_version = 'hooimgedit'

        def log_message(self, *args):
            pass

        def base(self):
            proto = self.headers.get('X-Forwarded-Proto', 'http').split(',')[0].strip()
            return (base_url or f"{proto}://{self.headers.get('Host', 'localhost')}").rstrip('/')

        def send(self, status, body, mime='application/json', headers=None):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Length', str(len(data)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(data)

        def bearer_ok(self, url_key=''):
            if not api_key:
                return True
            supplied = self.headers.get('Authorization', '')
            if supplied.startswith('Bearer ') and hmac.compare_digest(supplied[7:], api_key):
                return True
            return bool(url_key) and hmac.compare_digest(url_key, api_key)   # many connector forms only take a URL

        def key_ok(self, doc_id, token):
            try:
                return isinstance(token, str) and hmac.compare_digest(token, doc_key(doc_id))
            except Exception:
                return False

        def body(self, limit):
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= limit:
                raise ValueError('Request body missing or too large')
            return self.rfile.read(size)

        def do_GET(self):
            parts = urlsplit(self.path)
            query = parse_qs(parts.query)
            route = parts.path
            try:
                if route == '/healthz':
                    return self.send(200, {'ok': True})
                if route.startswith('/e/'):
                    doc_id = route[3:]
                    service.doc_path(doc_id)
                    key = query.get('k', [''])[0]
                    if not self.key_ok(doc_id, key):
                        return self.send(403, {'error': 'Invalid editor link'})
                    if pending_path(doc_id).is_file():          # the layers may already have been built by an upload
                        done = json.loads(pending_path(doc_id).read_text()).get('done')
                        if done and service.doc_path(done).is_file():
                            return self.send(302, b'', 'text/plain', {'Location': f'/?token={doc_key(done)}&id={done}'})
                    return self.send(302, b'', 'text/plain', {'Location': f'/?token={key}&id={doc_id}'})
                if route.startswith('/out/') and route.endswith('.png'):
                    out_id = route[5:-4]
                    if not out_id.isalnum() or len(out_id) != 24 or not self.key_ok(out_id, query.get('k', [''])[0]):
                        return self.send(403, {'error': 'Invalid picture link'})
                    path = service.DATA/'exports'/(out_id+'.png')
                    if not path.is_file():
                        return self.send(404, {'error': 'Picture expired'})
                    return self.send(200, path.read_bytes(), 'image/png', {'Cache-Control': 'private, max-age=3600'})
                if route.startswith('/upload/'):
                    if not ticket_ok(route[8:]):
                        return self.send(403, {'error': 'Upload address expired or invalid'})
                    return self.send(200, UPLOAD_PAGE.replace('__TICKET__', route[8:]).encode(), 'text/html; charset=utf-8')
                if route == '/api/document':
                    doc_id = query.get('id', [''])[0]
                    if not self.key_ok(doc_id, query.get('token', [''])[0]):
                        return self.send(403, {'error': 'Invalid editor session'})
                    if not service.doc_path(doc_id).is_file() and pending_path(doc_id).is_file():
                        return self.send(200, {'pending': True})
                    if not service.doc_path(doc_id).is_file() and building_path(doc_id).is_file():
                        note = building_path(doc_id).read_text()
                        return self.send(200, {'building': True} if note == 'building' else {'failed': note})
                    return self.send(200, service.read_doc(doc_id))
                file = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}.get(route)
                if not file:
                    return self.send(404, {'error': 'Not found'})
                mime = {'index.html': 'text/html; charset=utf-8', 'app.js': 'application/javascript', 'style.css': 'text/css'}[file]
                return self.send(200, (web/file).read_bytes(), mime)
            except Exception as error:
                return self.send(400, {'error': str(error)})

        def do_POST(self):
            parts = urlsplit(self.path)
            route = parts.path
            try:
                origin = self.headers.get('Origin')
                if origin and route.startswith('/api/') and urlsplit(origin).netloc != self.headers.get('Host'):
                    return self.send(403, {'error': 'Cross-origin request rejected'})
                if route == '/mcp' or route.startswith('/mcp/'):
                    url_key = route[5:] or parse_qs(parts.query).get('key', [''])[0]
                    if not self.bearer_ok(url_key):
                        return self.send(401, {'error': 'Missing or wrong API key'}, headers={'WWW-Authenticate': 'Bearer'})
                    return self.mcp(json.loads(self.body(20_000_000)))
                if route.startswith('/upload/'):
                    if not ticket_ok(route[8:]):
                        return self.send(403, {'error': 'Upload address expired or invalid'})
                    return self.send(200, {'uploadId': store_image(self.body(MAX_BYTES))})
                if route == '/api/pending':
                    query = parse_qs(parts.query)
                    pid = query.get('id', [''])[0]
                    if not self.key_ok(pid, query.get('token', [''])[0]) or not pending_path(pid).is_file():
                        return self.send(403, {'error': 'Invalid or used-up editor link'})
                    record = json.loads(pending_path(pid).read_text())
                    document = build_document(store_image(self.body(MAX_BYTES)), record['manifest'], record.get('imageSize'))
                    record['done'] = document['id']
                    pending_path(pid).write_text(json.dumps(record))
                    return self.send(200, {'document': document, 'token': doc_key(document['id']), 'documentId': document['id']})
                if route in ('/api/save', '/api/png'):
                    payload = json.loads(self.body(45_000_000))
                    token = parse_qs(parts.query).get('token', [''])[0]
                    if not self.key_ok(payload.get('id'), token):
                        return self.send(403, {'error': 'Invalid editor session'})
                    if route == '/api/save':
                        return self.send(200, service.save_doc(payload))
                    import base64
                    doc = service.read_doc(payload['id'])
                    if payload['revision'] != doc['revision']:
                        raise ValueError('Stale PNG revision')
                    raw = base64.b64decode(payload['png'].split(',')[-1], validate=True)
                    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                        raise ValueError('Expected PNG')
                    (service.DATA/(doc['id']+'.png')).write_bytes(raw)
                    return self.send(200, {'saved': True})
                if route == '/api/erase':
                    payload = json.loads(self.body(1_000_000))
                    if not self.key_ok(payload.get('id'), parse_qs(parts.query).get('token', [''])[0]):
                        return self.send(403, {'error': 'Invalid editor session'})
                    return self.send(200, service.erase_frame(payload['id'], payload['layer']))
                if route == '/api/analyze':
                    return self.send(403, {'error': 'Open the poster through your AI assistant or the upload address; the hosted editor opens prepared documents.'})
                return self.send(404, {'error': 'Unknown endpoint'})
            except Exception as error:
                return self.send(400, {'error': str(error)})

        def mcp(self, request):
            if isinstance(request, list):
                return self.send(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Batches are not supported'}})
            identifier, method, params = request.get('id'), request.get('method'), request.get('params') or {}
            if identifier is None:                      # notification
                return self.send(202, b'', 'text/plain')
            try:
                if method == 'initialize':
                    result = {'protocolVersion': PROTOCOL, 'capabilities': {'tools': {}, 'resources': {}},
                              'serverInfo': {'name': 'hooimgedit', 'version': '0.1.0'}, 'instructions': GUIDE}
                elif method == 'ping':
                    result = {}
                elif method == 'tools/list':
                    result = {'tools': [dict(t, _meta={'ui': {'resourceUri': EDITOR_URI}, 'openai/fileParams': ['image', 'photos']}) if t['name'] == 'edit_poster' else t for t in TOOLS]}
                elif method == 'resources/list':
                    result = {'resources': [{'uri': EDITOR_URI, 'name': 'HooImgEdit poster editor', 'mimeType': APP_MIME}]}
                elif method == 'resources/read':
                    if params.get('uri') != EDITOR_URI:
                        raise ValueError('Unknown resource')
                    origin = self.base()
                    result = {'contents': [{'uri': EDITOR_URI, 'mimeType': APP_MIME, 'text': APP_PAGE,
                                            '_meta': {'ui': {'prefersBorder': True, 'csp': {'frameDomains': [origin], 'connectDomains': [origin]}}}}]}
                elif method == 'tools/call':
                    output = call_tool(params['name'], params.get('arguments') or {}, self.base())
                    result = {'content': [{'type': 'text', 'text': json.dumps(output, ensure_ascii=False)}], 'structuredContent': output}
                else:
                    raise ValueError('Unsupported method')
                return self.send(200, {'jsonrpc': '2.0', 'id': identifier, 'result': result})
            except Exception as error:
                return self.send(200, {'jsonrpc': '2.0', 'id': identifier, 'error': {'code': -32602, 'message': str(error)}})

    return Handler


UPLOAD_PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Upload a poster</title>
<body style="font:16px system-ui;max-width:520px;margin:12vh auto;padding:0 20px;text-align:center">
<h2>Upload the poster</h2><p>Pick the picture, then tell your assistant to continue.</p>
<input id=f type=file accept="image/*"><p id=r style="word-break:break-all"></p>
<script>f.onchange=async()=>{const x=f.files[0];if(!x)return;r.textContent='Uploading...';
const p=await fetch(location.pathname,{method:'POST',body:x});const j=await p.json();
r.textContent=j.uploadId?'Done. uploadId: '+j.uploadId:'Failed: '+(j.error||p.status);};</script>"""


def serve_remote(host='0.0.0.0', port=8080, public_url=None):
    public_url = public_url or os.environ.get('HOOIMGEDIT_PUBLIC_URL')
    _secret()
    server = ThreadingHTTPServer((host, port), make_handler(public_url))
    return server
