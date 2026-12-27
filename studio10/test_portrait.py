"""Set PRISM_ASTRONAUT to the original scikit-image NASA astronaut.png to test portraits."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import numpy as np
from PIL import Image
from portrait import beautify, _MODEL


class PortraitTests(unittest.TestCase):
    def test_model_and_no_face(self):
        self.assertEqual(sha256(_MODEL.read_bytes()).hexdigest(),
                         '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4')
        for dtype in (np.uint8, np.uint16):
            rgb = np.full((300, 410, 3), 100, dtype)
            result, n = beautify(rgb, 100)
            self.assertEqual(n, 0)
            np.testing.assert_array_equal(result, rgb)

    def test_off_and_validation(self):
        rgb = np.zeros((48, 52, 3), np.uint8)
        self.assertIs(beautify(rgb, 0)[0], rgb)
        for bad in (-1, 101, 44.2):
            self.assertRaises(ValueError, beautify, rgb, bad)
        self.assertRaises(ValueError, beautify, rgb[:, :, 0], 40)

    def test_mask_and_adaptation(self):
        from portrait import _retouch
        face=np.array([0,0,256,256,80,84,176,84,128,132,94,182,162,182,.95],np.float32)
        def run(rgb,controls):
            out=rgb.copy();_retouch(out,face,1,controls);return out
        dark=np.full((256,256,3),24000,np.uint16)
        light=np.full_like(dark,47600)
        gain=(0,0,0,0,100,0)
        d=run(dark,gain);l=run(light,gain)
        self.assertGreater(d[50,128,0]-24000,l[50,128,0]-47600)
        for px,py in face[4:14].astype(int).reshape(5,2):
            np.testing.assert_array_equal(d[py,px],dark[py,px])
        np.testing.assert_array_equal(d[:2,:],dark[:2,:])
        dark[114:119,75:82]=20000
        shadows=run(dark,(0,0,0,100,0,0))
        self.assertGreater(shadows[116,78,0],20000)
        self.assertEqual(shadows[50,128,0],24000)
        dark[44:49,124:129]=19400
        spot=run(dark,(0,100,0,0,0,0))
        self.assertGreater(spot[46,126,0],19400)
        dark[133:143,176:186,0]=27500
        tint=run(dark,(0,0,100,0,0,0))
        self.assertLess(tint[140,180,0],27500)
        self.assertGreater(tint[140,180,1],24000)
        noisy=np.random.default_rng(55).integers(22500,25500,(256,256,1),dtype=np.uint16).repeat(3,axis=2)
        blurred=run(noisy,(100,0,0,0,0,0));textured=run(noisy,(100,0,0,0,0,100))
        self.assertLess(blurred.std(),textured.std());self.assertLess(textured.std(),noisy.std())

    def test_detail_validation(self):
        blank=np.zeros((30,30,3),np.uint8)
        for details in ([],[1]*7,[101]*6,[-1]*6,[1.2]*6,[True]*6,None):
            self.assertRaises(ValueError,beautify,blank,70,details)

    @unittest.skipUnless(os.getenv('PRISM_ASTRONAUT'), 'Optional external NASA portrait fixture')
    def test_portrait_and_parallel_export(self):
        with Image.open(os.environ['PRISM_ASTRONAUT']) as im:
            a = np.asarray(im.convert('RGB'))
        negative = a[210:]
        result, n = beautify(negative, 100)
        self.assertEqual(n, 0)
        np.testing.assert_array_equal(result, negative)
        two = np.hstack((a, a))
        deep = a.astype(np.uint16) * 257
        for rgb in (a, deep):
            before = rgb.copy()
            out, n = beautify(rgb, 90)
            self.assertEqual(n, 1)
            self.assertEqual(out.dtype, rgb.dtype)
            np.testing.assert_array_equal(rgb, before)
            changed = np.any(out != rgb, axis=2)
            self.assertGreater(changed.sum(), 1000)
            changed[50:185, 160:280] = False
            self.assertFalse(changed.any())
            if rgb.dtype == np.uint16:
                self.assertGreater(np.count_nonzero(out % 257), 1000)
        cases = (a, deep, negative, two)
        expected = [beautify(rgb, 60) for rgb in cases]
        self.assertEqual([n for _, n in expected], [1, 1, 0, 2])
        with ThreadPoolExecutor(max_workers=3) as pool:
            for (image, count), (ref, n) in zip(pool.map(lambda x: beautify(x, 60), cases*3), expected*3):
                self.assertEqual(count, n)
                np.testing.assert_array_equal(image, ref)


if __name__ == '__main__':
    unittest.main()
