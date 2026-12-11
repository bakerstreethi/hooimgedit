"""Loopback editor and newline-delimited stdio MCP, with local durable documents.

No remote services or model credentials. Files are read only when explicitly
supplied to a tool. HTTP clients cannot choose arbitrary filesystem paths.
"""
import argparse
import base64
import difflib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('HOOIMGEDIT_DATA', Path.home()/'.local/share/hooimgedit')).resolve()
LOCK = threading.RLock()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as output:
            json.dump(value, output, ensure_ascii=False)
            temp = Path(output.name)
        temp.replace(path)


def doc_path(identifier):
    if not isinstance(identifier, str) or len(identifier) != 24 or any(c not in '0123456789abcdef' for c in identifier):
        raise ValueError('Invalid document ID')
    return DATA / (identifier+'.json')


def read_doc(identifier):
    return json.loads(doc_path(identifier).read_text())


def analyze_bytes(source):
    if not isinstance(source, str) or len(source) > 16000000:
        raise ValueError('Image exceeds input limit')
    import io
    from PIL import Image
    import cv2, numpy as np
    from .engine.engine_core import png_url
    raw = base64.b64decode(source.split(',')[-1], validate=True)
    if len(raw)>12000000: raise ValueError('Image too large')
    Image.MAX_IMAGE_PIXELS=17000000
    image = Image.open(io.BytesIO(raw))
    if max(image.size)>4096: raise ValueError('Image exceeds 4096 pixels')
    image.load()
    normalized = png_url(cv2.cvtColor(np.array(image.convert('RGB')),cv2.COLOR_RGB2BGR))
    identifier = hashlib.sha256(normalized.encode()).hexdigest()[:24]
    if doc_path(identifier).exists(): return read_doc(identifier)
    # Send the normalized PNG data URL: raw JPEG base64 starts with '/9j/' and would be mistaken for a path.
    request = json.dumps({'imageBase64': normalized, 'mode': 'repair'})
    result = subprocess.run([sys.executable, str(ROOT/'engine/run.py')], input=request,
                            text=True, capture_output=True, timeout=180)
    if result.returncode:
        raise ValueError(json.loads(result.stdout).get('error', 'Recognition failed'))
    document = json.loads(result.stdout)
    identifier = hashlib.sha256(document['source'].encode()).hexdigest()[:24]
    path = doc_path(identifier)
    # Reopening an analyzed source never reruns repair or overwrites user edits.
    if path.exists():
        return read_doc(identifier)
    for layer in document['layers']:
        layer['originalColor'] = layer['color']
    for frame in document.get('imageFrames',[]):
        frame.update(px=frame['x'],py=frame['y'],pw=frame['w'],ph=frame['h'])
    document.update(id=identifier, revision=1, originalPalette=list(dict.fromkeys(l['color'] for l in document['layers'])), updatedAt=time.time())
    write_json(path, document)
    return document


def save_doc(document):
    old = read_doc(document['id'])
    if document.get('revision') != old['revision']:
        raise ValueError('Document changed elsewhere; reopen before saving')
    if len(document.get('layers', [])) > 100 or len(document.get('imageFrames', [])) > 20:
        raise ValueError('Layer budget exceeded')
    # Source and palette are immutable. Edited data stays beside, never replaces them.
    for layer in document['layers']:
        original = next((l for l in old['layers'] if l['id']==layer['id']),None)
        if original:
            for k in ('px','py','pw','ph','patch','originalColor'): layer[k]=original.get(k)
        for k in ('x','y','w','h','fs','weight','lineHeight','letterSpacing'):
            v=layer.get(k,0)
            if not isinstance(v,(int,float)) or not __import__('math').isfinite(v) or abs(v)>20000: raise ValueError('Invalid layer geometry')
        if not isinstance(layer.get('text'),str) or len(layer['text'])>2000: raise ValueError('Invalid text')
    for key in ('source', 'sourceSha256', 'originalPalette', 'automaticOcrCandidates'):
        if key in old:
            document[key] = old[key]
    document.update(revision=old['revision']+1, updatedAt=time.time())
    write_json(doc_path(document['id']), document)
    return document


def summary(doc):
    return {key: doc.get(key) for key in ('id','revision','width','height','status','warnings','originalPalette')} | {
        'layers': [{k:l.get(k) for k in ('id','type','text','x','y','w','h','font','fontFace','fs','weight','color','fitScore')} for l in doc['layers']],
        'imageFrames': [{k:l.get(k) for k in ('id','x','y','w','h','mask','origin')} for l in doc.get('imageFrames',[])]}


TEXT_STYLE_KEYS = {'text','x','y','w','h','fs','font','weight','color','align','lineHeight','letterSpacing','rotation'}


class EditError(ValueError):
    """A headless edit could not be applied; ``candidates`` lists the layers to choose from."""
    def __init__(self, message, candidates=None):
        super().__init__(message)
        self.candidates = candidates or []


