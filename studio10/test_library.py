from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from library import Library, PRESETS, DEFAULT, identity, valid

class History(unittest.TestCase):
    def test_roundtrip(self):
        with TemporaryDirectory() as folder:
            a = Path(folder)/'a.jpg'; a.write_bytes(b'first')
            key = identity(a)
            db = Library(folder)
            self.assertTrue(all(map(valid,PRESETS)))
            self.assertTrue(db.write(key,PRESETS[2],[DEFAULT],[PRESETS[1]],4))
            db.close(); db=Library(folder)
            self.assertEqual(db.read(key),(PRESETS[2],[DEFAULT],[PRESETS[1]],4,True))
            self.assertEqual(a.read_bytes(),b'first')
            a.write_bytes(b'changed')
            self.assertEqual(db.read(identity(a)),(DEFAULT,[],[],0,True))
            db.close()

    def test_ram(self):
        db=Library(None)
        self.assertFalse(db.write('a',PRESETS[1],[],[],5))
        self.assertEqual(db.read('a'),(PRESETS[1],[],[],5,False))
        self.assertEqual(db.read('b')[0],DEFAULT)
