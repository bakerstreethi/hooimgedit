import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

from hooimgedit import remote, service


def post(url, body, headers=None):
    request = urllib.request.Request(url, data=body, headers=headers or {}, method='POST')
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def rpc(base, method, params=None, key=None, ident=1):
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    status, raw = post(base+'/mcp', json.dumps({'jsonrpc': '2.0', 'id': ident, 'method': method, 'params': params or {}}).encode(), headers)
    return status, json.loads(raw) if raw else None


def poster_bytes():
    poster = np.full((400, 300, 3), (205, 225, 240), np.uint8)
    poster[40:200, 20:280] = (60, 90, 40)
    cv2.putText(poster, 'OLD', (40, 330), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (30, 40, 90), 3)
    return cv2.imencode('.png', poster)[1].tobytes()


MANIFEST = {'paper': [10, 380], 'texts': [{'box': [30, 290, 200, 345], 'text': 'OLD', 'align': 'left'}],
            'photos': [{'polygon': [[20, 40], [280, 40], [280, 200], [20, 200]]}]}


class RemoteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = service.DATA
        service.DATA = Path(self.tmp.name)
        os.environ['HOOIMGEDIT_API_KEY'] = 'k1'
        self.server = remote.serve_remote('127.0.0.1', 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        os.environ.pop('HOOIMGEDIT_API_KEY', None)
        os.environ.pop('HOOIMGEDIT_ALLOW_PRIVATE_URLS', None)
        service.DATA = self.old
        self.tmp.cleanup()

    def tool(self, name, args, key='k1'):
        status, body = rpc(self.base, 'tools/call', {'name': name, 'arguments': args}, key)
        return status, body

    def test_requires_key_and_lists_tools(self):
        self.assertEqual(rpc(self.base, 'tools/list')[0], 401)
        self.assertEqual(rpc(self.base, 'tools/list', key='wrong')[0], 401)
        status, body = rpc(self.base, 'tools/list', key='k1')
        self.assertEqual([t['name'] for t in body['result']['tools']], ['create_upload', 'edit_poster'])

    def test_upload_then_editor_link(self):
        _, body = self.tool('create_upload', {})
        url = json.loads(body['result']['content'][0]['text'])['uploadUrl']
        status, raw = post(url, poster_bytes())
        self.assertEqual(status, 200)
        upload_id = json.loads(raw)['uploadId']
        _, body = self.tool('edit_poster', {'uploadId': upload_id, 'manifest': MANIFEST})
        result = json.loads(body['result']['content'][0]['text'])
        self.assertEqual((result['textLayers'], result['photoFrames']), (1, 1))
        doc_id = result['documentId']
        # the manifest's server path was dropped, not followed
        self.assertNotIn('/etc/passwd', json.dumps(service.read_doc(doc_id))[:2000000])
        link = result['editorUrl']
        self.assertTrue(link.startswith(self.base+'/e/'))
        key = link.split('k=')[1]
        with urllib.request.urlopen(f'{self.base}/api/document?id={doc_id}&token={key}') as response:
            self.assertEqual(json.loads(response.read())['id'], doc_id)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(f'{self.base}/api/document?id={doc_id}&token=nope')
        self.assertEqual(caught.exception.code, 403)

    def test_rejects_paths_bad_tickets_and_private_urls(self):
        self.assertEqual(post(self.base+'/upload/1.bad', poster_bytes())[0], 403)
        _, body = self.tool('edit_poster', {'path': '/etc/hostname', 'manifest': MANIFEST})
        self.assertIn('does not read server paths', body['error']['message'])
        _, body = self.tool('edit_poster', {'imageUrl': 'http://127.0.0.1:9/x.png', 'manifest': MANIFEST})
        self.assertIn('public host', body['error']['message'])
        _, body = self.tool('edit_poster', {'uploadId': 'a'*24, 'manifest': MANIFEST})
        self.assertIn('expired', body['error']['message'])

    def test_editor_link_without_upload_then_person_picks_the_file(self):
        half = {'paper': [5, 190], 'texts': [{'box': [15, 145, 100, 172], 'text': 'OLD', 'align': 'left'}],
                'photos': [{'polygon': [[10, 20], [140, 20], [140, 100], [10, 100]]}]}
        _, body = self.tool('edit_poster', {'manifest': half, 'imageSize': [150, 200]})
        link = json.loads(body['result']['content'][0]['text'])['editorUrl']
        self.assertTrue(link.startswith(self.base+'/e/'))
        pid = link.split('/e/')[1].split('?')[0]
        key = link.split('k=')[1]
        with urllib.request.urlopen(f'{self.base}/api/document?id={pid}&token={key}') as response:
            self.assertEqual(json.loads(response.read()), {'pending': True})
        self.assertEqual(post(f'{self.base}/api/pending?id={pid}&token=wrong', poster_bytes())[0], 403)
        status, raw = post(f'{self.base}/api/pending?id={pid}&token={key}', poster_bytes())
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        document = result['document']
        self.assertEqual((document['width'], document['height']), (300, 400))
        self.assertEqual(len(document['layers']), 1)
        # imageSize was half the real size, so the text box was scaled up 2x
        self.assertAlmostEqual(document['layers'][0]['x'], 30, delta=12)
        with urllib.request.urlopen(f"{self.base}/api/document?id={document['id']}&token={result['token']}") as response:
            self.assertEqual(json.loads(response.read())['id'], document['id'])

    def test_in_chat_view_is_offered(self):
        _, body = rpc(self.base, 'tools/list', key='k1')
        tool = [t for t in body['result']['tools'] if t['name'] == 'edit_poster'][0]
        self.assertEqual(tool['_meta']['ui']['resourceUri'], 'ui://hooimgedit/editor')
        _, body = rpc(self.base, 'resources/read', {'uri': 'ui://hooimgedit/editor'}, key='k1')
        content = body['result']['contents'][0]
        self.assertEqual(content['mimeType'], 'text/html;profile=mcp-app')
        self.assertIn(self.base, content['_meta']['ui']['csp']['frameDomains'])
        self.assertIn('ui/initialize', content['text'])

    def test_direct_upload_then_link_opens_finished_layers(self):
        _, body = self.tool('edit_poster', {'manifest': MANIFEST})
        out = json.loads(body['result']['content'][0]['text'])
        self.assertIn('/api/pending?id=', out['directUploadUrl'])
        status, raw = post(out['directUploadUrl'], poster_bytes())
        self.assertEqual(status, 200, raw)
        document_id = json.loads(raw)['documentId']
        class NoFollow(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            urllib.request.build_opener(NoFollow).open(out['editorUrl'])
        except urllib.error.HTTPError as error:
            self.assertEqual(error.code, 302)
            self.assertIn('id='+document_id, error.headers['Location'])

    def test_file_object_and_broken_file_reference(self):
        os.environ['HOOIMGEDIT_ALLOW_PRIVATE_URLS'] = '1'
        handler = type('H', (SimpleHTTPRequestHandler,), {'log_message': lambda *a: None})
        folder = tempfile.mkdtemp()
        Path(folder, 'p.png').write_bytes(poster_bytes())
        web = ThreadingHTTPServer(('127.0.0.1', 0), lambda *a, **k: handler(*a, directory=folder, **k))
        threading.Thread(target=web.serve_forever, daemon=True).start()
        ref = {'download_url': f'http://127.0.0.1:{web.server_port}/p.png', 'file_id': 'file_1'}
        _, body = self.tool('edit_poster', {'manifest': MANIFEST, 'image': ref})
        self.assertIn('textLayers', body['result']['content'][0]['text'])
        _, body = self.tool('edit_poster', {'manifest': MANIFEST, 'image': 'chat_upload'})   # mobile app sends a bare string
        self.assertIn('editorUrl', body['result']['content'][0]['text'])
        self.assertIn('waiting', body['result']['content'][0]['text'])
        web.shutdown()

    def test_key_in_url_and_instructions(self):
        status, body = rpc(self.base, 'initialize', key='k1')
        self.assertIn('edit_poster', body['result']['instructions'])
        self.assertEqual(rpc(self.base, 'ping')[0], 401)
        request = urllib.request.Request(self.base+'/mcp/k1', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}).encode(), method='POST')
        with urllib.request.urlopen(request) as response:
            self.assertEqual(response.status, 200)
        self.assertEqual(post(self.base+'/mcp/wrong', b'{}')[0], 401)
        _, body = rpc(self.base, 'tools/list', key='k1')
        tool = [x for x in body['result']['tools'] if x['name'] == 'edit_poster'][0]
        self.assertEqual(tool['_meta']['openai/fileParams'], ['image', 'photos'])

    def test_server_paths_are_refused(self):
        bad = {'texts': [], 'photos': [{'polygon': [[20, 40], [280, 40], [280, 200], [20, 200]], 'image': '/etc/passwd'}]}
        _, body = self.tool('edit_poster', {'manifest': bad})
        self.assertIn('error', body)

    def test_bad_shapes_are_reported_to_the_assistant(self):
        for bad, text in [({'paper': [1, 2, 3], 'texts': []}, 'paper'), ({'texts': [{'box': [1, 2, 3]}]}, 'texts[0].box'),
                          ({'photos': [{'polygon': [[1, 2]]}]}, 'polygon')]:
            _, body = self.tool('edit_poster', {'manifest': bad})
            self.assertIn(text, body['error']['message'])
        self.assertEqual(remote.check_shapes({'paper': [0, 0, 10, 20]})['paper'], [5, 10])

    def test_scale_manifest(self):
        scaled = remote.scale_manifest({'paper': [10, 20], 'texts': [{'box': [1, 2, 3, 4]}],
                                        'photos': [{'polygon': [[1, 1], [2, 2]]}]}, [100, 100], [200, 300])
        self.assertEqual(scaled['paper'], [20, 60])
        self.assertEqual(scaled['texts'][0]['box'], [2, 6, 6, 12])
        self.assertEqual(scaled['photos'][0]['polygon'], [[2, 3], [4, 6]])

    def test_not_an_image_and_unsupported_manifest(self):
        _, body = self.tool('create_upload', {})
        url = json.loads(body['result']['content'][0]['text'])['uploadUrl']
        status, raw = post(url, b'not an image')
        self.assertEqual(status, 400)
        upload_id = remote.store_image(poster_bytes())
        _, body = self.tool('edit_poster', {'uploadId': upload_id, 'manifest': {'background': '/etc/passwd'}})
        self.assertIn('server paths are never read', body['error']['message'])

    def test_image_url(self):
        os.environ['HOOIMGEDIT_ALLOW_PRIVATE_URLS'] = '1'
        folder = Path(self.tmp.name)/'pub'
        folder.mkdir()
        (folder/'p.png').write_bytes(poster_bytes())
        handler = lambda *a, **k: SimpleHTTPRequestHandler(*a, directory=str(folder), **k)
        host = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=host.serve_forever, daemon=True).start()
        try:
            _, body = self.tool('edit_poster', {'imageUrl': f'http://127.0.0.1:{host.server_port}/p.png', 'manifest': MANIFEST})
            self.assertEqual(json.loads(body['result']['content'][0]['text'])['textLayers'], 1)
        finally:
            host.shutdown()
            host.server_close()