def _squash(text):
    return ''.join(c for c in str(text).casefold() if not c.isspace())


def _candidates(layers):
    return [{'id': l['id'], 'text': l['text']} for l in layers]


def text_layers(doc):
    return [l for l in doc['layers'] if l.get('type', 'text') == 'text']


def find_layer(doc, find):
    """Locate the one text layer a user means: exact, then contained, then approximate."""
    layers = text_layers(doc)
    needle = _squash(find)
    if not needle:
        raise EditError('Empty search text', _candidates(layers))
    for mode, hits in (('exact', [l for l in layers if _squash(l['text']) == needle]),
                       ('substring', [l for l in layers if needle in _squash(l['text'])])):
        if len(hits) == 1:
            return hits[0], mode
        if hits:
            raise EditError(f'"{find}" matches several text layers; pick one by layer id', _candidates(hits))
    scored = sorted(((difflib.SequenceMatcher(None, needle, _squash(l['text'])).ratio(), l) for l in layers), key=lambda p: -p[0])
    if scored and scored[0][0] >= .6 and (len(scored) == 1 or scored[0][0]-scored[1][0] >= .1):
        return scored[0][1], 'approximate'
    raise EditError(f'No text layer matches "{find}"', _candidates(layers))


def set_text(layer, text, style=None, autofit=True):
    """Local text edit: keep the original text so rendering can reuse its baseline."""
    if not isinstance(text, str) or len(text) > 2000:
        raise EditError('Invalid text')
    layer.setdefault('originalText', layer['text'])
    layer['text'] = text
    layer.update({k: v for k, v in (style or {}).items() if k in TEXT_STYLE_KEYS and k != 'text'})
    if style and ('font' in style or 'weight' in style):
        layer.pop('fontFace', None)
    layer['changed'] = True
    layer['autoFit'] = bool(autofit)


def set_frame_image(frame, path):
    from PIL import Image
    image = Image.open(Path(path).expanduser()).convert('RGB')
    if max(image.size) > 4096:
        image.thumbnail((4096, 4096))
    out = io.BytesIO()
    image.save(out, format='PNG')
    frame.update(source='data:image/png;base64,'+base64.b64encode(out.getvalue()).decode(), changed=True)


def apply_edits(doc, edits=(), images=(), autofit=True):
    """Apply replacements to ``doc`` in place; return what changed, never guessing silently."""
    pristine = {c['id']: c['text'] for c in _candidates(text_layers(doc))}
    try:
        return _apply_edits(doc, edits, images, autofit)
    except EditError as error:
        # The whole batch is rejected; show the texts as they were, not half-applied.
        error.candidates = [dict(c, text=pristine.get(c['id'], c.get('text'))) if 'text' in c else c for c in error.candidates]
        raise


def _apply_edits(doc, edits, images, autofit):
    report = {'changed': [], 'warnings': []}
    for edit in edits:
        if not isinstance(edit, dict):
            raise EditError('Each edit must be an object')
        style = {k: v for k, v in edit.items() if k in TEXT_STYLE_KEYS and k != 'text'}
        if 'layer' in edit:
            layer = next((l for l in text_layers(doc) if l['id'] == edit['layer']), None)
            if layer is None:
                raise EditError(f"No text layer with id {edit['layer']}", _candidates(text_layers(doc)))
            new, mode = edit.get('text'), 'id'
        else:
            find, replace = edit.get('find'), edit.get('replace')
            if not isinstance(find, str) or not isinstance(replace, str):
                raise EditError('An edit needs "find" and "replace" (or "layer" and "text")')
            layer, mode = find_layer(doc, find)
            old = layer['text']
            if mode == 'substring':
                loose = re.compile(r'\s*'.join(re.escape(c) for c in find if not c.isspace()), re.I)
                new, hits = loose.subn(lambda _: replace, old, count=1)
                if not hits:
                    new = replace
            else:
                new = replace
            if mode == 'approximate':
                report['warnings'].append(f'"{find}" only approximately matched layer {layer["id"]} ("{old}"); check the result.')
        before = layer['text']
        from .render import estimate_weight, source_ink
        if not layer.get('fitScore') and 'color' not in style:
            # Font fitting failed (typically small or low-contrast text): take the colour from the source pixels.
            colour = source_ink(doc, layer)[1]
            if colour:
                layer['color'] = colour
            if '\n' not in before and layer.get('fs') == layer.get('h'):
                # fs was left equal to the ink height; convert ink height to an em size by glyph shape.
                ratio = .92 if re.search(r'[⺀-鿿가-힯]', before) else .93 if re.search('[gjpqy]', before) else .72
                layer['fs'] = round(layer['h']/ratio)
            report['warnings'].append(f'Layer {layer["id"]} ("{before}"): font could not be matched; size and style are approximate. Check it, or pass color/fs/weight.')
        if 'weight' not in style and not layer.get('weightChecked') and not layer.get('fontFace') and (layer.get('weight') or 400) == 400:
            layer['weight'] = estimate_weight(doc, layer)  # judged on the original text, before the edit
            layer['weightChecked'] = True
        set_text(layer, new, style, autofit)
        report['changed'].append({'layer': layer['id'], 'from': before, 'to': new, 'match': mode})
    for item in images:
        frame = next((f for f in doc.get('imageFrames', []) if f['id'] == item.get('frame')), None)
        if frame is None:
            raise EditError(f"No image frame with id {item.get('frame')}",
                            [{'id': f['id']} for f in doc.get('imageFrames', [])])
        set_frame_image(frame, item['path'])
        report['changed'].append({'frame': frame['id'], 'from': 'photo', 'to': str(item['path'])})
    return report


