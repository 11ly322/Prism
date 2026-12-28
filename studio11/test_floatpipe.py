import unittest
from unittest.mock import patch

import numpy as np
from PIL import ImageFilter

from floatpipe import render16, resize_linear
from library import DEFAULT, PRESETS


def recipe(*changes):
    values = list(DEFAULT)
    for i, v in changes:
        values[i] = v
    return values


def gray(*levels):
    return np.repeat(np.array(levels, np.uint16)[None, :, None], 3, axis=2)


class FloatPipeTests(unittest.TestCase):
    def test_full_ramp_matches_srgb(self):
        src = np.arange(65536, dtype=np.uint16).reshape(256, 256, 1).repeat(3, axis=2)
        result = render16(src, DEFAULT)
        self.assertEqual(result.dtype, np.uint16)
        self.assertEqual(result.shape, src.shape)
        x = src / 65535
        expected = np.where(x <= .0031308, 12.92*x, 1.055*x**(1/2.4) - .055)
        np.testing.assert_allclose(result, np.rint(expected * 65535), atol=1, rtol=0)
        self.assertGreater(np.unique(result[..., 0]).size, 40000)
        self.assertTrue(np.all(np.diff(result[..., 0].astype(int).ravel()) >= 0))

    def test_exposure_white_balance_and_contrast(self):
        np.testing.assert_array_equal(render16(gray(4096), recipe((0, 1))),
                                      render16(gray(8192), DEFAULT))
        r, g, b = render16(gray(8000), recipe((5, 100)))[0, 0]
        self.assertTrue(r > g > b)
        r, g, b = render16(gray(8000), recipe((6, 100)))[0, 0]
        self.assertTrue(r == b > g)
        np.testing.assert_array_equal(render16(gray(0, 65535), recipe((1, -100))), 32768)

    def test_tonal_zones_and_saturation(self):
        src = gray(0, 6000, 26000, 65535)
        base = render16(src, DEFAULT).astype(int)
        for idx, amount, peak in [(10, 100, 0), (8, 100, 1), (7, -100, 2), (9, -100, 3)]:
            diff = render16(src, recipe((idx, amount))).astype(int) - base
            self.assertEqual(np.argmax(abs(diff[0, :, 0])), peak)
            self.assertGreater(diff[0, peak, 0] * amount, 0)
        src = np.array([[[16000, 9000, 8000], [65535, 0, 0], [0, 0, 0]]], np.uint16)
        mono = render16(src, recipe((2, -100)))
        self.assertFalse(np.ptp(mono, axis=2).any())
        base = render16(src, DEFAULT)
        with np.errstate(all='raise'):
            vivid = render16(src, recipe((11, 100)))
        self.assertGreater(np.ptp(vivid[0, 0]), np.ptp(base[0, 0]))
        np.testing.assert_array_equal(vivid[:, 1:], base[:, 1:])

    def test_curves_then_selective_color_then_lut(self):
        src = gray(0, 14027, 65535)
        result = render16(src, recipe((14, 185), (20, 100)))
        self.assertGreater(result[0, 1, 1], 45000)
        self.assertLess(result[0, 1, 0], 30000)
        red = np.array([[[65535, 0, 0]]], np.uint16)
        orange = render16(red, recipe((32, 100)))
        np.testing.assert_allclose(orange, [[[65535, 32768, 0]]], atol=1)
        np.testing.assert_array_equal(render16(red, recipe((33, -100))), 32768)
        np.testing.assert_array_equal(render16(red, recipe((34, 100))), 65535)
        swap = ImageFilter.Color3DLUT.generate((3, 4, 5), lambda r, g, b: (g, b, r))
        np.testing.assert_array_equal(render16(red, recipe((32, 100)), swap), orange[..., [1, 2, 0]])

    def test_grading_and_custom_mix(self):
        for i, level in [(56, 0), (59, 14027), (62, 65535)]:
            r, g, b = render16(gray(level), recipe((i, 240), (i+1, 100)))[0, 0]
            self.assertTrue(b > r == g)
        src = gray(0, 14027, 65535)
        inverse = ImageFilter.Color3DLUT.generate(2, lambda r, g, b: (1-r, 1-g, 1-b))
        base = render16(src, DEFAULT)
        np.testing.assert_array_equal(render16(src, recipe((4, 0)), inverse), base)
        np.testing.assert_allclose(render16(src, recipe((4, 50)), inverse), 32768, atol=1)
        np.testing.assert_allclose(render16(src, DEFAULT, inverse), 65535-base, atol=1)
        inverse.input_curve = [2 * x for x in range(256)] * 3
        np.testing.assert_allclose(render16(src, DEFAULT, inverse), gray(65535, 0, 0), atol=2)

    def test_high_precision_through_all_stages_and_block_edges(self):
        src = np.linspace(0, 65535, 4096, dtype=np.uint16).reshape(16, 256, 1).repeat(3, axis=2)
        before = src.copy()
        values = list(PRESETS[1])
        values[14], values[19], values[32], values[60] = 138, 120, 35, 12
        lut = ImageFilter.Color3DLUT.generate(5, lambda r, g, b: (b, g, r))
        result = render16(src, values, lut)
        self.assertGreater(np.unique(result[..., 0]).size, 2000)
        with patch('floatpipe._BLOCK_PIXELS', 768):
            np.testing.assert_array_equal(render16(src, values, lut), result)
        np.testing.assert_array_equal(src, before)

    def test_resize_before_encoding_and_invalid_inputs(self):
        src = gray(0, 65535)
        self.assertIs(resize_linear(src, 10), src)
        np.testing.assert_array_equal(resize_linear(src, 1), gray(32768))
        np.testing.assert_array_equal(render16(src, DEFAULT, limit=1), render16(gray(32768), DEFAULT))
        self.assertEqual(resize_linear(np.zeros((7, 13, 3), np.uint16), 6).shape, (3, 6, 3))
        for bad in [src.astype(np.uint8), src[..., 0], src[:, :0], src[..., :2]]:
            with self.assertRaises(ValueError):
                render16(bad, DEFAULT)
        for bad in [DEFAULT[:-1], recipe((0, 5.01)), recipe((4, -1)), recipe((64, float('nan')))]:
            with self.assertRaises(ValueError):
                render16(src, bad)
        with self.assertRaises(ValueError):
            render16(src, DEFAULT, limit=-1)


if __name__ == '__main__':
    unittest.main()
