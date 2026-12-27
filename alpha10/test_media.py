import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageFilter

from media import Document, adjust, load_cube, save


class MediaTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.red = Image.new('RGB', (12, 8), 'red')
        self.blue = Image.new('RGB', (12, 8), 'blue')

    def document(self, name, image, **kwargs):
        path = self.root / name
        image.save(path, **kwargs)
        doc = Document(str(path))
        self.addCleanup(doc.close)
        return doc

    def test_playback(self):
        for name, options in [('a.gif', {}), ('b.webp', {'lossless': True}),
                              ('c.png', {}), ('d.png', {'default_image': True})]:
            with self.subTest(name=name):
                frames = [self.red, self.blue]
                if options.get('default_image'):
                    frames.insert(0, Image.new('RGB', self.red.size, 'green'))
                doc = self.document(name, frames[0], save_all=True, append_images=frames[1:],
                                    duration=[60, 130], loop=0, **options)
                self.assertEqual(doc.count, 2)
                self.assertEqual([doc.duration(i) for i in (1, 0)], [130, 60])
                first = doc.frame(0)
                first.putpixel((0, 0), (0, 0, 0))
                self.assertEqual(doc.frame(0).getpixel((0, 0))[:3], (255, 0, 0))
                second = doc.frame(1)
                doc.close()
                self.assertEqual(second.getpixel((0, 0))[:3], (0, 0, 255))
                self.assertEqual(first.getpixel((1, 0))[:3], (255, 0, 0))

    def test_main_image_only(self):
        for fmt in ('TIFF', 'MPO'):
            with self.subTest(fmt=fmt):
                doc = self.document('pair.' + fmt, self.red, format=fmt, save_all=True,
                                    append_images=[self.blue])
                with Image.open(self.root / ('pair.' + fmt)) as encoded:
                    self.assertEqual(encoded.n_frames, 2)
                self.assertEqual(doc.count, 1)
                self.assertGreater(doc.frame(0).getpixel((0, 0))[0], 250)
                with self.assertRaises(IndexError):
                    doc.frame(1)
                with self.assertRaises(IndexError):
                    doc.duration(-1)

    def test_orientation(self):
        exif = Image.Exif()
        exif[274] = 6
        self.red.paste(self.blue, (0, 4, 12, 12))
        for ext in ('jpg', 'png', 'tiff'):
            with self.subTest(ext=ext):
                doc = self.document('portrait.' + ext, self.red, exif=exif)
                self.assertEqual(doc.size, (8, 12))
                frame = doc.frame(0)
                self.assertEqual(frame.size, doc.size)
                self.assertGreater(frame.getpixel((0, 0))[2], 220)
                self.assertNotIn(274, frame.getexif())

    def test_transparency_and_export(self):
        indexed = self.red.quantize()
        doc = self.document('indexed.png', indexed, transparency=0)
        frame = doc.frame(0)
        self.assertEqual(frame.mode, 'RGBA')
        for ext in ('PNG', 'jpg', 'jpeg'):
            path = self.root / ('out.' + ext)
            save(frame, str(path))
            with Image.open(path) as result:
                expected = (255, 0, 0, 0) if ext == 'PNG' else (255, 255, 255)
                self.assertEqual(result.getpixel((0, 0)), expected)

    def test_adjust(self):
        source = Image.new('RGBA', (3, 3), (128, 0, 0, 73))
        for ev, contrast, saturation, expected in [
                (0, 0, 0, (128, 0, 0)), (1, 0, 0, (176, 0, 0)),
                (0, -100, 0, (128, 128, 128)), (0, 0, -100, (38, 38, 38))]:
            result = adjust(source, ev, contrast, saturation, None, 100)
            self.assertEqual(result.getpixel((0, 0)), (*expected, 73))
            self.assertIsNot(result, source)

    def test_cube(self):
        path = self.root / 'swap.cube'
        rows = ''.join(f'{b} {g} {r}\n' for b in range(2) for g in range(2) for r in range(2))
        header = 'TITLE "Swap"\nLUT_3D_SIZE 2 # blue to red\n'
        path.write_text(header + rows, encoding='utf-8-sig')
        lut = load_cube(path)
        self.assertIsInstance(lut, ImageFilter.Color3DLUT)
        for strength, expected in [(0, (255, 0, 0)), (50, (127, 0, 127)), (100, (0, 0, 255))]:
            result = adjust(self.red, 0, 0, 0, lut, strength)
            self.assertEqual(result.getpixel((0, 0)), expected)
        path.write_text(header + 'DOMAIN_MAX 0.5 1 1\n' + rows)
        source = Image.new('RGBA', (1, 1), (128, 0, 0, 41))
        self.assertEqual(adjust(source, 0, 0, 0, load_cube(path), 100).getpixel((0, 0)),
                         (0, 0, 255, 41))
        for data in (header, header + rows + '0 0 0', header + rows.replace('1', 'nan')):
            path.write_text(data)
            with self.assertRaises(ValueError):
                load_cube(path)


if __name__ == '__main__':
    unittest.main()
