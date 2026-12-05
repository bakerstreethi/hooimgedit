"""Background mode: layer matching, headless rendering and the one-call edit flow."""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

from hooimgedit import render, service

ROOT = Path(__file__).resolve().parent.parent
HAS_FONT = render.find_font('sans-serif', 400, False) is not None


def png_url(image):
    out = io.BytesIO()
    image.save(out, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()


def make_doc(texts=('MAKE ROOM', 'FOR SLOW DAYS', 'WALK / REST')):
    layers = []
    for number, text in enumerate(texts):
        y = 20 + number*60
        layers.append({'id': f't{number}', 'type': 'text', 'text': text, 'x': 20, 'y': y, 'w': 220, 'h': 26,
                       'px': 20, 'py': y, 'pw': 220, 'ph': 26, 'patch': png_url(Image.new('RGB', (220, 26), 'white')),
                       'fs': 30, 'font': 'sans-serif', 'weight': 400, 'color': '#112233', 'fitScore': .8})
    return {'id': 'c'*24, 'revision': 1, 'width': 300, 'height': 220, 'updatedAt': 1,
            'source': png_url(Image.new('RGB', (300, 220), 'white')), 'layers': layers, 'imageFrames': []}


class JpegInput(unittest.TestCase):
    def test_jpeg_is_sent_to_the_engine_as_a_png_data_url(self):
        from unittest import mock
        out = io.BytesIO()
        Image.new('RGB', (40, 30), 'white').save(out, format='JPEG')
        raw = base64.b64encode(out.getvalue()).decode()
        self.assertTrue(raw.startswith('/9j/'))  # the bytes that used to be rejected as a "path"
        seen = {}
        def fake_run(cmd, input, **kwargs):
            seen['request'] = json.loads(input)
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({'source': 'data:image/png;base64,AA==', 'layers': [], 'imageFrames': []}), stderr='')
        with tempfile.TemporaryDirectory() as tmp:
            previous = service.DATA
            service.DATA = Path(tmp)
            try:
                with mock.patch.object(service.subprocess, 'run', fake_run):
                    service.analyze_bytes(raw)
            finally:
                service.DATA = previous
        self.assertTrue(seen['request']['imageBase64'].startswith('data:image/png;base64,'))


class Matching(unittest.TestCase):
    def test_exact_substring_and_approximate(self):
        doc = make_doc()
        self.assertEqual(service.find_layer(doc, 'make room')[1], 'exact')
        self.assertEqual(service.find_layer(doc, 'SLOW DAYS')[1], 'substring')
        self.assertEqual(service.find_layer(doc, 'MAKE ROM')[1], 'approximate')

    def test_ambiguous_and_missing_list_candidates(self):
        doc = make_doc(('SALE TODAY', 'SALE ENDS'))
        with self.assertRaises(service.EditError) as ctx:
            service.find_layer(doc, 'SALE')
        self.assertEqual({c['id'] for c in ctx.exception.candidates}, {'t0', 't1'})
        with self.assertRaises(service.EditError) as ctx:
            service.find_layer(doc, 'completely different words')
        self.assertEqual(len(ctx.exception.candidates), 2)

    def test_substring_replaces_only_the_matched_part(self):
        doc = make_doc()
        report = service.apply_edits(doc, [{'find': 'SLOW DAYS', 'replace': 'LAZY DAYS'}])
        self.assertEqual(doc['layers'][1]['text'], 'FOR LAZY DAYS')
        self.assertEqual(doc['layers'][1]['originalText'], 'FOR SLOW DAYS')
        self.assertTrue(doc['layers'][1]['changed'])
        self.assertEqual(report['changed'][0]['match'], 'substring')

    def test_layer_id_edit_and_unknown_layer(self):
        doc = make_doc()
        service.apply_edits(doc, [{'layer': 't0', 'text': 'NEW'}])
        self.assertEqual(doc['layers'][0]['text'], 'NEW')
        with self.assertRaises(service.EditError):
            service.apply_edits(doc, [{'layer': 'nope', 'text': 'x'}])


