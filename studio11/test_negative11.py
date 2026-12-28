"""In-memory regression checks for negative11; no real scans needed."""
import unittest

import numpy as np
from PIL import Image
import negative11 as lab


def scan():
    # A neutral optical-density step wedge behind an orange film base.
    wedge = np.linspace(0, 1.75, 2048)[:, None]
    base = np.array([241, 165, 110]) / 255
    transmission = ((base+.055)/1.055)**2.4 * 10**-wedge
    encoded = np.where(transmission <= .0031308, transmission*12.92,
                       transmission**(1/2.4)*1.055-.055)
    return np.tile(np.rint(encoded*65535).astype(np.uint16), (9, 1, 1))


class NegativeTests(unittest.TestCase):
    def test_wedge_precision(self):
        a = scan()
        saved = a.copy()
        a.flags.writeable = False
        for opts in ({}, None, {'mode': 'positive'}, {'enabled': False, 'mode': 'color'},
                     {'gain_g': 155, 'rgb': [22, 27, 13], 'seed': 44}):
            self.assertIs(lab.apply(a, opts), a)
        params = dict(mode='color', base='sample', rgb=[241, 165, 110],
                      auto_range=False, range=175)
        out = lab.apply(a, params)
        self.assertEqual(out.dtype, np.uint16)
        self.assertEqual(out.shape, a.shape)
        self.assertGreater(np.unique(out[..., 0]).size, 1800)
        self.assertLess(np.max(np.abs(out[0].astype(float)-np.linspace(0, 65535, 2048)[:, None])), 20)
        self.assertTrue(np.all(np.diff(out[0].astype(float), axis=0) >= 0))
        auto = lab.apply(a, {'mode': 'color'})
        self.assertLess(np.ptp(auto, axis=2).max(), 40)
        self.assertGreater(np.ptp(lab.apply(a, dict(params, mask=0)), axis=2).max(), 18000)
        np.testing.assert_array_equal(saved, a)

    def test_channels(self):
        a = scan()
        base = lab.apply(a, {'mode': 'color'})
        tuned = lab.apply(a, dict(mode='color', gain_r=112, offset_r=3))
        np.testing.assert_array_equal(base[..., 1:], tuned[..., 1:])
        self.assertGreater(tuned[..., 0].mean(), base[..., 0].mean())
        for channel, name in enumerate(('red', 'green', 'blue')):
            bw = lab.apply(a, dict(mode='bw', mono=name, auto_range=False))
            self.assertTrue(np.all(bw == bw[..., :1]))
            color = lab.apply(a, dict(mode='color', auto_range=False))
            np.testing.assert_array_equal(color[..., channel], bw[..., 0])

    def test_alpha_immutable(self):
        a = np.random.default_rng(42).integers(0, 256, (61, 97, 4), dtype=np.uint8)
        im = Image.fromarray(a)
        im.info['icc_profile'] = b'test'
        out = lab.apply(im, dict(mode='color', paper='hard', grain=37, soft=44, frame='strip'))
        self.assertEqual(out.mode, im.mode)
        self.assertEqual(out.size, im.size)
        self.assertEqual(out.info['icc_profile'], b'test')
        np.testing.assert_array_equal(a, np.asarray(im))
        np.testing.assert_array_equal(np.asarray(out)[..., 3], a[..., 3])
        self.assertIs(lab.apply(im, {}), im)
        self.assertEqual(lab.apply(im.convert('RGB'), {'mode': 'bw'}).mode, 'RGB')

    def test_tone_and_dyes(self):
        a = np.full((3, 40, 3), [54000, 24000, 2000], np.uint16)
        self.assertLess(np.ptp(lab.apply(a, {'crosstalk': 70})), np.ptp(a))
        self.assertLess(np.ptp(lab.apply(a, {'fade': 70})), np.ptp(a))
        ramp = np.linspace(0, 1, 1001, dtype=np.float32)
        for toe in (-100, 100):
            for shoulder in (-100, 100):
                t = lab._tone(ramp, lab._settings(dict(toe=toe, shoulder=shoulder)))
                self.assertTrue(np.all(np.diff(t) >= 0))
                self.assertEqual((t[0], t[-1]), (0, 1))

    def test_grain_and_glow(self):
        a = np.full((403, 817, 3), 32400, np.uint16)
        opts = dict(grain=65, chroma=0, coarse=87)
        g = lab.apply(a, opts)
        np.testing.assert_array_equal(g, lab.apply(a, opts))
        self.assertFalse(np.array_equal(g, lab.apply(a, dict(opts, seed=7))))
        def corr(x):
            return np.corrcoef(x[:, :-1, 0].ravel(), x[:, 1:, 0].ravel())[0, 1]
        self.assertGreater(corr(g), corr(lab.apply(a, dict(opts, coarse=0)))+.4)
        a[:, :400] = 0
        a[:, 400:] = 65535
        halo = lab.apply(a, {'halation': 90})[100, 399]
        self.assertTrue(halo[0] > halo[1] > halo[2] > 0)
        self.assertGreater(lab.apply(a, {'soft': 70})[100, 399, 2], 0)
        bw = lab.apply(a, dict(mode='bw', grain=62, chroma=100, halation=70, soft=82))
        self.assertTrue(np.all(bw == bw[..., :1]))

    def test_borders_presets_and_edges(self):
        a = np.full((70, 100, 3), 12000, np.uint16)
        for style in ('paper', 'black', 'strip'):
            b = lab.apply(a, dict(frame=style, border=80))
            self.assertTrue(np.all(b[6:-6, 6:-6] == a[6:-6, 6:-6]))
            self.assertFalse(np.array_equal(b, a))
        self.assertEqual(len({lab.apply(scan(), p).tobytes() for p in lab._PRESETS.values()}), len(lab._PRESETS))
        for shape in ((1, 1, 3), (2, 91, 3), (473, 1623, 3)):
            a = np.full(shape, 28300, np.uint16)
            out = lab.apply(a, dict(mode='color', base='clear', soft=53, halation=18))
            self.assertLessEqual(np.ptp(out), 1)

    def test_limits(self):
        for bad in ({'mode': 'bad'}, {'gain_g': 0}, {'range': float('nan')},
                    {'rgb': [0, 256, 110]}, {'grain': -1}, {'auto_range': 'true'}):
            with self.assertRaises(ValueError):
                lab.apply(scan(), bad)
        with self.assertRaises(ValueError):
            lab.apply(scan().astype(np.uint8), {'mode': 'bw'})


if __name__ == '__main__':
    unittest.main()