def export_document(doc, output=None, overwrite=False):
    """Render the document headlessly; default location is <data>/exports, never a model-chosen path."""
    from .render import render_document
    png, warnings = render_document(doc)
    if output is None:
        path = DATA/'exports'/f"{doc['id']}-r{doc['revision']}.png"
    else:
        path = Path(output).expanduser().resolve()
        if path.suffix.lower() != '.png':
            raise ValueError('Output must be a .png file')
        if not path.parent.is_dir():
            raise ValueError(f'Folder does not exist: {path.parent}')
        if path.exists() and not overwrite:
            raise ValueError(f'{path} already exists; choose another name or allow overwrite')
    path.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        path.write_bytes(png)
    return {'path': str(path), 'revision': doc['revision'], 'source': 'headless', 'warnings': warnings}


def edit_poster(path=None, doc_id=None, edits=(), images=(), output=None, overwrite=False, autofit=True):
    """One call for the whole background flow: analyze (cached) → edit → render PNG."""
    if bool(path) == bool(doc_id):
        raise ValueError('Give exactly one of path (a new poster) or id (an analyzed document)')
    if path:
        source = Path(path).expanduser().resolve()
        if source.stat().st_size > 12000000:
            raise ValueError('Image too large')
        doc = analyze_bytes(base64.b64encode(source.read_bytes()).decode())
    else:
        doc = read_doc(doc_id)
    if not edits and not images:
        return {'id': doc['id'], 'edited': False, 'layers': summary(doc)['layers'], 'imageFrames': summary(doc)['imageFrames']}
    report = apply_edits(doc, edits, images, autofit)
    doc = save_doc(doc)
    exported = export_document(doc, output, overwrite)
    return {'id': doc['id'], 'edited': True, 'output': exported['path'], 'revision': doc['revision'],
            'changed': report['changed'], 'warnings': report['warnings']+exported['warnings']}


def poster_id(path, manifest):
    """The editor document id for this picture and inventory: the same inventory on the same picture is the same editor."""
    from .recompose import normalize_manifest
    source = Path(path).expanduser().resolve()
    return hashlib.sha256((_file_digest(source)+json.dumps(normalize_manifest(manifest), sort_keys=True)).encode()).hexdigest()[:24]


def _file_digest(source):
    return hashlib.sha256(source.read_bytes()).hexdigest()


def layers_poster(path, manifest, lite=False, save=True):
    """Same manifest as recompose_poster, but written as an editable layer document for the browser editor.

    lite=True builds only what the finished picture needs (changed lines, photos with a new picture) and is not saved."""
    from .recompose import build_layers, normalize_manifest
    from .render import find_font
    manifest = normalize_manifest(manifest)
    source = Path(path).expanduser().resolve()
    if not source.is_file() or source.stat().st_size > 12000000:
        raise ValueError('Poster must be an existing image under 12 MB')
    document = build_layers(source, manifest, DATA, find_font, lite=lite)
    identifier = poster_id(source, manifest)
    for layer in document['layers']:
        layer['originalColor'] = layer['color']
    by_id = {layer['id']: layer for layer in document['layers']}
    for index, item in enumerate(manifest.get('texts') or []):   # a line the caller marks changed opens already retyped
        if isinstance(item, dict) and item.get('changed') and f't{index}' in by_id:
            by_id[f't{index}']['changed'] = True
    document.update(id=identifier, revision=1, updatedAt=time.time())
    if save and not lite:
        write_json(doc_path(identifier), document)
    return document


def recompose_poster(path, manifest, output=None, overwrite=False):
    """Subjects/texts/background from a manifest: cut out subjects, restyle text, optionally swap the background."""
    from .recompose import recompose
    from .render import find_font
    source = Path(path).expanduser().resolve()
    if not source.is_file() or source.stat().st_size > 12000000:
        raise ValueError('Poster must be an existing image under 12 MB')
    if not isinstance(manifest, dict):
        raise ValueError('manifest must be an object with subjects / texts / background')
    png, report = recompose(source, manifest, DATA, find_font)
    if output is None:
        output = str(DATA/'exports'/f"{source.stem}-{hashlib.sha1(png).hexdigest()[:8]}.png")
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != '.png':
        raise ValueError('Output must be a .png file')
    if target == source:
        raise ValueError('Output must differ from the input image')
    if target.exists() and not overwrite:
        raise ValueError(f'{target} already exists; choose another name or allow overwrite')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(png)
    return {'output': str(target), **report}


