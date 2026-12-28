"""Run with ../.rawenv/Scripts/python -B -m unittest -v test_delivery11."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np
from PIL import Image, TiffImagePlugin
from PySide6.QtGui import QFontDatabase, QColorSpace
from PySide6.QtWidgets import QApplication
import tifffile

import delivery11 as d
from library import DEFAULT, identity

APP = QApplication.instance() or QApplication(['delivery-test', '-platform', 'offscreen'])
if not QFontDatabase.families():
    font = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts'/'msyh.ttc'
    if font.is_file():
        QFontDatabase.addApplicationFont(str(font))


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root/'山谷.png'
        self.out = self.root/'交付'
        self.out.mkdir()
        ex = Image.Exif()
        rat = TiffImagePlugin.IFDRational
        ex[271] = 'Camera'
        ex[315] = 'Author'
        ex[274] = 6
        ex[34665] = {33434: rat(1, 125), 34855: 100, 36867: '2025:06:04 12:12:12'}
        ex[34853] = {1: 'N', 2: (rat(12), rat(30), rat(0)), 3: 'E', 4: (rat(30), rat(32), rat(0))}
        Image.new('RGBA', (600, 400), (255, 0, 0, 115)).save(self.src, exif=ex)
        self.host = SimpleNamespace(data_dir=self.root, selected_paths=[str(self.src)], paths=[self.src],
                                    key=identity(self.src), values=DEFAULT,
                                    s=dict(asset=str(self.src), frame=0, rating=4),
                                    store=SimpleNamespace(read=lambda k: (DEFAULT, [], [], 2, True)))


class Encoding(TempCase):
    def write(self, spec, name='edit', intermediate=None):
        path = self.out/(name+d.FORMATS[spec.format])
        spec.validate()
        d.encode(self.src, intermediate or self.src, path, spec, lambda stage: None)
        return path

    def test_formats_exif_gps_icc(self):
        for fmt in d.FORMATS:
            with self.subTest(fmt=fmt):
                spec = d.Spec(format=fmt, space='Display P3', gps=True, dpi=240,
                              size=d.SIZES[1], width=300, author='Photographer')
                path = self.write(spec, fmt)
                with closing(Image.open(path)) as im:
                    im.load()
                    self.assertEqual(im.size, (300, 200))
                    self.assertEqual(im.mode, 'RGB' if fmt == 'JPEG' else 'RGBA')
                    self.assertGreater(im.getpixel((1, 1))[1], 20)
                    self.assertEqual(QColorSpace.fromIccProfile(im.info['icc_profile']), QColorSpace(QColorSpace.DisplayP3))
                    ex = im.getexif()
                    self.assertNotIn(274, ex)
                    self.assertEqual(ex[315], 'Photographer')
                    self.assertEqual(ex[282], 240)
                    self.assertEqual(ex.get_ifd(34665)[34855], 100)
                    self.assertEqual(ex.get_ifd(34853)[1], 'N')
                if fmt.startswith('TIFF'):
                    self.assertEqual(tifffile.imread(path).dtype.itemsize, 2 if fmt == 'TIFF 16' else 1)

    def test_privacy_and_profiles(self):
        for i, mode in enumerate(d.METADATA):
            path = self.write(d.Spec(format='PNG', metadata=mode, embed=False), str(i))
            with Image.open(path) as im:
                self.assertNotIn('icc_profile', im.info)
                ex = im.getexif()
                self.assertNotIn(34853, ex)
                self.assertEqual(315 in ex, i < 2)
                self.assertEqual(271 in ex, i == 0)
        profile = self.root/'output.icc'
        profile.write_bytes(bytes(QColorSpace(QColorSpace.AdobeRgb).iccProfile()))
        path = self.write(d.Spec(format='PNG', space='自定 ICC', profile=str(profile)))
        with Image.open(path) as im:
            self.assertEqual(im.info['icc_profile'], profile.read_bytes())
            self.assertLess(im.getpixel((1, 1))[0], 250)
        profile.write_bytes(b'not RGB')
        with self.assertRaises(ValueError):
            self.write(d.Spec(space='自定 ICC', profile=str(profile)))

    def test_tiff16_and_watermarks(self):
        source = self.root/'develop.tif'
        pixels = np.full((400, 600, 3), 12345, np.uint16)
        tifffile.imwrite(source, pixels)
        spec = d.Spec(format='TIFF 16')
        path = self.write(spec, 'master', source)
        np.testing.assert_array_equal(tifffile.imread(path), pixels)
        logo = self.root/'logo.png'
        Image.new('RGBA', (120, 60), (255, 0, 0, 120)).save(logo)
        path = self.write(replace(spec, text='Studio', font='Microsoft YaHei', logo=str(logo)), 'mark', source)
        marked = tifffile.imread(path)
        np.testing.assert_array_equal(marked[:200], pixels[:200])
        self.assertTrue((marked[..., 0] > marked[..., 1]).any())
        self.assertTrue((marked[..., 1] > 12345).any())
        path = self.write(replace(spec, space='ProPhoto RGB'), 'wide', source)
        self.assertTrue((tifffile.imread(path) % 257).any())

    def test_size_and_sharpening(self):
        spec = d.Spec(size=d.SIZES[8], width=50, height=25, dpi=254)
        self.assertEqual(d.geometry(600, 400, spec), ((0, 50, 600, 300), (500, 250)))
        with self.assertRaises(ValueError):
            d.geometry(100, 100, spec)
        self.assertEqual(d.geometry(100, 100, replace(spec, upscale=True))[1], (500, 250))
        pixels = np.full((400, 600, 4), 150, np.uint8)
        pixels[:, :300, :3] = 70
        result = d.resize_and_sharpen(pixels.copy(), d.Spec(sharpen='光面纸'))
        self.assertLess(result[5, 299, 0], 70)
        self.assertGreater(result[5, 300, 0], 150)
        np.testing.assert_array_equal(result[..., 3], pixels[..., 3])


def fake_render(src, frame, recipe, out, revision, options=None):
    assert identity(Path(src)) == revision
    with Image.open(src) as im:
        im.save(out)


class QueueTests(TempCase):
    def create(self, renderer=fake_render):
        self.q = d.DeliveryQueue(self.root, renderer)
        self.addCleanup(self.q.shutdown)
        return self.q

    def jobs(self, specs=(d.Spec(),), **kwargs):
        return d.capture(self.host, d.selections(self.host), specs, self.out, **kwargs)

    def wait(self, condition):
        # Run the real Qt loop; repeated QTest.qWait calls can starve the
        # Python renderer on a cold import by holding the GIL on Windows.
        from PySide6.QtCore import QEventLoop, QTimer
        loop = QEventLoop()
        timeout = QTimer(loop, singleShot=True, interval=15000)
        timeout.timeout.connect(loop.quit)
        check = QTimer(loop, interval=20)
        check.timeout.connect(lambda: loop.quit() if condition() else None)
        timeout.start()
        check.start()
        if not condition():
            loop.exec()
        self.assertTrue(condition(), self.q.rows())

    def idle(self):
        self.wait(lambda: not self.q.timer.isActive())
        self.assertFalse(list(self.out.glob('.prism11-*')))
        return self.q.rows()

    def test_virtual_copy_and_template(self):
        self.host.selected_variants = [(str(self.src), ''), (str(self.src), 'B')]
        self.host.key += '::B'
        self.host.values = (*DEFAULT, '{"edit": 22}')
        self.host.s['frame'] = 2
        specs = (d.Spec(), d.Spec(format='PNG', label='proof'))
        jobs = self.jobs(specs, template='{seq:03}-{name}-{variant}-{stars}-{spec}', start=10)
        self.assertEqual(len(jobs), 4)
        self.assertEqual(jobs[0]['recipe'], DEFAULT)
        self.assertEqual(jobs[3]['recipe'], self.host.values)
        self.assertEqual(jobs[3]['frame'], 2)
        self.assertEqual(jobs[3]['revision'], identity(self.src))
        self.assertEqual(Path(jobs[3]['dest']).name, '011-山谷-B-4-proof.png')
        for invalid in ['../photo', r'C:\\test', '{x}', 'CON', '']:
            with self.assertRaises(ValueError):
                self.jobs(template=invalid)
        seen = []
        def render(*args):
            seen.append(args[:3])
            fake_render(*args)
        q = self.create(render)
        q.enqueue(jobs)
        self.host.values = DEFAULT
        self.assertEqual([r['state'] for r in self.idle()], ['done']*4)
        self.assertEqual(seen[-1][2][-1], '{"edit": 22}')

    def test_conflicts_and_retry(self):
        q = self.create()
        photo = self.src.read_bytes()
        self.out = self.root
        for policy in d.POLICY:
            q.enqueue(self.jobs([d.Spec(format='PNG')], template='{name}', policy=policy))
        rows = self.idle()
        self.assertEqual([r['state'] for r in rows], ['done', 'skipped', 'failed'])
        self.assertTrue((self.root/'山谷 (1).png').is_file())
        self.assertEqual(self.src.read_bytes(), photo)
        q.clear_finished()
        q.renderer = lambda *a: (_ for _ in ()).throw(ValueError('testing'))
        q.enqueue(self.jobs())
        self.assertIn('testing', self.idle()[-1]['detail'])
        q.renderer = fake_render
        q.retry({q.rows()[-1]['id']})
        self.assertEqual(self.idle()[-1]['state'], 'done')

    def test_pause_cancel_resume_shutdown(self):
        q = self.create()
        q.enqueue(self.jobs()*3)
        q._tick()
        q.pause()
        q.cancel({1, 3})
        self.assertEqual([r['state'] for r in self.idle()], ['canceled', 'pending', 'canceled'])
        self.assertEqual(list(self.out.iterdir()), [])
        q.resume()
        q._tick()
        q.shutdown()
        q.shutdown()
        self.assertFalse(list(self.out.iterdir()))
        q = self.create()
        self.assertTrue(q.paused)
        self.assertEqual(q.rows()[1]['state'], 'pending')
        q.resume()
        self.assertEqual(self.idle()[1]['state'], 'done')

    def test_crash_recovery_and_revision(self):
        q = self.create()
        q.pause()
        q.enqueue(self.jobs()*2)
        first, second = q.rows()
        d._folder(first).mkdir()
        d._output(first).write_bytes(b'staged')
        stamp = d._fingerprint(d._output(first))
        q._set(first, 'publishing', 'ok', first['dest'], stamp)
        d._publish(d._output(first), Path(first['dest']))
        q._set(second, 'running')
        q.shutdown()
        q = self.create()
        self.assertTrue(q.paused)
        self.assertEqual([r['state'] for r in q.rows()], ['done', 'pending'])
        self.src.write_bytes(b'changed')
        q.resume()
        self.assertEqual(self.idle()[-1]['state'], 'failed')
        self.assertEqual(Path(first['dest']).read_bytes(), b'staged')

    def test_real_snapshot(self):
        q = self.create(d.render_source)
        q.enqueue(self.jobs([d.Spec(format='PNG', text='Studio', size=d.SIZES[1], width=300)]))
        row = self.idle()[0]
        self.assertEqual(row['state'], 'done', row['detail'])
        with Image.open(row['output']) as im:
            self.assertEqual(im.size, (200, 300))
            self.assertNotIn(274, im.getexif())
            self.assertNotIn(34853, im.getexif())
            self.assertEqual(im.getpixel((0, 0)), (255, 0, 0, 115))

    def test_real_tiff16_roundtrip(self):
        from rawengine import save16, is_prism_tiff
        pixels = np.arange(480*320*3, dtype=np.uint16).reshape(320, 480, 3)
        src = self.root/'raw-master.tif'
        save16(pixels, src)
        self.host.selected_paths = [str(src)]
        q = self.create(d.render_source)
        q.enqueue(self.jobs([d.Spec(format='TIFF 16')]))
        row = self.idle()[0]
        self.assertEqual(row['state'], 'done', row['detail'])
        self.assertTrue(is_prism_tiff(row['output']))
        np.testing.assert_array_equal(tifffile.imread(row['output']), pixels)

    def test_panel_presets_and_controls(self):
        panel = d.Panel(self.host)
        self.addCleanup(panel.close)
        self.addCleanup(panel.shutdown)
        self.q = panel.queue
        self.q.renderer = fake_render
        panel.resize(960, 530)
        panel.show()
        APP.processEvents()
        self.assertLessEqual(panel.width(), 960)
        panel.folder.setText(str(self.out))
        panel.template.setText('{seq:03}-{name}-{spec}')
        panel.fields['format'].setCurrentText('PNG')
        panel.fields['size'].setCurrentText('长边')
        panel.fields['width'].setValue(300)
        panel._add_spec()
        panel.fields['format'].setCurrentText('JPEG')
        panel.fields['width'].setValue(150)
        panel.fields['label'].setText('preview')
        panel.save_preset('客户组合')
        panel._remove_spec()
        panel._load_preset()
        self.assertEqual([s.width for s in panel.specs], [300, 150])
        self.assertEqual(len(panel.fields), len(d.Spec.__dataclass_fields__))
        panel.pause_button.click()
        panel.enqueue_button.click()
        self.assertEqual(panel.table.topLevelItemCount(), 2)
        panel.pause_button.click()
        panel.hide()
        rows = self.idle()
        self.assertEqual([r['state'] for r in rows], ['done', 'done'])
        for row, size in zip(rows, [(300, 200), (150, 100)]):
            with Image.open(row['output']) as im:
                self.assertEqual(im.size, size)
        panel.shutdown()
        panel.shutdown()
        self.host.selected_variants = [(str(self.src), 'a'), (str(self.src), 'b')]
        new = d.Panel(self.host)
        self.addCleanup(new.shutdown)
        self.addCleanup(new.close)
        new.preset.setCurrentText('客户组合')
        new._load_preset()
        new.show()
        self.assertEqual(len(new.pairs), 2)
        self.assertEqual(new.template.text(), '{seq:03}-{name}-{spec}')
        self.assertEqual(new.specs[1].label, 'preview')
        self.assertEqual(new.table.topLevelItemCount(), 2)
        new.queue.clear_finished()
        self.assertEqual(new.table.topLevelItemCount(), 0)


if __name__ == '__main__':
    unittest.main()
