import unittest

from PIL import Image, ImageFilter

if __package__:
    from . import media, tone
else:
    import media
    import tone


def apply(im, *controls):
    return tone.develop(im, (0, 0, 0, '', 100) + controls + (0,) * (7 - len(controls)), None)


class ToneTests(unittest.TestCase):
    def setUp(self):
        self.im = Image.new('RGBA', (4, 1))
        self.im.putdata([(3, 4, 255, 0), (0, 4, 252, 64), (95, 80, 155, 145), (255, 0, 0, 255)])
        self.lut = ImageFilter.Color3DLUT.generate(2, lambda r, g, b: (b, r, g))

    def test_legacy_exact(self):
        for im in (self.im, self.im.convert('RGB')):
            self.assertEqual(apply(im), im)
            for strength in (0, 38, 100):
                old = media.adjust(im, .5, -21, 43, self.lut, strength)
                values = (.5, -21, 43, 'unused.cube', strength) + (0,) * 7
                self.assertEqual(tone.develop(im, values, self.lut), old)

    def test_alpha_and_source(self):
        before = self.im.copy()
        values = (.4, 10, 20, '', 73, 90, -30, -80, 90, -60, 70, 100)
        result = tone.develop(self.im, values, self.lut)
        self.assertEqual(result.getchannel('A'), before.getchannel('A'))
        self.assertEqual(self.im, before)

    def test_white_balance(self):
        gray = Image.new('RGB', (1, 1), (128,) * 3)
        for sign in (-1, 1):
            r, g, b = apply(gray, sign * 100).getpixel((0, 0))
            self.assertGreater(sign * (r - b), 0)
            r, g, b = apply(gray, 0, sign * 100).getpixel((0, 0))
            self.assertGreater(sign * (r + b - 2 * g), 0)

    def test_zones(self):
        ramp = Image.frombytes('L', (256, 1), bytes(range(256))).convert('RGB')
        for i, near in enumerate((185, 70, 235, 20)):
            for value in (-100, 100):
                curve = apply(ramp, *((0,) * (i + 2)), value).getchannel('R').tobytes()
                self.assertTrue(all(0 <= b - a <= 2 for a, b in zip(curve, curve[1:])))
                far = 255 - near
                self.assertGreater((curve[near] - near) * value, (curve[far] - far) * value)

    def test_vibrance(self):
        im = Image.new('RGB', (3, 1))
        im.putdata([(140, 110, 100), (190, 30, 0), (120, 120, 120)])
        for sign in (-1, 1):
            muted, saturated, gray = apply(im, 0, 0, 0, 0, 0, 0, sign * 100).getdata()
            self.assertGreater(sign * (max(muted) - min(muted) - 40), 0)
            self.assertEqual(saturated, (190, 30, 0))
            self.assertEqual(gray, (120, 120, 120))

    def test_histogram(self):
        r, g, b = tone.rgb_histogram(self.im)
        self.assertEqual([r, g, b], tone.rgb_histogram(self.im.convert('RGB')))
        for channel in (r, g, b):
            self.assertIsInstance(channel, list)
            self.assertEqual((len(channel), sum(channel)), (64, 4))
        self.assertEqual((r[0], g[1], b[63]), (2, 2, 2))

    def test_ranges(self):
        for i in range(7):
            with self.assertRaises(ValueError):
                apply(self.im, *((0,) * i), 101)


if __name__ == '__main__':
    unittest.main()
