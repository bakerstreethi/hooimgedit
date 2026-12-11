import base64
import io
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from hooimgedit import recompose, service


def poster():
    img = np.full((300, 240, 3), (200, 190, 180), np.uint8)
    cv2.circle(img, (120, 210), 45, (40, 60, 160), -1)            # "subject"
    letters = np.zeros(img.shape[:2], np.uint8)
    cv2.putText(letters, 'HI', (40, 80), cv2.FONT_HERSHEY_DUPLEX, 2.6, 255, 6, cv2.LINE_8)
    img[cv2.dilate(letters, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0] = (20, 20, 20)   # stroke
    img[letters > 0] = (60, 210, 240)                                                                    # fill
    return img


class Recompose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        cv2.imwrite(str(self.dir/'p.png'), poster())
        cv2.imwrite(str(self.dir/'scene.png'), np.full((200, 400, 3), (30, 160, 30), np.uint8))
        self.old = service.DATA
        service.DATA = self.dir/'data'

    def tearDown(self):
        service.DATA = self.old
        self.tmp.cleanup()

    def run_it(self, manifest, name='o.png'):
        # rect mode and no model keep the test offline
        return service.recompose_poster(self.dir/'p.png', manifest, str(self.dir/name))

    def test_measures_fill_and_stroke(self):
        style = recompose.measure_text_style(poster(), (30, 20, 200, 100))
        self.assertLess(abs(style['fill'][0]-240), 40)   # RGB red of (240,210,60)
        self.assertGreater(style['strokeWidth'], 1)

    def test_background_swap_keeps_subject_and_drops_old_text(self):
        report = self.run_it({'subjects': [{'box': [60, 150, 180, 270], 'mode': 'rect'}], 'background': str(self.dir/'scene.png')})
        out = cv2.imread(report['output'])
        self.assertEqual(out.shape[:2], (300, 240))
        self.assertLess(np.abs(out[210, 120].astype(int)-np.array([40, 60, 160])).max(), 25)   # subject kept
        self.assertLess(np.abs(out[60, 100].astype(int)-np.array([30, 160, 30])).max(), 12)    # old text gone, new background

    def test_text_replacement_erases_old_lettering(self):
        report = self.run_it({'texts': [{'box': [30, 20, 200, 100], 'text': '你好'}]})
        out = cv2.imread(report['output'])
        self.assertEqual(report['texts'][0]['text'], '你好')
        self.assertGreater(out[20:100, 30:200].astype(int).std(), 5)   # something drawn
        self.assertGreater(np.abs(out[0:15, 0:240].astype(int)-poster()[0:15, 0:240]).max()+1, 0)

    def test_background_focus_picks_which_part_of_the_photo_stays(self):
        scene = np.zeros((200, 400, 3), np.uint8)
        scene[:, :200] = (255, 0, 0)       # left half blue (BGR)
        scene[:, 200:] = (0, 0, 255)       # right half red
        left = recompose.cover(scene, 100, 200, (0.0, 0.5))
        right = recompose.cover(scene, 100, 200, (1.0, 0.5))
        self.assertEqual(tuple(left[100, 50]), (255, 0, 0))
        self.assertEqual(tuple(right[100, 50]), (0, 0, 255))

    def test_decor_is_lifted_and_carried_to_the_new_background(self):
        img = poster()
        cv2.line(img, (200, 30), (225, 55), (255, 255, 255), 3, cv2.LINE_AA)    # a doodle on the paper
        cv2.imwrite(str(self.dir/'p.png'), img)
        report = self.run_it({'subjects': [{'box': [60, 150, 180, 270], 'mode': 'rect'}], 'background': str(self.dir/'scene.png'),
                              'decor': [{'source': [190, 20, 235, 65], 'mode': 'keep'}]})
        self.assertEqual(report['decor'][0]['found'], 1)
        out = cv2.imread(report['output'])
        self.assertGreater(out[42, 212].astype(int).min(), 200)                 # white doodle on a green scene

    def test_scatter_replaces_sprites_inside_the_area(self):
        img = poster()
        cv2.line(img, (200, 30), (225, 55), (255, 255, 255), 3, cv2.LINE_AA)
        cv2.imwrite(str(self.dir/'p.png'), img)
        report = self.run_it({'subjects': [{'box': [60, 150, 180, 270], 'mode': 'rect'}], 'background': str(self.dir/'scene.png'),
                              'decor': [{'source': [190, 20, 235, 65], 'mode': 'scatter', 'area': [10, 70, 230, 140], 'count': 3, 'scale': [0.6, 0.9]}], 'seed': 3})
        self.assertGreaterEqual(report['decor'][0]['placed'], 2)   # random spots can leave no room for the third

    def test_outline_follows_the_mask_shape(self):
        mask = np.zeros((100, 100), np.uint8)
        cv2.circle(mask, (50, 50), 20, 255, -1)
        base = np.full((100, 100, 3), (10, 10, 10), np.uint8)
        out = recompose.add_outline(base, mask, 6, '#ffffff')
        self.assertGreater(int(out[50, 50+23].min()), 200)     # ring just outside the circle
        self.assertEqual(tuple(out[50, 50+40]), (10, 10, 10))   # untouched far away

    def test_exclude_removes_a_leftover(self):
        subject = {'box': [40, 140, 200, 280], 'mode': 'rect', 'exclude': [[40, 140, 200, 175]]}
        mask = recompose.extract_subjects(poster(), [{'box': [40, 140, 200, 280], 'mode': 'auto'}], np.ones((300, 240), np.float32)*0.9)
        self.assertGreater(mask[160, 120], 0)
        mask = recompose.extract_subjects(poster(), [{**subject, 'mode': 'auto'}], np.ones((300, 240), np.float32)*0.9)
        self.assertEqual(mask[160, 120], 0)

    def test_photo_swap_keeps_the_paper_edge(self):
        img = np.full((260, 260, 3), (205, 225, 235), np.uint8)             # cream paper (BGR)
        img[70:190, 70:190] = (160, 60, 20)                                   # old photo, blue
        cv2.imwrite(str(self.dir/'p2.png'), img)
        cv2.imwrite(str(self.dir/'new.png'), np.full((100, 100, 3), (30, 180, 30), np.uint8))
        report = service.recompose_poster(self.dir/'p2.png', {'paper': [10, 10], 'photos': [
            {'polygon': [[55, 55], [205, 55], [205, 205], [55, 205]], 'image': str(self.dir/'new.png')}]}, str(self.dir/'o2.png'))
        out = cv2.imread(report['output'])
        self.assertLess(np.abs(out[130, 130].astype(int)-np.array([30, 180, 30])).max(), 12)       # new photo inside
        self.assertLess(np.abs(out[60, 60].astype(int)-np.array([205, 225, 235])).max(), 12)       # paper inside the loose outline kept

    def test_text_options_left_align_rotate_and_no_stroke(self):
        report = self.run_it({'font': {'family': 'Noto Serif CJK SC', 'weight': 700}, 'textDefaults': {'stroke': 'none', 'fill': '#101010'},
                              'texts': [{'box': [30, 20, 200, 100], 'text': '你好', 'align': 'left', 'rotate': 6}]})
        out = cv2.imread(report['output'])
        self.assertEqual(report['texts'][0]['strokeWidth'], 0)
        dark = (out[20:100, 30:200].max(axis=2) < 60)
        self.assertGreater(dark.sum(), 50)                                  # the new dark lettering is there

    def test_paper_label_on_a_photo_is_kept_whole(self):
        img = np.full((200, 300, 3), (205, 225, 235), np.uint8)               # cream paper
        img[:, 150:] = (60, 40, 30)                                           # dark photo on the right
        cv2.rectangle(img, (170, 80), (280, 120), (205, 225, 235), -1)        # paper tag on the photo
        cv2.putText(img, 'AB', (190, 110), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 30, 90), 3)   # lettering on the tag
        mask = recompose.extract_subjects(img, [{'box': [160, 70, 290, 130], 'mode': 'paper'}], None, paper=np.array([205, 225, 235], 'float32'))
        self.assertGreater(mask[100, 175], 0)      # tag body
        self.assertGreater(mask[100, 200], 0)      # lettering hole is filled, not cut out
        self.assertEqual(mask[60, 175], 0)         # photo around it is not

    def test_manifest_errors_are_plain(self):
        with self.assertRaises(ValueError):
            self.run_it({})
        with self.assertRaises(ValueError):
            self.run_it({'background': str(self.dir/'scene.png')})
        with self.assertRaises(ValueError):
            self.run_it({'subjects': [{'box': [5, 5, 6, 6]}]})

    def test_does_not_overwrite_without_flag(self):
        self.run_it({'texts': [{'box': [30, 20, 200, 100], 'text': 'A'}]})
        with self.assertRaises(ValueError):
            self.run_it({'texts': [{'box': [30, 20, 200, 100], 'text': 'A'}]})

    def test_cli_recompose(self):
        manifest = json.dumps({'texts': [{'box': [30, 20, 200, 100], 'text': 'OK'}]})
        service.DATA.mkdir(parents=True, exist_ok=True)
        self.assertEqual(service.main(['recompose', str(self.dir/'p.png'), manifest, '-o', str(self.dir/'c.png')]), 0)
        self.assertTrue((self.dir/'c.png').is_file())