if __name__ == '__main__':
    unittest.main()


class PageCommandTest(unittest.TestCase):
    def test_page_writes_self_contained_html(self):
        import io, contextlib
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as t:
            old, service.DATA = service.DATA, Path(t)
            try:
                img = Path(t)/'p.png'; pic = Image.new('RGB', (300, 400), '#ddd'); ImageDraw.Draw(pic).rectangle([40, 300, 190, 335], fill='black'); pic.save(img)
                m = Path(t)/'m.json'; m.write_text(json.dumps({'paper': [10, 380], 'texts': [{'box': [30, 290, 200, 345], 'text': 'OLD'}]}))
                out = Path(t)/'o.html'
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    service.main(['page', str(img), str(m), '-o', str(out), '--image-size', '300', '400'])
                self.assertTrue(out.exists(), buf.getvalue())
                html = out.read_text()
                self.assertIn('window.__HOO_DOC=', html); self.assertIn('OLD', html)
            finally:
                service.DATA = old


class PastedQrTest(unittest.TestCase):
    def test_pasted_qr_still_scans(self):
        try:
            import qrcode, cv2, numpy as np
        except ImportError:
            self.skipTest('qrcode not installed')
        import json, subprocess, sys, tempfile
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            qrcode.make('https://example.com/x1', border=4).convert('RGB').resize((240, 240)).save(tmp/'qr.png')
            cv2.imwrite(str(tmp/'poster.png'), np.full((960, 720, 3), (180, 150, 110), 'uint8'))
            (tmp/'m.json').write_text(json.dumps({'photos': [{'polygon': [[400, 700], [640, 700], [640, 940], [400, 940]], 'image': str(tmp/'qr.png'), 'band': 0}]}))
            subprocess.run([sys.executable, str(root/'hoo.py'), 'recompose', str(tmp/'poster.png'), str(tmp/'m.json'), '-o', str(tmp/'out.png')], check=True, capture_output=True)
            value, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(tmp/'out.png')))
            self.assertEqual(value, 'https://example.com/x1')


