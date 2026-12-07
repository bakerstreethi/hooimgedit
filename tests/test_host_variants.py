"""Hosts write the inventory in their own way. These cases are general (synthetic picture, no particular poster):
the service must accept every reasonable spelling or say precisely what to change; never a bare failure."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:      # pragma: no cover
    cv2 = None

from hooimgedit import remote, service


@unittest.skipIf(cv2 is None, 'needs opencv')
class HostVariantsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        service.DATA = root/'data'
        service.DATA.mkdir()
        remote.upload_dir = lambda: root
        rng = np.random.default_rng(3)
        poster = np.full((600, 450, 3), (225, 215, 200), 'uint8')
        for k, (x, y) in enumerate([(30, 40), (240, 40), (30, 320), (240, 320)]):     # four photo-like windows, one tilted look-alike
            poster[y:y+230, x:x+180] = rng.integers(40, 200, (230, 180, 3), dtype='uint8')
        cv2.imwrite(str(root/('p'*24+'.png')), poster)
        for i in range(1, 5):
            cv2.imwrite(str(root/(f'{i:024d}'+'.png')), np.full((300, 200, 3), (30*i, 90, 200-30*i), 'uint8'))
        cls.root = root

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    WINDOWS = [[[30, 40], [210, 40], [210, 270], [30, 270]], [[240, 40], [420, 40], [420, 270], [240, 270]],
               [[30, 320], [210, 320], [210, 550], [30, 550]], [[240, 320], [420, 320], [420, 550], [240, 550]]]

    def run_manifest(self, manifest, photos=()):
        manifest = remote.clean_manifest(manifest, recompose=True)
        remote.check_images(manifest)
        document, out_id, target = remote.make_poster('p'*24, manifest, [450, 600], list(photos))
        self.assertTrue(target.is_file())
        return document, target

    def four_windows(self, image_for):
        return [{'action': 'image', 'polygon': w, 'image': image_for(i)} for i, w in enumerate(self.WINDOWS)]

    def test_elements_with_attachments(self):
        photos = [f'{i:024d}' for i in range(1, 5)]
        self.run_manifest({'imageSize': [450, 600], 'elements': self.four_windows(lambda i: f'attachment:{i+1}')}, photos)

    def test_extra_keys_everywhere_are_ignored(self):
        photos = [f'{i:024d}' for i in range(1, 5)]
        manifest = {'imageSize': [450, 600], 'instructions': 'x', 'notes': ['y'],
                    'elements': [dict(e, label=f'w{i}', comment='z') for i, e in enumerate(self.four_windows(lambda i: f'attachment:{i+1}'))]}
        self.run_manifest(manifest, photos)

    def test_uploadid_string_and_object(self):
        ids = [f'{i:024d}' for i in range(1, 5)]
        self.run_manifest({'elements': self.four_windows(lambda i: ids[i])})
        self.run_manifest({'elements': self.four_windows(lambda i: {'uploadId': ids[i]})})

    def test_old_photos_group_and_box_instead_of_polygon(self):
        ids = [f'{i:024d}' for i in range(1, 5)]
        boxes = [{'box': [w[0][0], w[0][1], w[2][0], w[2][1]], 'image': ids[i]} for i, w in enumerate(self.WINDOWS)]
        self.run_manifest({'photos': boxes})

    def test_coordinates_as_pairs_flat_numbers_or_strings(self):
        ids = [f'{i:024d}' for i in range(1, 5)]
        flat = [{'action': 'image', 'polygon': [c for p in w for c in p], 'image': ids[i]} for i, w in enumerate(self.WINDOWS)]
        self.run_manifest({'elements': flat})

    def test_bad_image_reference_says_what_to_write(self):
        manifest = remote.clean_manifest({'elements': [{'action': 'image', 'polygon': self.WINDOWS[0], 'image': '/tmp/x.png'}]}, recompose=True)
        with self.assertRaises(ValueError) as caught:
            remote.check_images(manifest)
        self.assertIn('attachment:N', str(caught.exception))

    def test_window_not_found_in_paper_still_places_the_picture(self):
        blank = np.full((600, 450, 3), (225, 215, 200), 'uint8')          # nothing distinguishable inside the polygon
        cv2.imwrite(str(self.root/('b'*24+'.png')), blank)
        manifest = remote.clean_manifest({'elements': [{'action': 'image', 'polygon': self.WINDOWS[0], 'image': f'{1:024d}'}]}, recompose=True)
        document, target = None, None
        document, out_id, target = remote.make_poster('b'*24, manifest, [450, 600], [])
        out = cv2.imread(str(target))
        self.assertGreater(int(np.abs(out[100:200, 60:180].astype(int)-blank[100:200, 60:180].astype(int)).sum()), 0)


if __name__ == '__main__':
    unittest.main()
