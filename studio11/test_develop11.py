"""RAW II regression tests: linear RAW, display-referred tools and Studio glue."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
import tifffile

import develop11 as dev
from floatpipe import render16
from library import DEFAULT
from rawengine import RawDocument, is_prism_tiff
from test_dng import make_dng


def recipe(ev=0, **opts):
    return (ev,) + DEFAULT[1:88] + (json.dumps({'develop': opts}),)


def gradient(height=65, width=513):
    y, x = np.ogrid[:height, :width]
    r = 60000*x/(width-1) + 1000
    g = 40000*y/(height-1) + 11000
    return np.stack(np.broadcast_arrays(r, g, (r+g)/2), axis=-1).astype(np.uint16)


class TestDevelop(unittest.TestCase):
    def test_bypass_and_alpha(self):
        data = gradient()
        saved = data.copy()
        self.assertIs(dev.apply(data, {}), data)
        self.assertIs(dev.apply(data, {'kelvin': 4200, 'recovery': 30}, raw=True), data)
        image = Image.fromarray((data//257).astype(np.uint8)).convert('RGBA')
        image.info['icc_profile'] = b'profile'
        image.putalpha(Image.fromarray(np.array(image)[..., 0]))
        opts = dict(kelvin=4200, wbTint=20, clarity=25, recovery=30, colorNoise=60,
                    vignette=30, dehaze=50, curves={'B': [[.2, .3]]})
        out = dev.apply(image, opts)
        self.assertEqual((out.mode, out.size, out.info), (image.mode, image.size, image.info))
        np.testing.assert_array_equal(np.asarray(out)[..., 3], np.asarray(image)[..., 3])
        result = dev.apply(data, opts)
        self.assertEqual((result.dtype, result.shape), (np.uint16, data.shape))
        self.assertGreater(np.unique(result).size, 4000)
        np.testing.assert_array_equal(data, saved)

    def test_linear_kelvin_wb_and_exposure(self):
        gray = np.full((1, 1, 3), 1024, np.uint16)
        np.testing.assert_array_equal(render16(gray, recipe(5)), render16(gray*32, DEFAULT))
        np.testing.assert_array_equal(render16(gray, recipe(-5)), render16(gray//32, DEFAULT))
        np.testing.assert_array_equal(render16(gray, recipe(texture=33)), render16(gray, DEFAULT))
        low = render16(gray, recipe(kelvin=3000))[0, 0]
        high = render16(gray, recipe(kelvin=9200))[0, 0]
        self.assertTrue(low[0] < low[1] < low[2] and high[0] > high[1] > high[2])
        rgb = np.array([[[171, 135, 106]]], np.uint8)
        opts = dict(wb=dev.white_sample(rgb))
        out = dev.apply(Image.fromarray(rgb), opts)
        self.assertLessEqual(np.ptp(np.asarray(out)), 1)
        self.assertIsNone(dev.white_sample([[0, 0, 0], [250, 251, 255]]))

    def test_recovery_retains_highlight_contrast(self):
        data = np.linspace(35000, 65535, 2048).astype(np.uint16)[None, :, None].repeat(3, 2)
        self.assertEqual(np.unique(render16(data, recipe(1))).size, 1)
        rolled = render16(data, recipe(1, recovery=90))
        self.assertGreater(np.unique(rolled).size, 1000)
        self.assertTrue(np.all(np.diff(rolled[0, :, 0].astype(int)) >= 0))

    def test_key_and_custom_hermite(self):
        data = np.array([[[220, 30, 30], [40, 210, 55]]], np.uint16)*257
        out = dev.apply(data, dict(point=[220, 30, 30], hue=110, range=25))
        self.assertGreater(int(out[0, 0, 1]), int(data[0, 0, 1]))
        np.testing.assert_allclose(out[0, 1], data[0, 1], atol=1)
        data = gradient(13, 4097)
        out = dev.apply(data, {'curves': {'R': [[.22, .45], [.5, .56], [.77, .63]]}})
        self.assertTrue((np.diff(out[0, :, 0].astype(int)) >= 0).all())
        self.assertGreater(np.unique(out[..., 0]).size, 3000)
        np.testing.assert_array_equal(out[..., 1:], data[..., 1:])

    def test_detail_and_tile_overlap(self):
        rng = np.random.default_rng(2)
        data = np.clip(gradient(269, 335).astype(float) + rng.normal(0, 900, (269, 335, 3)), 0, 65535).astype(np.uint16)
        patch_rgb = data[55:115, 110:190]
        def noise(a):
            return np.diff(a.astype(float), axis=1).std()
        self.assertLess(noise(dev.apply(patch_rgb, dict(noise=95, colorNoise=95))), noise(patch_rgb)*.72)
        self.assertGreater(noise(dev.apply(patch_rgb, dict(sharpen=115))), noise(patch_rgb))
        opts = dict(clarity=30, texture=50, sharpen=50, noise=90, mask=35,
                    dehaze=60, colorNoise=70, radius=17)
        full = dev.apply(data, opts)
        with patch('develop11._TILE_PIXELS', 8192):
            tiled = dev.apply(data, opts)
        np.testing.assert_allclose(tiled, full, atol=2)
        for key in opts:
            alt = {**opts, key: 0}
            self.assertFalse(np.array_equal(full, dev.apply(data, alt)), key)

    def test_optics(self):
        src = gradient(91, 91)
        rotated = dev.apply(src, {'rotate': 900, 'fill': False})
        np.testing.assert_array_equal(rotated, np.rot90(src, -1))
        brighter = dev.apply(src, {'vignette': 40})
        self.assertGreater(int(brighter[0, 0, 0]), int(src[0, 0, 0]))
        np.testing.assert_array_equal(brighter[45, 45], src[45, 45])
        for k in ('distortion', 'horizontal', 'vertical', 'zoom'):
            out = dev.apply(src, {k: 145 if k == 'zoom' else 50})
            self.assertEqual(out.shape, src.shape)
            self.assertFalse(np.array_equal(out, src))
        white = np.full_like(src, 65535)
        np.testing.assert_array_equal(dev.apply(white, {'rotate': 330, 'vertical': 80}), white)
        img = Image.new('RGBA', (91, 91), (255, 255, 255, 255))
        out = dev.apply(img, {'rotate': 330, 'fill': False})
        self.assertEqual(out.getpixel((0, 0))[3], 0)
        self.assertEqual(out.getpixel((45, 45)), (255, 255, 255, 255))

    def test_dng_variants_crop_and_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'色彩.dng'
            make_dng(path)
            doc = RawDocument(path)
            try:
                plain = doc.render(DEFAULT, None)
                for gamut in ('p3', '2020'):
                    transformed = doc.render(recipe(gamut=gamut), None)
                    self.assertEqual(doc.variant_key[0], gamut)
                    self.assertLess(np.abs(transformed.astype(float)-plain).mean(), 15)
                settings = dict(gamut='2020', demosaic='dcb', kelvin=4400, recovery=60)
                full = doc.render(recipe(**settings), None)
                variant = doc.variant
                area = (9, 7, 375, 200)
                crop = doc.render(recipe(**settings), None, box=area)
                np.testing.assert_array_equal(crop, full[7:200, 9:375])
                self.assertGreater(np.unique(crop).size, 4096)
                settings.update(kelvin=4800, recovery=50)
                proxy = doc.render(recipe(**settings), None, 192, box=area)
                self.assertEqual(proxy.shape, (101, 192, 3))
                self.assertIs(variant, doc.variant)
                np.testing.assert_array_equal(doc.render(DEFAULT, None), plain)
            finally:
                doc.close()
            self.assertIsNone(doc.variant)

    def test_encoded_tiff_keeps_shadow_precision(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/'delivered.tif'
            data = gradient()
            tifffile.imwrite(p, data, photometric='rgb', software='Prism 11 Studio')
            self.assertTrue(is_prism_tiff(p))
            doc = RawDocument(p)
            try:
                np.testing.assert_array_equal(doc.render(recipe(clarity=20), None), data)
            finally:
                doc.close()


if __name__ == '__main__':
    unittest.main()
