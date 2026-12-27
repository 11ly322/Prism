"""Run with -B test_film.py; append --bench for a 24 MP timing run."""
import sys
import time
import unittest

import numpy as np
from film import DEFAULT_FILM, FILM_NAMES, apply_film


class FilmTests(unittest.TestCase):
    def setUp(self):
        self.rgb = np.random.default_rng(9).integers(65536, size=(97, 121, 3), dtype=np.uint16)
        self.rgb.flags.writeable = False

    def test_bypass(self):
        for settings in (DEFAULT_FILM, (12, 0, 100, 100, 100, 1, 3)):
            np.testing.assert_array_equal(self.rgb, apply_film(self.rgb, settings))

    def test_stocks(self):
        self.assertEqual(FILM_NAMES[12:], (
            'Meadow 400', 'Everyday 200', 'Neon 800T', 'Dawn 100', 'Cinema 200T',
            'Pastel 100', 'Alpine 100', 'Desert 50', 'Infra 400', 'Report 125',
            'Noir 1600', 'Sepia 100'))
        results = set()
        for stock in range(1, 25):
            out = apply_film(self.rgb, (stock, 100, 20, 15, 30, 0, 0))
            self.assertEqual(out.shape, self.rgb.shape)
            self.assertEqual(out.dtype, np.uint16)
            self.assertGreater(np.unique(out[..., 0]).size, 256)
            self.assertEqual(np.all(out == out[..., :1]), stock in (10, 11, 12, 21, 22, 23))
            if stock == 24:
                r, g, b = out.mean(axis=(0, 1))
                self.assertTrue(r > g > b)
            results.add(apply_film(self.rgb, (stock, 100, 0, 0, 0, 0, 0)).tobytes())
        self.assertEqual(len(results), 24)

    def test_legacy(self):
        self.assertEqual(DEFAULT_FILM, (0, 100, 20, 15, 0, 0, 0, 0, 0, 50, 0, 0))
        for stock in range(1, 13):
            old = [stock, 73, 48, 60, 75, stock % 2, stock % 4]
            np.testing.assert_array_equal(apply_film(self.rgb, old),
                                          apply_film(self.rgb, tuple(old) + DEFAULT_FILM[7:]))

    def test_development(self):
        a = np.full_like(self.rgb, 32768)
        base = (17, 100, 45, 0, 0, 0, 0)
        def sample(fmt=0, push=0, size=50, color=0, contrast=0):
            return apply_film(a, base + (fmt, push, size, color, contrast)).astype(float)
        deviations = [sample(fmt=i)[..., 0].std() for i in range(3)]
        self.assertTrue(deviations[0] > deviations[1] > deviations[2])
        mid = [sample(push=i).mean() for i in range(-2, 3)]
        self.assertTrue(np.all(np.diff(mid) > 0))
        def correlation(size):
            r = sample(size=size)[..., 0]
            return np.corrcoef(r[:, :-1].ravel(), r[:, 1:].ravel())[0, 1]
        self.assertTrue(correlation(0) < -.1 < correlation(50) < .1 < correlation(100))
        rgb = sample(color=100)
        self.assertGreater((rgb[..., 0] - rgb[..., 1]).std(), 500)
        for stock in range(21, 25):
            settings = (stock,) + base[1:] + (0, 0, 70)
            np.testing.assert_array_equal(apply_film(a, settings + (0, 0)),
                                          apply_film(a, settings + (100, 0)))
        a[:50] = 16384
        a[50:] = 49152
        self.assertGreater(sample(contrast=100).std(), sample(contrast=-100).std())
        for args in ((3,), (0, 1.5), (0, -3), (0, 0, 101), (0, 0, 50, -1), (0, 0, 50, 0, 101)):
            with self.assertRaises(ValueError):
                sample(*args)

    def test_strength(self):
        full = apply_film(self.rgb, (7, 100, 80, 80, 80, 1, 3))
        half = apply_film(self.rgb, (7, 50, 80, 80, 80, 1, 3))
        np.testing.assert_allclose(half, (full.astype(float) + self.rgb) / 2, atol=1)

    def test_grain(self):
        a = np.full_like(self.rgb, 32768)
        a[:40] = 3000
        settings = (2, 100, 50, 0, 0, 0, 0)
        result = apply_film(a, settings, seed=42)
        np.testing.assert_array_equal(result, apply_film(a, settings, seed=42))
        self.assertFalse(np.array_equal(result, apply_film(a, settings, seed=43)))
        self.assertGreater(result[40:, :, 0].std(), 2 * result[:40, :, 0].std())

    def test_halo_and_size(self):
        a = np.zeros((128, 128, 3), np.uint16)
        a[:, 64:] = 65535
        base = apply_film(a, (2, 100, 0, 0, 0, 0, 0)).astype(int)
        settings = (2, 100, 0, 100, 0, 0, 0)
        delta = apply_film(a, settings) - base
        r, g, b = delta[64, 60]
        self.assertTrue(r > g > b > 0)
        small = apply_film(a, settings, (256, 256)) - base
        self.assertLess(small[64, 52, 0], delta[64, 52, 0])

    def test_soft_and_paper(self):
        a = np.full_like(self.rgb, 12000)
        base = apply_film(a, (10, 100, 0, 0, 0, 0, 0))
        black = apply_film(a, (10, 100, 0, 0, 100, 0, 0))
        white = apply_film(a, (10, 100, 0, 0, 100, 1, 0))
        np.testing.assert_array_equal(base, black)
        self.assertTrue(np.all(white > black))
        warm, cool, hard = [apply_film(a, (10, 100, 0, 0, 0, 0, p))[0, 0] for p in (1, 2, 3)]
        self.assertGreater(warm[0], warm[2])
        self.assertLess(cool[0], cool[2])
        self.assertLess(hard[0], base[0, 0, 0])

    def test_strips_and_tiny(self):
        for shape in ((1, 1, 3), (601, 805, 3)):
            a = np.full(shape, 60000, np.uint16)
            out = apply_film(a, (8, 100, 0, 100, 100, 0, 0))
            self.assertTrue(np.all(out == out[0, 0]))


def benchmark():
    a = np.random.default_rng(7).integers(65536, size=(4016, 6016, 3), dtype=np.uint16)
    for settings in ((2, 100, 20, 15, 0, 0, 0), (7, 100, 35, 40, 50, 1, 1),
                     (15, 100, 35, 40, 50, 1, 1, 1, 2, 90, 80, 35)):
        start = time.perf_counter()
        out = apply_film(a, settings)
        print(f'6016x4016 {settings}: {time.perf_counter() - start:.3f}s, sample={out[2000, 3000]}')
        del out


if __name__ == '__main__':
    if '--bench' in sys.argv:
        benchmark()
    else:
        unittest.main()
