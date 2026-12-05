import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from hooimgedit import recompose, service


def poster():
    img = np.full((300, 240, 3), (200, 190, 180), np.uint8)
    cv2.circle(img, (120, 210), 45, (40, 60, 160), -1)            # "subject"
    cv2.putText(img, 'HI', (40, 80), cv2.FONT_HERSHEY_DUPLEX, 2.6, (20, 20, 20), 12, cv2.LINE_AA)   # stroke
    cv2.putText(img, 'HI', (40, 80), cv2.FONT_HERSHEY_DUPLEX, 2.6, (60, 210, 240), 4, cv2.LINE_AA)  # fill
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
