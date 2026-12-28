"""Offline tests for all Prism 11 computation modes, no external photos needed."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np
from PIL import Image

import compute11 as c
from test_dng import make_dng, HEIGHT, WIDTH


def mse(x, y):
    return ((x.astype(np.float32)-y)**2).mean()


class ComputeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rng = np.random.default_rng(678)
        self.texture = self.rng.integers(0, 256, (192, 384, 3), np.uint8)

    def image(self, data, name='照片.png'):
        dest = self.root/name
        Image.fromarray(data).save(dest)
        return dest

    def test_origin_hash_integrity(self):
        text = (c.MODELS/'MODELS.txt').read_text(encoding='utf8')
        size = 0
        for key, digest in c.HASHES.items():
            model = c.MODELS/f'patchnet-{key}.onnx'
            size += model.stat().st_size
            self.assertIn(digest, text)
            self.assertEqual(sha256(model.read_bytes()).hexdigest(), digest)
            self.assertFalse(c._net(key).empty())
        self.assertLess(size, 80_000_000)
        with patch.dict(c.HASHES, clean='corrupt'):
            self.assertRaisesRegex(ValueError, '校验', c._net, 'clean')

    def test_clean_real_inference(self):
        y, x = np.indices((352, 426))
        scene = np.where(x+y>365, 167, 80) + 16*np.cos(x*.09)
        noisy = np.clip(scene+self.rng.normal(0, 15, scene.shape), 0, 255).astype('u1')
        path = self.image(noisy)
        result = c.process([path], 'clean')[:, :, 0]
        self.assertLess(mse(result, scene), .5*mse(noisy, scene))
        self.assertLess(mse(result[319:321], scene[319:321]), .5*mse(noisy, scene))
        self.assertLess(mse(result[:, 319:321], scene[:, 319:321]), .5*mse(noisy, scene))
        self.assertLess(mse(noisy, c.process([path], 'clean', strength=1)[:, :, 0]), 1.)

    def test_superres_subpixel(self):
        y, x = np.indices((396, 700))
        scene = (110+35*np.cos((x+.3*y)*.21)+55*(x+y*.3>289)).astype('u1')
        low = cv.resize(scene, (350, 198), interpolation=cv.INTER_AREA)
        path = self.image(low)
        result = c.process([path], 'x2')[:, :, 0]
        self.assertEqual(result.shape, scene.shape)
        self.assertLess(mse(result, scene), mse(low.repeat(2, 0).repeat(2, 1), scene))
        self.assertGreater(mse(result, cv.resize(low, (700, 396), interpolation=cv.INTER_CUBIC)), .01)

    def test_dng_decode_not_embedded_preview(self):
        path = self.root/'未嵌预览.dng'
        make_dng(path)
        before = path.read_bytes()
        result = c.process([path], 'x2')
        self.assertEqual(result.shape, (HEIGHT*2, WIDTH*2, 3))
        self.assertGreater(result.std(), 15)
        self.assertEqual(path.read_bytes(), before)

    def test_bayer_mosaic_and_tiff(self):
        import tifffile
        path = self.root/'未嵌预览.dng'
        make_dng(path)
        before = path.read_bytes()
        model = c._Inference('bayer')
        model.bias = model(np.full((9, 9), .5, 'f'))[0, 4, 4]
        with c.rawengine.open_raw(path) as raw:
            clean = raw.raw_image_visible.copy()
            noisy = np.clip(clean+self.rng.normal(0, 920, clean.shape), 0, 65535).astype('u2')
            raw.raw_image_visible[:] = noisy
            c._mosaic(raw, model, .7, c._silent)
            self.assertLess(mse(raw.raw_image_visible, clean), .7*mse(noisy, clean))
        result = c.process([path], 'bayer', edge=0)
        self.assertEqual(result.dtype, np.uint16)
        self.assertEqual(result.shape, (HEIGHT, WIDTH, 3))
        self.assertGreater(len(np.unique(result)), 256)
        dest = c.save_new(result, self.root, path, 'bayer')
        self.assertEqual(dest.suffix, '.tif')
        self.assertTrue(c.rawengine.is_prism_tiff(dest))
        np.testing.assert_array_equal(tifffile.imread(dest), result)
        self.assertEqual(path.read_bytes(), before)
        self.assertRaisesRegex(ValueError, 'Bayer', c.process, [self.image(self.texture)], 'bayer')

    def test_inference_fallback(self):
        with patch.object(cv.ocl, 'useOpenCL', return_value=False):
            net = c._Inference('x2', True)
            self.assertIn('CPU', net.target)
        plane = self.rng.random((49, 53), dtype='f')
        cpu = net(plane)
        net.target = 'OpenCL 优先'
        from unittest.mock import Mock
        net.net = Mock()
        net.net.forward.side_effect = cv.error('simulated unavailable device')
        np.testing.assert_array_equal(net(plane), cpu)
        self.assertIn('CPU', net.target)

    def test_pano_and_registration(self):
        base = cv.GaussianBlur(self.rng.integers(0, 256, (320, 780, 3), 'u1'), (3, 3), .6)
        p = self.image(base[:, :520], '左.png')
        q = self.image(base[:, 260:], '右.png')
        wide = c.process([p, q], 'pano')
        self.assertAlmostEqual(wide.shape[1], 780, delta=5)
        self.assertAlmostEqual(wide.shape[0], 320, delta=5)
        r = self.image(base[:, 8:528], '右移.png')
        aligned = c.process([p, r], 'mean')
        self.assertLess(mse(aligned[:, 16:-16], base[:, 16:504]), 10)
        blank = self.image(np.zeros_like(base[:, :520]))
        self.assertRaisesRegex(ValueError, '配准', c.process, [p, blank], 'pano')

    def test_stack_and_map(self):
        base = self.texture
        blurred = cv.GaussianBlur(base, (0, 0), 4)
        a = np.hstack([base[:, :192], blurred[:, 192:]])
        b = np.hstack([blurred[:, :192], base[:, 192:]])
        paths = [self.image(a, '近.png'), self.image(b, '远.png')]
        sharp = c.process(paths, 'focus', align=False)
        self.assertLess(mse(sharp, base), .1*mse(a, base))
        depth = c.process(paths, 'depth', align=False)
        self.assertLess(depth[:, :172].mean(), 10)
        self.assertGreater(depth[:, 212:].mean(), 245)
        lens = c.process(paths, 'bokeh', focus=0, align=False)
        explicit = c.process([self.image(sharp), self.image(depth, '图.png')], 'map', focus=0)
        for im in (lens, explicit):
            self.assertGreater(im[:, :172].std(), im[:, 212:].std()*3)

    def test_hdr_polar_and_temporal_modes(self):
        base = self.texture//2
        bright = base.copy()
        bright[:, 50:145] += 110
        paths = [self.image(bright, '玻璃.png'), self.image(base)]
        polar = c.process(paths, 'polar', align=False)
        self.assertLess(mse(polar, base), 1.)
        light = c.process(paths, 'light', align=False)
        np.testing.assert_array_equal(light, bright)
        paths.append(self.image(base, '固定.png'))
        np.testing.assert_array_equal(c.process(paths, 'median', align=False), base)
        paths[-1] = self.image(self.texture, '正常.png')
        hdr = c.process(paths, 'hdr', align=False)
        self.assertTrue(base.mean() < hdr.mean() < self.texture.mean())
        self.assertGreater(hdr.std(), 20)

    def test_no_overwrite_and_cancel(self):
        path = self.image(self.texture)
        collision = self.root/'照片-Prism-clean-001.png'
        collision.write_bytes(b'existing')
        def save(_):
            return c.save_new(self.texture, self.root, path, 'clean')
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(save, range(4)))
        self.assertEqual(len(set(results)), 4)
        self.assertEqual(collision.read_bytes(), b'existing')
        with Image.open(path) as original:
            np.testing.assert_array_equal(np.array(original), self.texture)
        for dest in results:
            with Image.open(dest) as im:
                self.assertTrue(im.info.get('icc_profile'))
                np.testing.assert_array_equal(np.array(im), self.texture)
        def interrupt(pct, msg):
            if pct == 100:
                raise c.Cancelled()
        self.assertRaises(c.Cancelled, c.save_new, self.texture, self.root, path, 'light', interrupt)
        self.assertFalse(list(self.root.glob('*light*')))

    def test_invalid_and_orientation(self):
        path = self.image(self.texture)
        other = self.image(self.texture[:90], '短.png')
        self.assertRaises(ValueError, c.process, [path], 'pano')
        self.assertRaises(ValueError, c.process, [path, path], 'mean')
        self.assertRaises(ValueError, c.process, [path, other], 'map')
        jpeg = self.root/'转向.jpg'
        tags = Image.Exif()
        tags[274] = 6
        Image.fromarray(self.texture).save(jpeg, exif=tags)
        self.assertEqual(c.process([jpeg], 'clean', edge=192).shape, (192, 96, 3))


if __name__ == '__main__':
    unittest.main()