def serve(port=0):
    token = secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body, mime='application/json'):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def authorized(self):
            query = parse_qs(urlsplit(self.path).query)
            return secrets.compare_digest(query.get('token',[''])[0], token)

        def do_GET(self):
            if not self.authorized():
                return self.send(403, {'error':'Invalid editor session'})
            route = urlsplit(self.path).path
            try:
                if route == '/api/document':
                    return self.send(200, read_doc(parse_qs(urlsplit(self.path).query)['id'][0]))
                file = {'/':'index.html','/app.js':'app.js','/style.css':'style.css'}.get(route)
                if not file:
                    return self.send(404, {'error':'Not found'})
                mime = {'index.html':'text/html; charset=utf-8','app.js':'application/javascript','style.css':'text/css'}[file]
                return self.send(200, (ROOT/'web'/file).read_bytes(), mime)
            except Exception as error:
                return self.send(400, {'error': str(error)})

        def do_POST(self):
            if not self.authorized():
                return self.send(403, {'error':'Invalid editor session'})
            origin = self.headers.get('Origin')
            if origin and origin != f'http://127.0.0.1:{self.server.server_port}':
                return self.send(403, {'error':'Cross-origin request rejected'})
            try:
                size = int(self.headers.get('Content-Length',0))
                if not 0 < size <= 45000000:
                    raise ValueError('Request exceeds budget')
                payload = json.loads(self.rfile.read(size))
                route = urlsplit(self.path).path
                if route == '/api/analyze':
                    # Check cache before any OCR subprocess.
                    source = payload['imageBase64']
                    raw = base64.b64decode(source.split(',')[-1], validate=True)
                    doc = analyze_bytes(source)
                    return self.send(200, doc)
                if route == '/api/save':
                    return self.send(200, save_doc(payload))
                if route == '/api/png':
                    doc = read_doc(payload['id'])
                    if payload['revision'] != doc['revision']:
                        raise ValueError('Stale PNG revision')
                    raw = base64.b64decode(payload['png'].split(',')[-1],validate=True)
                    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                        raise ValueError('Expected PNG')
                    with LOCK:
                        (DATA/(doc['id']+'.png')).write_bytes(raw)
                    return self.send(200, {'saved':True})
                return self.send(404, {'error':'Unknown endpoint'})
            except Exception as error:
                return self.send(400, {'error': str(error)})
    server = ThreadingHTTPServer(('127.0.0.1',port),Handler)
    return server, f'http://127.0.0.1:{server.server_port}/?token={token}'


EDITOR_URI = 'ui://hooimgedit/editor'
APP_MIME = 'text/html;profile=mcp-app'