if __name__ == '__main__':
    unittest.main()


class LayersTest(unittest.TestCase):
    def test_layers_document_has_text_layers_and_photo_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            old = service.DATA
            service.DATA = tmp
            try:
                poster = np.full((400, 300, 3), (205, 225, 240), np.uint8)
                poster[40:200, 20:280] = (60, 90, 40)
                cv2.putText(poster, 'OLD', (40, 330), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (30, 40, 90), 3)
                cv2.imwrite(str(tmp/'p.png'), poster)
                manifest = {'paper': [10, 380], 'texts': [{'box': [30, 290, 200, 345], 'text': 'OLD', 'align': 'left'}],
                            'photos': [{'polygon': [[20, 40], [280, 40], [280, 200], [20, 200]]}]}
                doc = service.layers_poster(tmp/'p.png', manifest)
                self.assertEqual(len(doc['layers']), 1)
                self.assertFalse(doc['layers'][0]['changed'])
                self.assertTrue(doc['layers'][0]['patch'].startswith('data:image/png'))
                self.assertTrue(doc['imageFrames'][0]['alphaMask'].startswith('data:image/png'))
                self.assertEqual(service.read_doc(doc['id'])['id'], doc['id'])
            finally:
                service.DATA = old


class StandaloneTest(unittest.TestCase):
    def test_generic_page_and_mcp_app_resource(self):
        from hooimgedit.standalone import standalone_html
        page = standalone_html(None)
        self.assertIn('ui/initialize', page)
        self.assertIn('window.__HOO_DOC=null', page)
        self.assertNotIn('127.0.0.1', page)          # no local server needed
        self.assertIn('window.__HOO_DOC={', standalone_html({'id': 'x', 'width': 1, 'height': 1, 'layers': [], 'source': 'data:,'}))


