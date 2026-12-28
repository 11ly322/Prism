"""No device enumeration, external processes, Windows settings or network access."""
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QMimeData
import connect11 as c
from library import DEFAULT
from test_dng import make_dng


def png(color='red'):
    buf = io.BytesIO()
    Image.new('RGB', (18, 20), color).save(buf, 'PNG')
    return buf.getvalue()


class Temp(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.folder = self.root/'中文 目录'
        self.folder.mkdir()


class Workflow(Temp):
    def test_partial_then_replace(self):
        p = self.folder/'photo.png'
        p.write_bytes(png())
        w = c.Inbox(self.folder)
        self.assertEqual(w.poll(1), ([], [], 0))
        (self.folder/'.part.png').write_bytes(png())
        (self.folder/'ignored.exe').write_bytes(b'')
        p.write_bytes(png()[:10])
        self.assertEqual(w.poll(2), ([], [], 1))
        self.assertEqual(len(w.poll(4)[1]), 1)
        p.write_bytes(png('blue'))
        self.assertEqual(w.poll(5), ([], [], 1))
        self.assertEqual(w.poll(6), ([], [], 1))
        self.assertEqual(w.poll(7), ([p], [], 0))
        self.assertEqual(w.poll(8), ([], [], 0))
        p.unlink()
        self.assertEqual(w.poll(9), ([], [], 0))

    def test_raw_and_no_overwrite(self):
        p = self.root/'ABC.dng'
        make_dng(p)
        w = c.Inbox(self.folder)
        a = c.copy_photo(p, self.folder)
        b = c.copy_photo(p, self.folder)
        self.assertNotEqual(a, b)
        self.assertEqual(a.read_bytes(), p.read_bytes())
        self.assertEqual(w.poll(0)[2], 2)
        self.assertEqual(set(w.poll(2)[0]), {a, b})
        bad = self.root/'xyz.png'
        bad.write_bytes(b'not a file')
        with self.assertRaises(OSError):
            c.copy_photo(bad, self.folder)
        self.assertEqual(set(self.folder.iterdir()), {a,b})

    def test_virtual_drop(self):
        mime = QMimeData()
        data = png()
        def descriptor(name):
            blob = bytearray(596)
            struct.pack_into('<II', blob, 0, 1, 0x40)
            struct.pack_into('<II', blob, 68, 0, len(data))
            name = name.encode('utf-16-le')
            blob[76:76+len(name)] = name
            mime.setData(c.DESCRIPTORS, bytes(blob))
        descriptor('相机.png')
        mime.setData(c.CONTENTS+';index=0', data)
        photo, = c.drop_sources(mime)
        saved = c.copy_photo(photo, self.folder)
        self.assertEqual(saved.read_bytes(), data)
        for name in ['..\\x.png', 'X:/x.png', 'a:b.png', 'NUL.png', 'run.exe', '.part.jpg']:
            descriptor(name)
            with self.assertRaises(ValueError):
                c.drop_sources(mime)
        descriptor('truncated.png')
        mime.setData(c.CONTENTS+';index=0', b'abc')
        with self.assertRaises(ValueError):
            c.drop_sources(mime)

    def test_roundtrip(self):
        p = self.root/'source.png'
        p.write_bytes(png())
        out = c.external_copy(p, self.folder)
        watch = c.Inbox()
        watch.follow(out)
        self.assertEqual(watch.poll(0), ([], [], 0))
        out.unlink()
        watch.poll(1)
        out.write_bytes(png('green'))
        self.assertEqual(watch.poll(2)[2], 1)
        self.assertEqual(watch.poll(4), ([out], [], 0))
        self.assertEqual(p.read_bytes(), png())


class Plugins(Temp):
    def test_install_enable_change_remove(self):
        from unittest.mock import Mock
        store = c.Extensions(self.folder)
        self.assertEqual(len(store.entries), 2)
        path = self.root/'add.json'
        obj = dict(api=1, name='custom', version='1.0.0', id='extra', params={'ev':1.3})
        path.write_bytes(c.encoded(obj))
        key = store.install(path)
        self.assertFalse(store.active(key))
        host = Mock(s={'ready':True}, values=DEFAULT)
        with self.assertRaises(ValueError):
            store.apply(key, host)
        store.enable(key)
        store = c.Extensions(self.folder)
        store.apply(key, host)
        host.commit.assert_called_once_with((1.3,)+DEFAULT[1:])
        obj['params']['ev'] = 0
        (store.local/'extra.json').write_bytes(c.encoded(obj))
        store.refresh()
        self.assertFalse(store.active(key))
        store.remove(key)
        self.assertNotIn(key, store.entries)
        store.enable('dusk-portrait')
        store.disable()
        self.assertFalse(c.Extensions(self.folder).enabled)

    def test_strict_schema(self):
        path = self.root/'test.json'
        obj = dict(api=1, name='x', version='1.0.0', id='extra', params={'ev':1})
        for fields in [dict(api=True),dict(id='../foo'),dict(id='nul'),dict(name='<img>'),
                       dict(params={'lut':'x'}), dict(params={'ev':True}),dict(params={'contrast':float('nan')}),
                       dict(params={'film':100}), dict(command='something'),dict(params={'ev':6})]:
            path.write_text(json.dumps({**obj, **fields}))
            with self.assertRaises(ValueError, msg=str(fields)):
                c.manifest(path)
        path.write_text('{"id":1,"id":2}')
        with self.assertRaises(ValueError):
            c.small_json(path)

    def test_model(self):
        self.assertIn(c.YUNET_SHA, c.verify_model(c.BUILTIN))
        src = self.root/'custom.onnx'
        src.write_bytes(b'archive only')
        with patch('cv2.FaceDetectorYN.create') as detector:
            dest = c.model_archive(src,self.folder)
            self.assertIn(dest.name[:64], c.verify_model(dest))
            with self.assertRaises(ValueError):
                c.model_archive(src,self.folder)
            dest.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                c.verify_model(dest)
            detector.assert_not_called()