TOOLS = [
    ('analyze_image', 'Recognize a local poster once; persist source and editable candidates.', {'path':{'type':'string'}}, ['path']),
    ('open_editor', 'Open the existing document in the local bilingual editor; no recognition.', {'id':{'type':'string'}}, ['id']),
    ('read_document', 'Read compact editable metadata without image bytes.', {'id':{'type':'string'}}, ['id']),
    ('update_text', 'Update text/style/geometry locally; no model call.', {'id':{'type':'string'},'layerId':{'type':'string'},'patch':{'type':'object'}}, ['id','layerId','patch']),
    ('replace_image', 'Replace a detected image frame, retaining its mask and border overlay.', {'id':{'type':'string'},'frameId':{'type':'string'},'path':{'type':'string'}}, ['id','frameId','path']),
    ('export_png', 'Export the current document as a PNG. Uses the editor-saved PNG when it is current, otherwise renders headlessly; never returns stale layers.', {'id':{'type':'string'}}, ['id']),
    ('edit_poster', 'Background edit in one call, no browser and no model call: analyze (cached) a local poster or reopen a document, replace text and/or photos, and render a PNG. With no edits it only lists the layers.',
     {'path':{'type':'string','description':'Local poster image to analyze (or give id).'},
      'id':{'type':'string','description':'Existing document ID (or give path).'},
      'edits':{'type':'array','description':'Text changes: {"find":"old text or part of it","replace":"new text"} or {"layer":"t1","text":"new text"}; optional style keys color, fs, align, font, weight.','items':{'type':'object'}},
      'images':{'type':'array','description':'Photo swaps: {"frame":"image-0","path":"/local/new.png"}.','items':{'type':'object'}},
      'output':{'type':'string','description':'Optional .png path to write; default is the data folder.'},
      'overwrite':{'type':'boolean'},
      'autoFit':{'type':'boolean','description':'Shrink new text that is longer than the old box (default true).'}}, []),
    ('open_poster_editor', 'Show the interactive poster editor inside the chat. YOU look at the poster once and give the same kind of manifest as recompose_poster, but texts hold the CURRENT wording on the poster and photos are rough polygons; the tool builds retypable text layers and photo frames (no model call) and the host renders the editor. The user then clicks text to retype it and drops pictures onto photo frames. Hosts without MCP Apps support get a text summary only: use recompose_poster there.',
     {'path':{'type':'string','description':'Poster image path'},'manifest':{'type':'object','description':'texts [{box,text,align?,rotate?,fill?,font?}], photos [{polygon,image?,focus?}], subjects [{box,mode?}] to keep on top of photos, paper [x,y], font, textDefaults'}}, ['path','manifest']),
    ('recompose_poster', 'Works on posters whose text is stylised and whose layout is unusual. YOU look at the poster once and give rough boxes in pixels [x0,y0,x1,y1]; the tool does the pixel work with no model call: cuts the subjects out precisely, measures the old lettering (fill, stroke, width), erases it, draws new text in that style, and can swap the whole background.',
     {'path':{'type':'string','description':'Local poster image.'},
      'subjects':{'type':'array','description':'Things to keep: {"box":[x0,y0,x1,y1],"mode":"auto"|"rect"|"color"|"paper","exclude":[[x0,y0,x1,y1]]}. One box per object or group; "color" for thin green things (tree branches), "paper" for paper labels/tags lying on a photo, "rect" for other things a saliency model misses; exclude lists leftovers of the old background.','items':{'type':'object'}},
      'texts':{'type':'array','description':'Lettering to replace: {"box":[x0,y0,x1,y1] tight around the OLD text,"text":"new text, use \\n for lines","place":[x0,y0,x1,y1] optional, where to draw the new text,"styleBox":[x0,y0,x1,y1] optional, one clean line of the old lettering to copy fill/stroke from}.','items':{'type':'object'}},
      'background':{'type':['string','object'],'description':'Optional local image path that replaces everything except subjects, or {"path":..,"focus":[0..1,0..1] which part of the photo to keep in frame,"zoom":1.0}.'},
      'photos':{'type':'array','description':'Photo areas to swap, torn edges kept: {"polygon":[[x,y],...] rough outline of the OLD photo (8-14 points, may be loose),"image":"/local/new.jpg","focus":[0..1,0..1],"zoom":1.0}. Put stickers or labels that sit on top of a photo in subjects so they stay.','items':{'type':'object'}},
      'paper':{'type':'array','description':'[x, y] of a plain paper pixel near the photos (used to tell paper from photo along torn edges).','items':{'type':'number'}},
      'textDefaults':{'type':'object','description':'Defaults merged into every text item, e.g. {"stroke":"none","align":"left"}.'},
      'font':{'type':'object','description':'Default font for texts: {"family":"Noto Serif CJK SC","weight":700}; a text item may carry its own. Text items also take align ("left"|"center"), rotate (degrees), fill ("#rrggbb"), stroke ("none" or colour), strokeWidth.'},
      'decor':{'type':'array','description':'Small doodles to carry over: {"source":[x0,y0,x1,y1] area to lift them from,"mode":"keep"|"scatter","area":[..] and "count","scale","rotate" for scatter}.','items':{'type':'object'}},
      'outline':{'type':'object','description':'Redraw a sticker edge around the subjects: {"width":7,"color":"#ffffff","inner":{"color":"#d9534f","offset":4,"width":2}}. Use after swapping a person; leave out when the old edge is kept.'},
      'seed':{'type':'integer'},
      'output':{'type':'string','description':'Optional .png path; default is the data folder.'},
      'overwrite':{'type':'boolean'}}, ['path']),
]