class SkillFrontmatterTest(unittest.TestCase):
    """Installers (npx skills add, gh skill install) reject a SKILL.md whose front matter is not valid YAML."""
    def test_every_skill_md_has_valid_yaml_and_matching_name(self):
        try:
            import yaml
        except ImportError:
            self.skipTest('PyYAML not installed')
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        found = [p for p in root.rglob('SKILL.md') if not {'build', '.git', 'node_modules'} & set(p.parts)]
        self.assertTrue(found)
        for path in found:
            front = path.read_text(encoding='utf-8').split('---')[1]
            data = yaml.safe_load(front)
            self.assertEqual(data['name'], path.parent.name, path)
            self.assertTrue(0 < len(data['description']) <= 1024, path)
            self.assertRegex(data['name'], r'^[a-z0-9]+(-[a-z0-9]+)*$')
            self.assertLessEqual(len(data['name']), 64)
            self.assertLessEqual(len(data.get('compatibility', '')), 500)
            allowed = {'name', 'description', 'license', 'compatibility', 'metadata', 'allowed-tools'}
            self.assertFalse(set(data) - allowed, path)
            for value in (data.get('metadata') or {}).values():
                self.assertIsInstance(value, str)   # spec: metadata maps strings to strings


class ElementsTest(unittest.TestCase):
    """The general `elements` list: the AI names things freely and picks an action; nothing is typed by class."""
    def make_image(self):
        import numpy as np
        import cv2
        img = np.full((300, 400, 3), (200, 220, 235), np.uint8)
        cv2.rectangle(img, (0, 220), (399, 299), (90, 140, 90), -1)              # ground
        cv2.circle(img, (110, 150), 45, (30, 60, 200), -1)                      # "an animal", red in BGR
        cv2.putText(img, 'HELLO', (200, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (40, 40, 40), 4)
        return img

    def test_elements_become_classic_groups(self):
        from hooimgedit.recompose import normalize_manifest, ManifestError
        out = normalize_manifest({'elements': [
            {'label': 'title', 'action': 'text', 'box': [1, 2, 30, 40], 'text': 'Hi'},
            {'label': 'photo', 'action': 'image', 'box': [0, 0, 10, 10]},
            {'label': 'cat', 'action': 'cutout', 'box': [5, 5, 50, 50]},
            {'label': 'hand-drawn title', 'action': 'text', 'stylised': True, 'box': [60, 60, 90, 90]},
            {'label': 'rest', 'action': 'background'}]})
        self.assertEqual(len(out['texts']), 1)
        self.assertEqual(out['photos'][0]['polygon'], [[0, 0], [10, 0], [10, 10], [0, 10]])
        self.assertEqual([c['label'] for c in out['cutouts']], ['cat', 'hand-drawn title'])
        self.assertTrue(out['notes'])
        self.assertIs(normalize_manifest(out), out)                              # idempotent
        with self.assertRaises(ManifestError):
            normalize_manifest({'elements': [{'label': 'x', 'action': 'dance', 'box': [0, 0, 1, 1]}]})

    def test_a_cutout_lifts_out_and_the_spot_is_filled(self):
        import cv2
        import numpy as np
        from hooimgedit.recompose import build_layers
        from hooimgedit.render import find_font, render_document
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'p.png')
            cv2.imwrite(path, self.make_image())
            doc = build_layers(path, {'elements': [{'label': 'red animal', 'action': 'cutout', 'box': [55, 95, 165, 205]}]}, tmp, find_font)
            frame = doc['imageFrames'][0]
            self.assertEqual(frame['label'], 'red animal')
            self.assertIn('alphaMask', frame)
            self.assertIn('patch', frame)
            frame['changed'] = True                                              # the person drags it to the right
            frame['x'] += 220
            png, _ = render_document(doc)
            out = cv2.imdecode(np.frombuffer(png, 'uint8'), cv2.IMREAD_COLOR)
            self.assertLess(abs(int(out[150, 110, 2])-int(out[150, 110, 0])), 60)  # old spot: no longer red, backdrop instead
            self.assertGreater(int(out[150, 330, 2]), 150)                       # new spot: the red thing is there


