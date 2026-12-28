"""Run with ../.rawenv/Scripts/python -B -m unittest test_local11."""
import json
import unittest
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image
import local11 as local


PHOTO = Path(__file__).resolve().parents[1]/'.rawenv'/'astronaut.png'
BRUSH = dict(type='brush', points=[[.5, .5]], radius=.10, feather=.25)


def recipe(part=BRUSH, **kw):
    return json.loads(json.dumps(dict(layers=[dict(parts=[part], **kw)]), allow_nan=False))


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.a = np.full((321, 441, 3), 21043, np.uint16)

    def test_16bit_and_alpha(self):
        a = self.a
        self.assertIs(local.apply(a, {}), a)
        result = local.apply(a, recipe(grade={'ev': 1}))
        self.assertEqual(result.dtype, a.dtype)
        self.assertEqual(result.shape, a.shape)
        self.assertGreater(result[160, 220, 0], 27000)
        self.assertNotEqual(result[160, 220, 0] % 257, 0)
        self.assertTrue((result[:90] == a[:90]).all() and (a == 21043).all())
        image = Image.fromarray((a//257).astype('B'))
        for mode in ['RGB', 'RGBA']:
            src = image.convert(mode)
            if mode == 'RGBA':
                src.putalpha(Image.fromarray(np.arange(a.shape[0]*a.shape[1], dtype='B').reshape(a.shape[:2])))
            out = local.apply(src, recipe(grade={'ev': -1}))
            self.assertEqual((out.mode, out.size), (mode, src.size))
            self.assertLess(out.getpixel((220, 160))[0], src.getpixel((220, 160))[0])
            if mode == 'RGBA':
                self.assertEqual(out.getchannel('A').tobytes(), src.getchannel('A').tobytes())

    def test_mask_ops_and_strips(self):
        a = self.a
        radial = dict(type='radial', points=[[.5, .5], [.8, .9]], angle=25, feather=.3)
        linear = dict(type='linear', points=[[.2, .5], [.8, .5]], feather=1)
        layer = dict(parts=[radial, dict(BRUSH, op='subtract'), dict(linear, op='intersect')])
        mask = local.mask_for(a, layer)
        self.assertEqual(mask[160, 220], 0)
        self.assertGreater(mask[160, 150], mask[160, 290])
        self.assertTrue(0 < mask[160, 290] < .5)
        np.testing.assert_allclose(local.mask_for(a, dict(layer, invert=True)), 1-mask)
        layer['parts'].append(dict(BRUSH, points=[[.1, .1], [.6, .95]], density=.6))
        layer['parts'].append(dict(type='outline', rings=[[[.2, .2], [.6, .2], [.4, .8]]]))
        strips = np.vstack([local.mask_for(a, layer, i, min(i+70, len(a))) for i in range(0, len(a), 70)])
        np.testing.assert_allclose(strips, local.mask_for(a, layer), atol=1e-5)

    def test_ranges_and_controls(self):
        a = self.a
        a[:, :200] = [63000, 10000, 5000]
        a[:, 200:] = [10000, 42000, 65000]
        color = dict(type='color', sample=(a[0, 0]/65535).tolist())
        luma = dict(type='luma', bounds=[.5, 1.], feather=0)
        soft = local.mask_for(a, dict(parts=[dict(luma, feather=.35)]))
        self.assertTrue(0 < soft[0, -1] < 1)
        for p, expected in [(color, (1, 0)), (luma, (0, 1))]:
            mask = local.mask_for(a, dict(parts=[p]))
            np.testing.assert_allclose(mask[0, [0, -1]], expected)
        a[150:170, 210:230] = 32000
        for key in local._ADJUST:
            out = local.apply(a, recipe(grade={key: .7 if key == 'ev' else 45}))
            self.assertTrue((out != a).any(), key)

    def test_repairs_and_detection(self):
        a = self.a
        cv.circle(a, (220, 160), 3, (300,)*3, -1)
        self.assertTrue(local.spots(a))
        out = local.apply(a, recipe(method='heal'))
        self.assertAlmostEqual(int(out[160, 220, 0]), 21043, delta=2)
        a[80, 110] = [12345, 54321, 6000]
        cloned = local.apply(a, recipe(method='clone', source=[.25, .25]))
        np.testing.assert_array_equal(cloned[160, 220], a[80, 110])
        np.testing.assert_array_equal(cloned[:100], a[:100])
        cv.line(a, (50, 45), (400, 96), (200,)*3, 2)
        rings = local.spots(a, wires=True)
        self.assertTrue(rings)
        out = local.apply(a, recipe(dict(type='outline', rings=rings, feather=0), method='heal'))
        self.assertLess((out[:110, :, 0] < 1000).sum(), (a[:110, :, 0] < 1000).sum()/2)

    def test_subject_and_sky(self):
        self.a[:] = [30000, 44500, 60000]
        cv.circle(self.a, (210, 150), 70, (48000, 12000, 5900), -1)
        for kind, value in [('sky', 0), ('subject', 1)]:
            rings = local.select(self.a, kind)
            self.assertTrue(rings)
            mask = local.mask_for(self.a, dict(parts=[dict(type='outline', rings=rings)]))
            self.assertAlmostEqual(float(mask[150, 210]), value, places=4)
            self.assertAlmostEqual(float(mask[10, 10]), 1-value, places=4)

    @unittest.skipUnless(PHOTO.is_file(), 'Optional NASA portrait fixture')
    def test_two_people(self):
        with Image.open(PHOTO) as img:
            a = np.array(img.convert('RGB')).astype('H')*257
        pair = np.hstack([a, a])
        faces = local.faces(pair)
        self.assertEqual(len(faces), 2)
        for zone in ['skin', 'face', 'eyes', 'lips', 'nose', 'brows']:
            p = dict(type='person', face=faces[1], zone=zone)
            settings = dict(retouch=93) if zone in ('face', 'skin') else dict(grade={'ev': .6})
            result = local.apply(pair, recipe(p, **settings))
            np.testing.assert_array_equal(result[:, :512], a)
            self.assertGreater((result != pair).sum(), 100, zone)


if __name__ == '__main__':
    unittest.main()