def mcp():
    server, url = serve()
    threading.Thread(target=server.serve_forever,daemon=True).start()
    for line in sys.stdin:
        identifier = None
        try:
            request = json.loads(line)
            identifier = request.get('id')
            method, params = request.get('method'), request.get('params',{})
            if identifier is None:
                continue
            if method == 'initialize':
                result = {'protocolVersion':'2025-11-25','capabilities':{'tools':{},'resources':{}},'serverInfo':{'name':'hooimgedit','version':'0.1.0'}}
            elif method == 'ping':
                result = {}
            elif method == 'tools/list':
                result = {'tools':[{'name':name,'description':desc,'inputSchema':{'type':'object','properties':props,'required':required},
                                    **({'_meta':{'ui':{'resourceUri':EDITOR_URI}}} if name=='open_poster_editor' else {})} for name,desc,props,required in TOOLS]}
            elif method == 'resources/list':
                result = {'resources':[{'uri':EDITOR_URI,'name':'HooImgEdit poster editor','mimeType':APP_MIME}]}
            elif method == 'resources/read':
                if params.get('uri') != EDITOR_URI:
                    raise ValueError('Unknown resource')
                from .standalone import standalone_html
                result = {'contents':[{'uri':EDITOR_URI,'mimeType':APP_MIME,'text':standalone_html(None),'_meta':{'ui':{'prefersBorder':True}}}]}
            elif method == 'tools/call':
                name, args = params['name'], params.get('arguments',{})
                if name == 'analyze_image':
                    source = Path(args['path']).expanduser().resolve()
                    if source.stat().st_size>12000000:
                        raise ValueError('Image too large')
                    output = summary(analyze_bytes(base64.b64encode(source.read_bytes()).decode()))
                elif name == 'open_editor':
                    read_doc(args['id'])
                    output = {'url':url+'&id='+args['id']}
                elif name == 'read_document':
                    output = summary(read_doc(args['id']))
                elif name in ('update_text','replace_image'):
                    doc = read_doc(args['id'])
                    if name == 'update_text':
                        layer = next(l for l in doc['layers'] if l['id']==args['layerId'])
                        patch = args['patch']
                        set_text(layer, patch.get('text', layer['text']), patch, autofit=patch.get('autoFit', layer.get('autoFit', False)))
                    else:
                        frame = next(l for l in doc.get('imageFrames',[]) if l['id']==args['frameId'])
                        set_frame_image(frame, args['path'])
                    output = summary(save_doc(doc))
                elif name == 'export_png':
                    doc = read_doc(args['id']);path=DATA/(doc['id']+'.png')
                    if path.exists() and path.stat().st_mtime >= doc['updatedAt']:
                        output = {'path':str(path),'revision':doc['revision'],'source':'editor'}
                    else:
                        output = export_document(doc)
                elif name == 'edit_poster':
                    output = edit_poster(args.get('path'), args.get('id'), args.get('edits',[]), args.get('images',[]),
                                         args.get('output'), bool(args.get('overwrite')), args.get('autoFit', True))
                    output['editor'] = url+'&id='+output['id']
                elif name == 'recompose_poster':
                    manifest = {k: args[k] for k in ('subjects','texts','background','decor','outline','seed','photos','paper','font','textDefaults') if args.get(k) is not None}
                    output = recompose_poster(args['path'], manifest, args.get('output'), bool(args.get('overwrite')))
                elif name == 'open_poster_editor':
                    manifest = args['manifest']
                    if not isinstance(manifest, dict):
                        raise ValueError('manifest must be an object')
                    document = layers_poster(args['path'], manifest)
                    output = {'editor':'shown in the chat if the host supports MCP Apps','documentId':document['id'],
                              'textLayers':len(document['layers']),'photoFrames':len(document['imageFrames']),'localEditor':url+'&id='+document['id']}
                    # the document goes in _meta for the editor only, so the model never has to read 8 MB of pixels
                    result = {'content':[{'type':'text','text':json.dumps(output,ensure_ascii=False)}],'_meta':{'hooimgedit/document':document}}
                else:
                    raise ValueError('Unknown tool')
                if name != 'open_poster_editor':
                    result = {'content':[{'type':'text','text':json.dumps(output,ensure_ascii=False)}]}
            else:
                raise ValueError('Unsupported method')
            print(json.dumps({'jsonrpc':'2.0','id':identifier,'result':result}),flush=True)
        except Exception as error:
            message=str(error)
            if getattr(error,'candidates',None):
                message+=' Candidates: '+json.dumps(error.candidates,ensure_ascii=False)
            print(json.dumps({'jsonrpc':'2.0','id':identifier,'error':{'code':-32602,'message':message}}),flush=True)
    server.shutdown()


def cli_json(value, status=0):
    print(json.dumps(value,ensure_ascii=False),flush=True)
    return status


