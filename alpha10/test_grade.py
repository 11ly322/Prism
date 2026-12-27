import unittest

from PIL import Image

if __package__:
    from . import grade
else:
    import grade


def settings(index, *values):
    d = grade.DEFAULT_GRADE
    return d[:index] + values + d[index + len(values):]


class GradeTests(unittest.TestCase):
    def test_validation(self):
        d = grade.DEFAULT_GRADE
        self.assertEqual(d, (0, 64, 128, 192, 255) * 4 + (0,) * 33)
        self.assertTrue(grade.valid_grade(settings(50, 360, 100, -100)))
        for bad in (None, d[:-1], d + (1,), settings(19, 256), settings(43, -101),
                    settings(44, -1), settings(48, -1), settings(52, 101),
                    settings(20, float('nan')), settings(35, True), settings(0, '1')):
            self.assertFalse(grade.valid_grade(bad))
            with self.assertRaises(ValueError):
                grade.apply_grade(Image.new('RGB', (1, 1)), bad)

    def test_default_and_alpha(self):
        for mode in ('RGB', 'RGBA'):
            im = Image.frombytes(mode, (256, 1), bytes(range(256)) * len(mode))
            original = im.tobytes()
            self.assertEqual(original, grade.apply_grade(im, grade.DEFAULT_GRADE).tobytes())
            v = list(settings(20, 70, -50, 40))
            v[1], v[45] = 128, 100
            out = grade.apply_grade(im, tuple(v))
            self.assertEqual(out.mode, mode)
            self.assertNotEqual(out.tobytes(), original)
            self.assertEqual(im.tobytes(), original)
            if mode == 'RGBA':
                self.assertEqual(out.getchannel('A').tobytes(), original[3::4])

    def test_shape(self):
        knots = (0, 64, 128, 192, 255)
        self.assertEqual(grade.curve_table(knots), list(range(256)))
        for points in ((0, 1, 200, 200, 255), (255, 0, 255, 64, 65), (255, 254, 5, 1, 0)):
            table = grade.curve_table(points)
            self.assertEqual(len(table), 256)
            self.assertTrue(all(type(v) is int for v in table))
            self.assertEqual(tuple(table[i] for i in knots), points)
            for x, y in zip(knots, knots[1:]):
                part = table[x:y+1]
                self.assertEqual(part, sorted(part, reverse=table[x] > table[y]))

    def test_master_before_channels(self):
        im = Image.new('RGB', (1, 1), (64, 64, 64))
        v = list(settings(1, 128))
        v[7], v[12], v[17] = 23, 115, 215
        self.assertEqual(grade.apply_grade(im, v).getpixel((0, 0)), (23, 115, 215))

    def test_red_selection_and_soft_falloff(self):
        im = Image.new('RGB', (4, 1))
        im.putdata([(255, 0, 0), (255, 64, 0), (255, 128, 0), (0, 0, 255)])
        red, edge, orange, blue = grade.apply_grade(im, settings(21, -100)).getdata()
        self.assertLessEqual(max(red) - min(red), 1)
        self.assertTrue(red[0] < edge[0] < orange[0])
        self.assertEqual(blue, (0, 0, 255))
        self.assertGreater(grade.apply_grade(im, settings(20, 100)).getpixel((0, 0))[1], 120)
        self.assertGreater(grade.apply_grade(im, settings(22, 50)).getpixel((0, 0))[2], 100)
        gray = Image.frombytes('L', (256, 1), bytes(range(256))).convert('RGB')
        self.assertEqual(grade.apply_grade(gray, settings(20, *([100] * 24))).tobytes(), gray.tobytes())

    def test_three_zones_and_cache(self):
        im = Image.frombytes('L', (3, 1), bytes([32, 128, 223])).convert('RGB')
        v = settings(44, 0, 100, 0, 120, 100, 0, 240, 100, 0)
        for i, pixel in enumerate(grade.apply_grade(im, v).getdata()):
            self.assertEqual(pixel.index(max(pixel)), i)
        hits = grade._color_lut.cache_info().hits
        grade.apply_grade(im, (1,) + v[1:])
        self.assertEqual(grade._color_lut.cache_info().hits, hits + 1)
        out = grade.apply_grade(im, settings(49, -100))
        self.assertLess(out.getpixel((1, 0))[0], 70)


if __name__ == '__main__':
    unittest.main()
