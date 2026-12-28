"""Headless catalog tests; no external pictures or user settings required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from PIL import Image

from batch import undo_batch
from library import DEFAULT, PRESETS, Library, identity
from catalog11 import Catalog, check_revisions, digest, scan
from test_dng import make_dng


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Library(self.root)
        self.addCleanup(self.store.close)
        self.cat = Catalog(self.root, self.store)
        self.addCleanup(lambda: self.cat.close())
        self.a, self.b = self.root/'相机'/'day1', self.root/'backup'
        self.a.mkdir(parents=True)
        self.b.mkdir()
        for i in range(3):
            ex = Image.Exif()
            ex[272] = 'Test Alpha'
            ex[42036] = '35mm'
            ex[36867] = '2026:01:02 12:30:0' + str([0, 1, 9][i])
            ex[34855], ex[274] = 800, 6
            Image.new('RGB', (100, 60), (i*55, 20, 60)).save(self.a/f'{i}.jpg', exif=ex)
        self.first = self.a/'0.jpg'
        self.duplicate = self.b/'other.jpg'
        self.duplicate.write_bytes(self.first.read_bytes())
        (self.b/'broken.png').write_bytes(b'not a png')
        self.result = self.import_files()

    def import_files(self):
        return scan([self.a.parent, self.a, self.b], {r[1] for r in self.cat.revisions()},
                    Event(), lambda batch, counts: self.cat.ingest(batch))

    def test_cached_yunet_similarity_and_suggestions(self):
        from catalog11 import assess
        from PIL import ImageFilter
        image = Image.new('RGB',(480,320),'#b3b3b3')
        for x in range(0,480,32):
            image.paste('#505050',(x,0,x+14,320))
        image.save(self.a/'scene-one.png')
        image.filter(ImageFilter.GaussianBlur(3)).save(self.a/'scene-two.png')
        Image.new('RGB',image.size,'black').save(self.a/'scene-three.png')
        self.import_files()
        rows = self.cat.query({'search':'scene-'})
        self.cat.mark(rows,'flag',-1)
        for r in rows:
            Path(r['path']).write_bytes(b'preview-only test')
        args = self.root/'catalog11.sqlite',[r['file'] for r in rows]
        result,missing = assess(*args,Event(),lambda n:None)
        self.assertEqual(missing,0)
        self.cat.apply_assessment(result)
        ranked = self.cat.query({'suggest':'similar'},7)
        self.assertEqual(len(ranked),2)
        self.assertGreater(ranked[0]['sharp'],ranked[1]['sharp'])
        self.assertTrue(ranked[0]['path'].endswith('scene-one.png'))
        self.assertEqual([r['file'] for r in self.cat.query({'suggest':'candidate'})], [ranked[0]['file']])
        self.assertEqual(len(self.cat.query({'suggest':'exposure'})),1)
        self.assertFalse(self.cat.query({'suggest':'faces'}))
        self.assertTrue(all(r['flag']==-1 and r['stars']==0 for r in self.cat.query({'suggest':'rated'})))
        self.assertEqual(len(self.cat.query({'suggest':'new'})),4)
        stop = Event(); stop.set()
        with self.assertRaises(InterruptedError):
            assess(*args,stop,lambda n:None)

    def test_scan_exif_cache_and_raw(self):
        self.assertEqual(self.result[0], dict(new=4,cached=0,failed=1))
        self.assertIn('broken.png', self.result[1][0])
        self.assertEqual(self.import_files()[0], dict(new=0,cached=4,failed=1))
        self.assertEqual(len(self.cat.query({'kind':'duplicates'})), 2)
        self.assertEqual(len(self.cat.query({'folder':str(self.a.parent), 'search':'alpha 35MM 2026-01-02'})),3)
        r = self.cat.query()[0]
        self.assertEqual((r['width'],r['height']), (60,100))
        self.assertEqual(json.loads(r['info'])['ISO'], '800')
        self.assertEqual(self.cat.bursts(self.cat.query()),1)
        self.assertEqual(len(self.cat.query({'kind':'stacks'})),2)
        self.assertEqual(self.cat.bursts(self.cat.query()),0)
        make_dng(self.b/'test.dng')
        self.assertEqual(self.import_files()[0]['new'], 1)
        raw = self.cat.query({'kind':'raw'})[0]
        self.assertTrue(self.cat.preview(raw['file']).startswith(b'\xff\xd8'))
        cancel = Event(); cancel.set()
        self.assertEqual(scan([self.root],set(),cancel,self.fail)[0]['new'],0)

    def test_collections_reopen_rating_keywords(self):
        rows = self.cat.query()
        self.cat.mark(rows, 'tags', '人像,人像；A')
        self.cat.mark(self.cat.query(), 'tags', 'B，C', 'add')
        self.cat.mark(self.cat.query(), 'tags', 'C', 'remove')
        self.cat.mark(rows[:2], 'flag', 1)
        self.cat.mark(rows[:2], 'stars', 4)
        self.cat.mark(rows[:1], 'label', 3)
        self.assertEqual(self.store.read(rows[0]['asset'])[3],4)
        rule = {'stars':3,'label':3,'search':'人像','flag':1}
        self.cat.album('最爱', rule)
        aid = self.cat.album('留存')
        self.cat.membership(aid, rows, True)
        self.cat.membership(aid, rows[1:], False)
        self.cat.close()
        self.cat = Catalog(self.root,self.store)
        self.assertEqual(len(self.cat.query({'album':aid})),1)
        saved = self.cat.db.execute('SELECT rule FROM albums WHERE name=?',('最爱',)).fetchone()[0]
        r, = self.cat.query(json.loads(saved))
        self.assertEqual(r['tags'], '人像, A, B')
        self.store.write(r['asset'],DEFAULT,[],[],0)
        self.assertFalse(self.cat.query(rule))

    def test_copy_sync_and_rollback(self):
        src, target, other = self.cat.query()[:3]
        self.store.write(src['asset'], PRESETS[1], [DEFAULT], [], 5)
        self.store.write(target['asset'], DEFAULT, [], [], 2)
        pid = self.cat.copy(src,'冷色')
        copy, = self.cat.query({'kind':'variants'})
        self.assertEqual(copy['id'], pid)
        self.assertEqual(copy['asset'], src['asset']+'::'+copy['variant'])
        self.assertEqual(self.store.read(copy['asset'])[0],PRESETS[1])
        self.assertEqual(len(self.cat.query({'kind':'duplicates'})),2)
        self.store.cache[other['asset']] = 'bad'
        with self.assertRaises(ValueError):
            self.cat.sync(src,[target,other],[0])
        self.assertEqual(self.store.read(target['asset'])[0], DEFAULT)
        self.store.cache.clear()
        changes = self.cat.sync(src,[target,other],[0])
        self.assertEqual(self.store.read(target['asset'])[:4], (PRESETS[1],[DEFAULT],[],2))
        self.store.write(other['asset'],PRESETS[2],[],[],0)
        self.assertEqual(undo_batch(self.store, changes), [target['asset']])
        self.assertEqual(self.store.read(other['asset'])[0],PRESETS[2])
        self.assertEqual(self.store.read(target['asset'])[0],DEFAULT)

    def test_offline_relink_and_revision_change(self):
        row, = self.cat.query({'search':'0.jpg'})
        self.cat.mark([row],'stars', 3)
        self.cat.copy(row,'B')
        data = self.first.read_bytes()
        moved = self.root/'new.jpg'
        moved.write_bytes(data)
        Image.new('RGB',(16,18),'white').save(self.first)
        self.import_files()
        self.assertEqual(len(self.cat.query({'online':0})),2)
        self.assertEqual(check_revisions(self.cat.revisions(),Event()),[])
        self.assertTrue(self.cat.preview(row['file']))
        with self.assertRaises(ValueError):
            self.cat.relocate(row, self.first, identity(self.first), digest(self.first,Event()))
        self.cat.relocate(row, moved, identity(moved), digest(moved, Event()))
        for r in self.cat.query({'search':'new.jpg'}):
            self.assertEqual(self.store.read(r['asset'])[3],3)
        self.assertEqual(len(self.cat.query({'online':1,'search':'new.jpg'})),2)
        self.assertEqual(moved.read_bytes(),data)


if __name__ == '__main__':
    unittest.main()