def build_parser():
    parser=argparse.ArgumentParser(prog='hooimgedit',description='Edit text and photos in an AI-generated poster without regenerating it.')
    parser.add_argument('--port',type=int,default=0,help='port for the editor when no command is given')
    commands=parser.add_subparsers(dest='command')
    serve_cmd=commands.add_parser('serve',help='open the local browser editor (default)')
    serve_cmd.add_argument('--port',type=int,default=0)
    serve_cmd.add_argument('--doc',help='document ID to open directly')
    commands.add_parser('mcp',help='run the stdio MCP server')
    analyze_cmd=commands.add_parser('analyze',help='recognize a poster once and list its editable layers (JSON)')
    analyze_cmd.add_argument('image')
    edit_cmd=commands.add_parser('edit',help='background edit: change text/photos and write a new PNG, no browser')
    edit_cmd.add_argument('image',help='poster image, or a document ID from `analyze`')
    edit_cmd.add_argument('-r','--replace',nargs=2,action='append',metavar=('OLD','NEW'),default=[],
                          help='replace OLD (a whole line or part of one) with NEW; repeatable')
    edit_cmd.add_argument('-l','--layer',nargs=2,action='append',metavar=('ID','TEXT'),default=[],help='set a layer by ID, e.g. -l t1 "New title"')
    edit_cmd.add_argument('-i','--image-frame',nargs=2,action='append',metavar=('FRAME','PHOTO'),default=[],help='swap a detected photo frame, e.g. -i image-0 new.jpg')
    edit_cmd.add_argument('-o','--output',help='output .png (default: <image>-edited.png)')
    edit_cmd.add_argument('--no-fit',action='store_true',help='do not shrink text that is longer than the original')
    layers_cmd=commands.add_parser('layers',help='turn a recompose manifest into editable layers and open them in the browser editor')
    layers_cmd.add_argument('image')
    layers_cmd.add_argument('manifest',help='JSON file or inline JSON (texts hold the CURRENT wording; photos may carry "image" to pre-fill)')
    layers_cmd.add_argument('--port',type=int,default=0)
    layers_cmd.add_argument('--no-open',action='store_true')
    page_cmd=commands.add_parser('page',help='picture + manifest -> one self-contained HTML editor page (no server, no browser): the one-step route for AI chat sandboxes')
    page_cmd.add_argument('image')
    page_cmd.add_argument('manifest',help='JSON file or inline JSON')
    page_cmd.add_argument('-o','--output',default='poster-editor.html')
    page_cmd.add_argument('--json',help='also write the layer document as a .json file (open it at the static editor page)')
    page_cmd.add_argument('--image-size',nargs=2,type=int,metavar=('W','H'),help='size of the picture as the manifest coordinates see it (rescaled if the file differs)')
    html_cmd=commands.add_parser('html',help='write one self-contained HTML editor file for a layer document (for AI-chat artifacts)')
    html_cmd.add_argument('id',help='document ID from `layers`')
    html_cmd.add_argument('-o','--output',required=True)
    remote_cmd=commands.add_parser('serve-remote',help='run the hosted service: MCP over HTTP, upload addresses, shareable editor links')
    remote_cmd.add_argument('--host',default='0.0.0.0')
    remote_cmd.add_argument('--port',type=int,default=8080)
    remote_cmd.add_argument('--public-url',help='public base URL used in links (or HOOIMGEDIT_PUBLIC_URL)')
    recompose_cmd=commands.add_parser('recompose',help='cut out subjects, restyle text and/or swap the background from a manifest')
    recompose_cmd.add_argument('image')
    recompose_cmd.add_argument('manifest',help='JSON file or inline JSON: {"subjects":[{"box":[..]}],"texts":[{"box":[..],"text":".."}],"background":"scene.jpg"}')
    recompose_cmd.add_argument('-o','--output',help='output .png (default: <image>-recomposed.png)')
    render_cmd=commands.add_parser('render',help='render an already-edited document to PNG')
    render_cmd.add_argument('id')
    render_cmd.add_argument('-o','--output')
    return parser


def run_edit(args):
    is_doc=bool(re.fullmatch(r'[0-9a-f]{24}',args.image)) and not Path(args.image).exists()
    edits=[{'find':a,'replace':b} for a,b in args.replace]+[{'layer':a,'text':b} for a,b in args.layer]
    images=[{'frame':a,'path':b} for a,b in args.image_frame]
    output=args.output
    if output is None and not is_doc:
        source=Path(args.image).expanduser().resolve()
        output=str(source.with_name(source.stem+'-edited.png'))
    if output and not is_doc and Path(output).expanduser().resolve()==Path(args.image).expanduser().resolve():
        raise ValueError('Output must differ from the input image')
    return edit_poster(None if is_doc else args.image, args.image if is_doc else None, edits, images, output, True, not args.no_fit)


