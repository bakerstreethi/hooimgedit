"""Loopback editor and newline-delimited stdio MCP, with local durable documents.

No remote services or model credentials. Files are read only when explicitly
supplied to a tool. HTTP clients cannot choose arbitrary filesystem paths.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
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
    request = json.dumps({'imageBase64': source, 'mode': 'repair'})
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


TOOLS = [
    ('analyze_image', 'Recognize a local poster once; persist source and editable candidates.', {'path':{'type':'string'}}, ['path']),
    ('open_editor', 'Open the existing document in the local bilingual editor; no recognition.', {'id':{'type':'string'}}, ['id']),
    ('read_document', 'Read compact editable metadata without image bytes.', {'id':{'type':'string'}}, ['id']),
    ('update_text', 'Update text/style/geometry locally; no model call.', {'id':{'type':'string'},'layerId':{'type':'string'},'patch':{'type':'object'}}, ['id','layerId','patch']),
    ('replace_image', 'Replace a detected image frame, retaining its mask and border overlay.', {'id':{'type':'string'},'frameId':{'type':'string'},'path':{'type':'string'}}, ['id','frameId','path']),
    ('export_png', 'Return the saved browser PNG path. Save in the editor first; never silently export stale layers.', {'id':{'type':'string'}}, ['id']),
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
                result = {'protocolVersion':'2025-11-25','capabilities':{'tools':{}},'serverInfo':{'name':'hooimgedit','version':'0.1.0'}}
            elif method == 'ping':
                result = {}
            elif method == 'tools/list':
                result = {'tools':[{'name':name,'description':desc,'inputSchema':{'type':'object','properties':props,'required':required}} for name,desc,props,required in TOOLS]}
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
                        allowed = {'text','x','y','w','h','fs','font','weight','color','align','lineHeight','letterSpacing','rotation'}
                        layer.update({k:v for k,v in args['patch'].items() if k in allowed})
                        if 'font' in args['patch'] or 'weight' in args['patch']: layer.pop('fontFace',None)
                        layer['changed'] = True
                    else:
                        frame = next(l for l in doc.get('imageFrames',[]) if l['id']==args['frameId'])
                        from PIL import Image
                        import io
                        image = Image.open(Path(args['path']).expanduser()).convert('RGB')
                        if max(image.size)>4096:
                            image.thumbnail((4096,4096))
                        out=io.BytesIO();image.save(out,format='PNG')
                        frame.update(source='data:image/png;base64,'+base64.b64encode(out.getvalue()).decode(),changed=True)
                    output = summary(save_doc(doc))
                elif name == 'export_png':
                    doc = read_doc(args['id']);path=DATA/(doc['id']+'.png')
                    if not path.exists() or path.stat().st_mtime < doc['updatedAt']:
                        raise ValueError('Open editor and save/export the current revision first')
                    output = {'path':str(path),'revision':doc['revision']}
                else:
                    raise ValueError('Unknown tool')
                result = {'content':[{'type':'text','text':json.dumps(output,ensure_ascii=False)}]}
            else:
                raise ValueError('Unsupported method')
            print(json.dumps({'jsonrpc':'2.0','id':identifier,'result':result}),flush=True)
        except Exception as error:
            print(json.dumps({'jsonrpc':'2.0','id':identifier,'error':{'code':-32602,'message':str(error)}}),flush=True)
    server.shutdown()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['serve','mcp'],nargs='?',default='serve')
    parser.add_argument('--port',type=int,default=0)
    args=parser.parse_args()
    DATA.mkdir(parents=True,exist_ok=True)
    if args.command=='mcp':
        return mcp()
    server,url=serve(args.port)
    print(url,flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__=='__main__':
    main()