@unittest.skipUnless(HAS_FONT, 'no usable font installed')
class Rendering(unittest.TestCase):
    def test_unchanged_document_is_the_source(self):
        doc = make_doc()
        png, warnings = render.render_document(doc)
        self.assertEqual(Image.open(io.BytesIO(png)).convert('RGB').tobytes(), render.data_image(doc['source']).convert('RGB').tobytes())

    def test_changed_text_is_drawn_inside_its_box_only(self):
        doc = make_doc()
        service.apply_edits(doc, [{'layer': 't1', 'text': 'HELLO'}])
        image = Image.open(io.BytesIO(render.render_document(doc)[0])).convert('RGB')
        inside = image.crop((20, 80, 240, 106)).getcolors(1000)
        self.assertGreater(len(inside), 1, 'new text should leave ink in the layer box')
        self.assertEqual(image.crop((0, 0, 300, 70)).getcolors(10), [(300*70, (255, 255, 255))])

    def test_autofit_shrinks_long_text_and_warns(self):
        doc = make_doc()
        service.apply_edits(doc, [{'layer': 't0', 'text': 'A MUCH LONGER HEADLINE THAN THE BOX'}], autofit=True)
        warnings = render.render_document(doc)[1]
        self.assertTrue(any('t0' in w for w in warnings), warnings)

    def test_photo_frame_replacement(self):
        doc = make_doc()
        doc['imageFrames'] = [{'id': 'image-0', 'type': 'image', 'x': 100, 'y': 150, 'w': 80, 'h': 50, 'source': png_url(Image.new('RGB', (10, 10), 'white')),
                               'alphaMask': png_url(Image.new('RGBA', (80, 50), (255, 255, 255, 255))), 'patch': png_url(Image.new('RGBA', (80, 50), (255, 255, 255, 255))),
                               'px': 100, 'py': 150, 'pw': 80, 'ph': 50}]
        with tempfile.TemporaryDirectory() as tmp:
            photo = Path(tmp, 'red.png')
            Image.new('RGB', (40, 40), (200, 30, 30)).save(photo)
            service.apply_edits(doc, images=[{'frame': 'image-0', 'path': str(photo)}])
        image = Image.open(io.BytesIO(render.render_document(doc)[0])).convert('RGB')
        self.assertEqual(image.getpixel((140, 175)), (200, 30, 30))
        self.assertEqual(image.getpixel((10, 215)), (255, 255, 255))


@unittest.skipUnless(HAS_FONT, 'no usable font installed')
class Export(unittest.TestCase):
    def test_output_rules(self):
        doc = make_doc()
        with tempfile.TemporaryDirectory() as tmp:
            previous = service.DATA
            service.DATA = Path(tmp)
            try:
                with self.assertRaisesRegex(ValueError, '.png'):
                    service.export_document(doc, Path(tmp, 'x.jpg'))
                first = service.export_document(doc, Path(tmp, 'x.png'))
                self.assertTrue(Path(first['path']).exists())
                with self.assertRaisesRegex(ValueError, 'already exists'):
                    service.export_document(doc, Path(tmp, 'x.png'))
                self.assertTrue(service.export_document(doc, Path(tmp, 'x.png'), overwrite=True)['path'])
            finally:
                service.DATA = previous


@unittest.skipUnless(HAS_FONT and shutil.which('tesseract'), 'needs Tesseract and a font')
class CommandLine(unittest.TestCase):
    def test_edit_a_real_poster_without_a_browser(self):
        with tempfile.TemporaryDirectory() as data:
            output = Path(data, 'edited.png')
            env = {**os.environ, 'HOOIMGEDIT_DATA': data}
            result = subprocess.run([sys.executable, '-m', 'hooimgedit.service', 'edit', str(ROOT/'examples/slow-days.png'),
                                     '-r', 'MAKE ROOM', 'LAZY SUNDAYS', '-o', str(output)],
                                    capture_output=True, text=True, env=env, timeout=240, cwd=ROOT)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['changed'][0]['to'], 'LAZY SUNDAYS')
            before, after = Image.open(ROOT/'examples/slow-days.png').convert('RGB'), Image.open(output).convert('RGB')
            self.assertEqual(before.size, after.size)
            self.assertNotEqual(before.crop((40, 100, 500, 175)).tobytes(), after.crop((40, 100, 500, 175)).tobytes())
            self.assertEqual(before.crop((0, 300, 720, 960)).tobytes(), after.crop((0, 300, 720, 960)).tobytes())

    def test_unknown_text_fails_with_candidates(self):
        with tempfile.TemporaryDirectory() as data:
            result = subprocess.run([sys.executable, '-m', 'hooimgedit.service', 'edit', str(ROOT/'examples/slow-days.png'),
                                     '-r', 'THIS TEXT IS NOT ON THE POSTER', 'X'],
                                    capture_output=True, text=True, env={**os.environ, 'HOOIMGEDIT_DATA': data}, timeout=240, cwd=ROOT)
            self.assertEqual(result.returncode, 1)
            self.assertTrue(json.loads(result.stdout)['candidates'])


if __name__ == '__main__':
    unittest.main()