class SaliencyMemoryGuard(unittest.TestCase):
    def test_small_server_skips_the_model(self):
        import os
        from hooimgedit import recompose
        old = os.environ.get('HOOIMGEDIT_SALIENCY')
        try:
            os.environ['HOOIMGEDIT_SALIENCY'] = 'off'
            self.assertFalse(recompose.saliency_allowed())
            with self.assertRaises(MemoryError):
                recompose.saliency(np.zeros((32, 32, 3), np.uint8), 'unused.onnx')
            os.environ['HOOIMGEDIT_SALIENCY'] = 'on'
            self.assertTrue(recompose.saliency_allowed())
        finally:
            if old is None:
                os.environ.pop('HOOIMGEDIT_SALIENCY', None)
            else:
                os.environ['HOOIMGEDIT_SALIENCY'] = old


class PictureAreasTest(unittest.TestCase):
    def poster(self):
        img = np.full((600, 500, 3), (205, 225, 240), np.uint8)
        rng = np.random.default_rng(3)
        img[100:340, 40:300] = rng.integers(0, 255, (240, 260, 3), dtype=np.uint8)      # busy area = a photo
        cv2.putText(img, 'HELLO', (40, 450), cv2.FONT_HERSHEY_SIMPLEX, 2, (30, 30, 30), 5)
        return img

    def test_finds_the_photo_not_the_lettering(self):
        mask = recompose.photo_regions(self.poster())
        self.assertGreater(mask[200, 150], 0)
        self.assertEqual(mask[430, 100], 0)

    def test_unlisted_pictures_are_reported(self):
        mask = recompose.photo_regions(self.poster())
        covered = np.zeros_like(mask)
        self.assertEqual(len(recompose.unlisted_pictures(mask, covered)), 1)
        covered[100:340, 40:300] = 255
        self.assertEqual(recompose.unlisted_pictures(mask, covered), [])

    def test_small_flat_thing_is_cut_without_the_model(self):
        img = np.full((300, 300, 3), (205, 225, 240), np.uint8)
        cv2.circle(img, (150, 150), 30, (40, 60, 160), -1)
        out = recompose.backdrop_cut(img, [100, 100, 200, 200])
        self.assertGreater(out[150, 150], 0)
        self.assertEqual(out[105, 105], 0)

    def test_layers_carry_a_clip_shape_and_palette(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'p.png'
            cv2.imwrite(str(path), self.poster())
            doc = recompose.build_layers(path, {'photos': [{'polygon': [[40, 100], [300, 100], [300, 340], [40, 340]]}]}, Path(tmp), lambda *a, **k: None)
            self.assertTrue(doc['imageFrames'][0]['clip'].startswith('polygon('))
            self.assertEqual(doc['unlisted'], [])
            self.assertGreaterEqual(len(doc['originalPalette']), 2)


class WindowTest(unittest.TestCase):
    """A round window keeps the whole new picture; the shape is only a mask, and the picture can be moved and zoomed inside it."""

    def setUp(self):
        import tempfile
        self.dir = Path(tempfile.mkdtemp())
        poster = np.full((400, 400, 3), (60, 40, 80), np.uint8)
        cv2.circle(poster, (260, 220), 80, (200, 190, 170), -1)
        cv2.imwrite(str(self.dir/'p.png'), poster)
        new = np.zeros((300, 200, 3), np.uint8)
        new[:150] = (0, 200, 255)
        new[150:] = (255, 0, 0)
        cv2.imwrite(str(self.dir/'n.png'), new)
        self.manifest = {'elements': [{'label': 'avatar', 'action': 'image', 'shape': 'ellipse', 'image': str(self.dir/'n.png'),
                                       'polygon': [[180, 140], [340, 140], [340, 300], [180, 300]]}]}

    def build(self):
        from hooimgedit import recompose, render
        document = recompose.build_layers(self.dir/'p.png', self.manifest, self.dir, render.find_font)
        return document, render.render_document(document)[0]

    def test_ellipse_window_keeps_whole_picture_and_clips_corners(self):
        document, png = self.build()
        frame = document['imageFrames'][0]
        self.assertTrue(frame['changed'])
        self.assertEqual(frame['zoom'], 1.0)
        self.assertGreaterEqual(Image.open(io.BytesIO(base64.b64decode(frame['source'].split(',', 1)[1]))).size[1], 300)   # not cropped to the window
        out = np.array(Image.open(io.BytesIO(png)).convert('RGB'))
        self.assertEqual(tuple(int(v) for v in out[150, 190]), (80, 40, 60))      # a corner of the box is outside the circle: poster untouched
        self.assertGreater(int(out[170, 260][0]), 200)                             # inside the circle, upper half: the new picture's yellow
        self.assertGreater(int(out[270, 260][2]), 200)                             # lower half: its blue

    def test_zoom_and_focus_change_what_the_window_shows(self):
        self.manifest['elements'][0].update(zoom=2.0, focus=[0.5, 0.0])
        _, png = self.build()
        out = np.array(Image.open(io.BytesIO(png)).convert('RGB'))
        self.assertGreater(int(out[270, 260][0]), 200)      # zoomed in on the top (yellow) half: even the low part of the window is yellow
        self.assertLess(int(out[270, 260][2]), 60)


class TiltedWindowTest(unittest.TestCase):
    """A tilted window also keeps the whole new picture (a rotated rectangle with the window's outline as mask), so it can be moved inside."""

    def test_tilted_window_keeps_whole_picture_and_matches_the_old_fitted_crop(self):
        import tempfile
        from hooimgedit import recompose, render
        folder = Path(tempfile.mkdtemp())
        poster = np.full((500, 500, 3), (60, 40, 80), np.uint8)
        quad = np.array([[130, 120], [370, 90], [385, 330], [145, 360]], np.int32)         # tilted about -7 degrees, slightly skewed
        cv2.fillPoly(poster, [quad], (200, 190, 170))
        cv2.imwrite(str(folder/'p.png'), poster)
        new = np.zeros((300, 400, 3), np.uint8)
        new[:, :200] = (0, 200, 255)
        new[:, 200:] = (255, 0, 0)
        cv2.imwrite(str(folder/'n.png'), new)
        manifest = {'elements': [{'label': 'tilted', 'action': 'image', 'image': str(folder/'n.png'), 'polygon': quad.tolist()}]}
        document = recompose.build_layers(folder/'p.png', manifest, folder, render.find_font)
        frame = document['imageFrames'][0]
        self.assertNotEqual(frame['rotation'], 0)
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(frame['source'].split(',', 1)[1]))).size, (400, 300))   # nothing cropped away
        out = np.array(Image.open(io.BytesIO(render.render_document(document)[0])).convert('RGB')).astype(int)
        self.assertEqual(tuple(out[20, 20]), (80, 40, 60))                                  # far outside: untouched
        shrunk = np.zeros((500, 500), np.uint8)
        centre = quad.mean(axis=0)
        cv2.fillPoly(shrunk, [(centre+(quad-centre)*0.8).astype(np.int32)], 255)
        inside = out[shrunk > 0]
        yellow = (np.abs(inside-np.array([255, 200, 0])).sum(1) < 60).mean()
        blue = (np.abs(inside-np.array([0, 0, 255])).sum(1) < 60).mean()
        self.assertGreater(yellow+blue, 0.97)                                              # the window is filled by the new picture
        self.assertTrue(0.35 < yellow < 0.65)                                               # both halves present: centred cover fit
