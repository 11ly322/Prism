"""Optical corrections, no changes to the user's application settings."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

import develop11 as dev
import optics11 as optics


SAMPLE = Path(__file__).resolve().parents[1]/'raw-more'/'Nikon-Z5.NEF'


class OpticsTests(unittest.TestCase):
    @unittest.skipUnless(SAMPLE.is_file(), 'Nikon sample not present')
    def test_real_nef(self):
        meta = optics.metadata(SAMPLE)
        self.assertEqual(meta, dict(make='NIKON CORPORATION', body='NIKON Z 5',
                                   lensMake='NIKON', lens='NIKKOR Z 50mm f/1.8 S',
                                   focal=50, aperture=1.8))
        self.assertTrue(optics.matches(meta, meta))

    def test_conservative_matches(self):
        empty = optics.metadata(None)
        meta = dict(empty, lens='Nikkor AF-S 50mm F1.8G', body='D850', focal=50, aperture=4)
        self.assertTrue(optics.matches(meta, dict(meta, lens=' NIKKOR  AF-S 50mm f1.8g ')))
        for field, value in [('lens', 'Nikkor AF-S 50mm F1.8'), ('body', 'D810'),
                             ('focal', 51), ('aperture', 2.8), ('lensMake', 'Nikon')]:
            self.assertFalse(optics.matches(meta, dict(meta, **{field: value})))
        for lens in ('', 'UNKNOWN LENS', '50mm f/1.8', '0', 'N/A', 'Manual Lens'):
            other = dict(meta, lens=lens)
            self.assertFalse(optics.matches(other, other))

    def test_only_lens_corrections(self):
        profile = optics.make_profile('sample', optics.metadata(None), dict(
            rotate=13, caRed=-15, caBlue=5, vignette=70, zoom=150, kelvin=5000, fill=False))
        self.assertEqual(profile['corrections'], {'caRed': -15, 'caBlue': 5, 'vignette': 70})
        for value in (True, '3', 101, -101, 1.75):
            with self.assertRaises(ValueError):
                optics.make_profile('x', profile['source'], {'caBlue': value})
        profile['corrections']['kelvin'] = 5000
        class Config:
            def value(self, key, default):
                return json.dumps([profile])
        with self.assertRaises(ValueError):
            optics.profiles(Config())

    def test_tilt(self):
        im = np.zeros((400, 721, 3), np.uint16)
        self.assertIsNone(optics.horizon(im))
        cv2.line(im, (0, 150), (720, 222), (65535,)*3, 5)
        for image, expected in [(im, -5.71), (im[:, ::-1], 5.71)]:
            angle = optics.horizon(image)
            self.assertAlmostEqual(angle, expected, delta=.25)
            corrected = dev.apply(image, {'rotate': round(angle*10)})
            self.assertAlmostEqual(optics.horizon(corrected), 0, delta=.3)
        self.assertIsNone(optics.horizon(np.dstack([im, np.zeros(im.shape[:2], np.uint16)])))

    def test_radial_registration(self):
        src = np.zeros((130, 801, 3), np.uint16)
        for ch, offset in enumerate((303, 300, 297)):
            src[:, 400-offset:401+offset, ch] = 54021
        corrected = dev.apply(src, {'caRed': 100, 'caBlue': -100})
        error = lambda a: np.ptp(a, axis=2).mean()
        self.assertLess(error(corrected), .1*error(src))
        self.assertEqual(corrected.dtype, np.uint16)
        np.testing.assert_array_equal(corrected[..., 1], src[..., 1])

    def test_defringe_and_tiles(self):
        src = np.repeat(np.linspace(0, 65535, 1400, dtype=np.uint16)[None, :, None], 140, 0).repeat(3, 2)
        src[:, :150] = 0
        src[:, 150:300] = 65535
        src[:, 149:151] = (56000, 10000, 55000)
        src[62:65, 170:260] = (60000, 1500, 63000)
        src[:, 350:410] = (50000, 1000, 56000)
        out = dev.apply(src, {'defringe': 100})
        self.assertLessEqual(np.ptp(out[30, 150]), 1)
        np.testing.assert_array_equal(out[:, 350:], src[:, 350:])
        self.assertGreater(np.unique(out[..., 0]).size, 950)
        opts = dict(defringe=85, caBlue=-40, caRed=43)
        with patch('develop11._TILE_PIXELS', 4096):
            tiled = dev.apply(src, opts)
        np.testing.assert_allclose(dev.apply(src, opts), tiled, atol=1)

    def test_color_transparency(self):
        a = np.full((64, 801, 4), 230, np.uint8)
        a[..., 3] = 31
        a[:, :157] = (100, 0, 255, 0)
        a[:, 480:] = (250, 4, 170, 0)
        image = Image.fromarray(a)
        image.info['icc_profile'] = b'kept'
        opts = {'caRed': 80, 'caBlue': -80, 'defringe': 100}
        out = dev.apply(image, opts)
        self.assertEqual(out.info, image.info)
        np.testing.assert_array_equal(out, a)
        deep = a.astype(np.uint16)*257
        np.testing.assert_array_equal(dev.apply(deep, opts), deep)


if __name__ == '__main__':
    unittest.main()
