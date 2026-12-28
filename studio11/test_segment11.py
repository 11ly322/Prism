"""Run from Prism11 with ../.rawenv/Scripts/python -B -m unittest -v test_segment11."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import segment11 as segment


_ROOT = Path(__file__).resolve().parent
_PHOTO = _ROOT.parent / '.rawenv' / 'astronaut.png'


def _box():
    with Image.open(_ROOT / 'boxes' / '1.png') as im:
        bg = Image.new('RGB', im.size, 'white')
        bg.paste(im, mask=im.convert('RGBA').getchannel('A'))
        bg.thumbnail((640, 640))
        return np.asarray(bg)


class SegmentTests(unittest.TestCase):
    def checked(self, rgb):
        before = rgb.copy()
        person = segment.mask(rgb)
        np.testing.assert_array_equal(rgb, before)
        self.assertEqual(person.shape, rgb.shape[:2])
        self.assertEqual(person.dtype, np.float32)
        self.assertTrue(np.isfinite(person).all())
        self.assertTrue(0 <= person.min() <= person.max() <= 1)
        return person

    @unittest.skipUnless(_PHOTO.is_file(), 'External NASA astronaut fixture not available')
    def test_astronaut(self):
        with Image.open(_PHOTO) as image:
            rgb = np.array(image.convert('RGB'))
        person = self.checked(rgb)
        self.assertGreater(person[90:136, 200:240].mean(), .95)   # face
        self.assertGreater(person[280:400, 140:235].mean(), .90)  # suit, beyond face
        self.assertLess(person[:120, 350:].mean(), .05)           # backdrop
        self.assertTrue(.25 < (person >= .5).mean() < .60)
        self.assertTrue(((person > .2) & (person < .8)).any())   # not a binary contour

    def test_no_person(self):
        for rgb in (_box(), np.zeros((300, 150, 3), np.uint8), np.full((160, 320, 3), 128, np.uint8),
                    np.broadcast_to(np.arange(256, dtype=np.uint8)[None, :, None], (180, 256, 3))):
            with self.subTest(shape=rgb.shape):
                person = self.checked(rgb)
                self.assertLess(person.mean(), .05)
                self.assertLess(person.max(), .5)

    def test_parallel_cold_start(self):
        inputs = [_box()[:, ::-1], np.zeros((200, 330, 3), np.uint8)]
        if _PHOTO.is_file():
            with Image.open(_PHOTO) as im:
                inputs.append(np.array(im.convert('RGB')))
        expected = [self.checked(rgb) for rgb in inputs]
        with patch.object(segment, '_net', None), patch.object(segment, '_load', wraps=segment._load) as load:
            with ThreadPoolExecutor(max_workers=4) as pool:
                actual = list(pool.map(segment.mask, inputs * 4))
            load.assert_called_once()
        for result, reference in zip(actual, expected * 4):
            np.testing.assert_allclose(result, reference, atol=1e-5)

    def test_invalid_inputs(self):
        for shape in ((0, 100, 3), (4, 0, 3), (10, 10), (5, 5, 4)):
            self.assertRaises(ValueError, segment.mask, np.zeros(shape, np.uint8))
        for bad in (None, np.zeros((4, 4, 3), np.uint16), np.ones((3, 3, 3), np.float32)):
            self.assertRaises(TypeError, segment.mask, bad)

    def test_model_integrity_and_failure(self):
        model = segment._MODEL
        self.assertEqual(sha256(model.read_bytes()).hexdigest(), segment._SHA256)
        self.assertIn(segment._SHA256, model.with_name('MODEL.txt').read_text(encoding='utf-8'))
        self.assertIn(b'Apache License', model.with_name('LICENSE').read_bytes())
        for bad in (model.with_suffix('.missing'), model.with_name('LICENSE')):
            with patch.object(segment, '_net', None), patch.object(segment, '_MODEL', bad):
                self.assertRaises(RuntimeError, segment.mask, np.zeros((100, 100, 3), np.uint8))


if __name__ == '__main__':
    unittest.main()