class UnchangedLinesTest(unittest.TestCase):
    def test_recompose_leaves_unchanged_lines_alone(self):
        import cv2
        import numpy as np
        from hooimgedit.recompose import recompose
        img = np.full((200, 400, 3), (230, 240, 250), np.uint8)
        cv2.putText(img, 'ONE', (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (30, 40, 160), 5)
        cv2.putText(img, 'TWO', (20, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (30, 40, 160), 5)
        with tempfile.TemporaryDirectory() as tmp:
            src, out = os.path.join(tmp, 's.png'), os.path.join(tmp, 'o.png')
            cv2.imwrite(src, img)
            manifest = {'texts': [{'box': [10, 15, 150, 75], 'text': 'ONE'},
                                  {'box': [10, 105, 150, 165], 'text': 'NEW', 'changed': True}]}
            from hooimgedit.render import find_font
            png, report = recompose(src, manifest, tmp, find_font)
            self.assertEqual([x['text'] for x in report['texts']], ['NEW'])
            result = cv2.imdecode(np.frombuffer(png, 'uint8'), cv2.IMREAD_COLOR)
            self.assertTrue((result[15:75, 10:150] == img[15:75, 10:150]).all())   # the untouched line is byte-identical


class KeepWithBoxTest(unittest.TestCase):
    def test_keep_with_a_box_becomes_a_layer_and_without_a_box_is_ignored(self):
        from hooimgedit.recompose import normalize_manifest
        out = normalize_manifest({'elements': [{'label': 'doodle', 'action': 'keep', 'box': [1, 1, 20, 20]},
                                               {'label': 'plan note', 'action': 'keep'}]})
        self.assertEqual([c['label'] for c in out['cutouts']], ['doodle'])


class NoForegroundSeedTest(unittest.TestCase):
    def test_box_the_model_sees_nothing_in_does_not_abort(self):
        import numpy as np
        from hooimgedit.recompose import extract_subjects
        img = np.full((300, 400, 3), 200, np.uint8)
        img[100:200, 100:300] = (40, 90, 40)
        prior = np.zeros((300, 400), np.float32)
        prior[10:60, 10:60] = 1.0                      # the model only finds something elsewhere
        mask = extract_subjects(img, [{'box': [100, 100, 300, 200], 'mode': 'auto'}], prior)
        self.assertEqual(mask.shape, (300, 400))


class NoTextNoteTest(RemoteTest):
    def test_no_text_is_a_note_not_a_refusal(self):
        upload_id = remote.store_image(poster_bytes())
        photos_only = {'photos': [{'polygon': [[20, 40], [280, 40], [280, 200], [20, 200]]}]}
        _, body = self.tool('edit_poster', {'uploadId': upload_id, 'manifest': photos_only})
        result = json.loads(body['result']['content'][0]['text'])
        self.assertEqual(result['textLayers'], 0)
        self.assertIn('note', result)
        doc = service.read_doc(result['documentId'])
        self.assertGreaterEqual(len(doc['originalPalette']), 2)      # palette comes from the picture


class RecomposeToolTest(RemoteTest):
    def test_finished_png_comes_back_as_a_link(self):
        from PIL import Image
        upload_id = remote.store_image(poster_bytes())
        photo_id = remote.store_image(poster_bytes())
        manifest = {'elements': [{'label': 'title', 'action': 'text', 'box': [20, 20, 200, 60], 'text': 'NEW', 'changed': True}],
                    'photos': [{'polygon': [[20, 80], [280, 80], [280, 200], [20, 200]], 'image': 'attachment:1'}]}
        document, out_id, target = remote.make_poster(upload_id, remote.clean_manifest(manifest, recompose=True), [300, 300], [photo_id])
        self.assertTrue(document['layers'] and document['imageFrames'])      # the same layers the editor opens
        self.assertTrue(target.is_file())
        with Image.open(target) as picture:
            self.assertEqual(picture.format, 'PNG')

    def test_unknown_attachment_is_a_readable_error(self):
        upload_id = remote.store_image(poster_bytes())
        manifest = {'photos': [{'polygon': [[20, 80], [280, 80], [280, 200], [20, 200]], 'image': 'attachment:3'}]}
        with self.assertRaises(ValueError):
            remote.make_poster(upload_id, remote.clean_manifest(manifest, recompose=True), None, [])


class ToolListTest(unittest.TestCase):
    def test_recompose_poster_is_listed(self):
        names = [t['name'] for t in remote.TOOLS]
        self.assertEqual(names, ['create_upload', 'edit_poster'])



class DeferredEditorTest(unittest.TestCase):
    """The hosted service returns the finished picture first and builds the full editor layers right after."""

    def test_picture_first_editor_after(self):
        import os, time
        os.environ['HOOIMGEDIT_DEFER_EDITOR'] = '1'
        try:
            upload_id = remote.store_image(poster_bytes())
            manifest = {'elements': [{'label': 'old', 'action': 'text', 'box': [30, 290, 200, 345], 'text': 'NEW', 'changed': True},
                                     {'label': 'sky', 'action': 'cutout', 'box': [20, 40, 280, 200]}]}
            result = remote.call_tool('edit_poster', {'uploadId': upload_id, 'manifest': manifest}, 'http://x')
            self.assertIn('/out/', result['imageUrl'])
            self.assertEqual((result['textLayers'], result['cutoutLayers']), (1, 1))      # counted from the inventory while the layers are built
            doc_id = result['documentId']
            for _ in range(400):
                if service.doc_path(doc_id).is_file():
                    break
                time.sleep(0.1)
            self.assertTrue(service.doc_path(doc_id).is_file(), remote.building_path(doc_id).read_text() if remote.building_path(doc_id).is_file() else 'no document, no marker')
            document = service.read_doc(doc_id)
            self.assertEqual(len(document['layers']), 1)
            self.assertTrue(any(f.get('kind') == 'cutout' for f in document['imageFrames']))      # the editor has every layer, not only the changed ones
        finally:
            os.environ.pop('HOOIMGEDIT_DEFER_EDITOR', None)


class HostModelTolerationTest(unittest.TestCase):
    def test_unknown_keys_are_dropped_and_uploadid_object_accepted(self):
        from hooimgedit.remote import clean_manifest, check_images
        manifest = clean_manifest({'instructions': 'compose it', 'photos': [{'polygon': [[0, 0], [10, 0], [10, 10], [0, 10]], 'image': {'uploadId': 'a'*24}}]}, recompose=True)
        self.assertNotIn('instructions', manifest)
        check_images(manifest)
        self.assertEqual(manifest['photos'][0]['image'], 'a'*24)