def main(argv=None):
    args=build_parser().parse_args(argv)
    DATA.mkdir(parents=True,exist_ok=True)
    command=args.command or 'serve'
    if command=='mcp':
        return mcp()
    try:
        if command=='analyze':
            source=Path(args.image).expanduser().resolve()
            return cli_json(summary(analyze_bytes(base64.b64encode(source.read_bytes()).decode())))
        if command=='edit':
            return cli_json(run_edit(args))
        if command=='recompose':
            text=args.manifest
            manifest=json.loads(text if text.lstrip().startswith('{') else Path(text).expanduser().read_text())
            source=Path(args.image).expanduser().resolve()
            return cli_json(recompose_poster(args.image,manifest,args.output or str(source.with_name(source.stem+'-recomposed.png')),True))
        if command=='layers':
            text=args.manifest
            manifest=json.loads(text if text.lstrip().startswith('{') else Path(text).expanduser().read_text())
            args.doc=layers_poster(args.image,manifest)['id']
        if command=='page':
            from .standalone import standalone_html
            from .remote import scale_manifest, clean_manifest
            from PIL import Image
            text=args.manifest
            manifest=clean_manifest(json.loads(text if text.lstrip().startswith('{') else Path(text).expanduser().read_text()))
            with Image.open(Path(args.image).expanduser()) as picture:
                actual=list(picture.size)
            document=layers_poster(args.image,scale_manifest(manifest,list(args.image_size) if args.image_size else None,actual))
            target=Path(args.output).expanduser().resolve()
            target.write_text(standalone_html(read_doc(document['id'])),encoding='utf-8')
            result={'output':str(target),'bytes':target.stat().st_size,'textLayers':len(document['layers']),'documentId':document['id']}
            if args.json:
                jt=Path(args.json).expanduser().resolve();jt.write_text(json.dumps(read_doc(document['id']),ensure_ascii=False),encoding='utf-8');result['layersFile']=str(jt)
            return cli_json(result)
        if command=='html':
            from .standalone import standalone_html
            target=Path(args.output).expanduser().resolve()
            target.write_text(standalone_html(read_doc(args.id)),encoding='utf-8')
            return cli_json({'output':str(target),'bytes':target.stat().st_size})
        if command=='serve-remote':
            from .remote import serve_remote
            hosted=serve_remote(args.host,args.port,args.public_url)
            print('hooimgedit hosted service on http://%s:%s (%s)'%(args.host,args.port,'API key set' if os.environ.get('HOOIMGEDIT_API_KEY') else 'WARNING: HOOIMGEDIT_API_KEY not set, anyone who can reach this may call /mcp'),flush=True)
            try:
                hosted.serve_forever()
            except KeyboardInterrupt:
                hosted.server_close()
            return 0
        if command=='render':
            return cli_json(export_document(read_doc(args.id),args.output,True))
    except (ValueError,OSError,KeyError,json.JSONDecodeError) as error:
        failure={'error':str(error)}
        if getattr(error,'candidates',None):
            failure['candidates']=error.candidates
        return cli_json(failure,1)
    server,url=serve(args.port)
    if getattr(args,'doc',None):
        read_doc(args.doc)
        url+='&id='+args.doc
    print(url,flush=True)
    if command=='layers' and not args.no_open:
        __import__('webbrowser').open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__=='__main__':
    sys.exit(main())


def erase_frame(doc_id, layer_id):
    """Fill the area of a picture layer from its surroundings in the base picture; returns the patch and where it goes."""
    import base64
    import cv2
    import numpy as np
    from .recompose import erase
    doc = read_doc(doc_id)
    frame = next((f for f in doc.get('imageFrames') or [] if f.get('id') == layer_id), None)
    if frame is None:
        raise ValueError('No such picture layer')

    def decode(url, flags):
        return cv2.imdecode(np.frombuffer(base64.b64decode(url.split(',')[-1]), np.uint8), flags)
    base = decode(doc['source'], cv2.IMREAD_COLOR)
    h, w = base.shape[:2]
    x, y, fw, fh = [int(round(frame[key])) for key in ('x', 'y', 'w', 'h')]
    window = np.full((max(1, fh), max(1, fw)), 255, np.uint8)
    if frame.get('alphaMask'):
        alpha = decode(frame['alphaMask'], cv2.IMREAD_UNCHANGED)
        if alpha is not None:
            alpha = alpha[:, :, 3] if alpha.ndim == 3 and alpha.shape[2] == 4 else (alpha if alpha.ndim == 2 else cv2.cvtColor(alpha, cv2.COLOR_BGR2GRAY))
            window = cv2.resize(alpha, (max(1, fw), max(1, fh)))
    rotation = float(frame.get('rotation') or 0)
    if abs(rotation) > 0.05:         # a tilted window: turn its outline about its centre, then lay it on the poster
        turn = cv2.getRotationMatrix2D((fw/2, fh/2), -rotation, 1.0)
        turn[0, 2] += x
        turn[1, 2] += y
        mask = np.where(cv2.warpAffine(window, turn, (w, h)) > 127, 255, 0).astype(np.uint8)
    else:
        mask = np.zeros((h, w), np.uint8)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x+fw), min(h, y+fh)
        if x1 <= x0 or y1 <= y0:
            raise ValueError('The picture layer is outside the poster')
        mask[y0:y1, x0:x1] = np.where(window[y0-y:y1-y, x0-x:x1-x] > 127, 255, 0).astype(np.uint8)
    if not mask.any():
        raise ValueError('The picture layer is outside the poster')
    out = erase(base, mask)
    px, py = max(0, int(round(frame.get('px', x)))), max(0, int(round(frame.get('py', y))))
    pw, ph = int(round(frame.get('pw', fw))), int(round(frame.get('ph', fh)))
    px1, py1 = min(w, px+pw), min(h, py+ph)
    crop = out[py:py1, px:px1]
    ok, png = cv2.imencode('.png', crop)
    return {'patch': 'data:image/png;base64,'+base64.b64encode(png.tobytes()).decode(), 'rect': [px, py, px1-px, py1-py]}
