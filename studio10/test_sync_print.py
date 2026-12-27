import json, sqlite3, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from library import DEFAULT, Library, identity
from darkroom import read_recipe
from batch import apply_batch,undo_batch
from print_notes import paint,export_annotated


class Delivery(unittest.TestCase):
    def test_upgrade(self):
        with TemporaryDirectory() as d:
            old=Path(d)/'recipes-v3.sqlite'; con=sqlite3.connect(old)
            con.execute('create table edits(asset text primary key,recipe text not null)')
            vals=DEFAULT[:65]+(8,77,45,35,10,1,2)
            con.execute('insert into edits values(?,?)',('a',json.dumps([vals,[DEFAULT[:72]],[],4])))
            con.commit();con.close();before=old.read_bytes()
            store=Library(d)
            try:
                new=store.read('a');self.assertEqual(new,(vals+DEFAULT[72:],[DEFAULT],[],4,True))
                self.assertEqual(old.read_bytes(),before)
                file=Path(d)/'v1.prismfilm';file.write_text(json.dumps(dict(format='prismfilm/1',values=vals[65:])))
                self.assertEqual(read_recipe(file),new[0][65:77])
            finally:store.close()

    def test_batch(self):
        with TemporaryDirectory() as d:
            store=Library(d)
            try:
                before=(1.2,)+DEFAULT[1:];store.write('a',before,[DEFAULT],[],4)
                recipe=(24,80,45,0,0,0,2,1,-1,55,15,34)
                change=apply_batch(store,['a','b','b','c'],recipe)
                self.assertEqual(len(change),3)
                self.assertEqual(store.read('a'),(before[:65]+recipe+before[77:],[DEFAULT,before],[],4,True))
                self.assertFalse(apply_batch(store,['a'],recipe))
                store.write('b',DEFAULT,[],[],5)
                self.assertEqual(undo_batch(store,change),['a','c'])
                self.assertEqual(store.read('a'),(before,[DEFAULT],[],4,True))
                self.assertEqual(store.read('b')[3],5)
                store.cache['c']='invalid'
                with self.assertRaises(ValueError):apply_batch(store,['a','c'],recipe)
                self.assertEqual(store.read('a')[0],before)
            finally:store.close()

    def test_shapes(self):
        im=Image.new('RGB',(600,400),'white')
        for kind in ('line','ellipse','rect','arrow','highlighter','pen'):
            path=dict(tool=kind,color='#ff0000',width=4,points=[dict(x=.25,y=.25),dict(x=.75,y=.75)])
            result=paint(im,[path],300)
            self.assertEqual(result.size,im.size)
            self.assertLess(result.getchannel('G').getextrema()[0],200)
            self.assertEqual(result.getpixel((0,0)),(255,255,255))
            self.assertEqual(im.getchannel('G').getextrema(),(255,255))

    def test_frame(self):
        with TemporaryDirectory() as d:
            src=Path(d)/'photo.gif';out=Path(d)/'result.png'
            Image.new('RGB',(160,80),'red').save(src,save_all=True,append_images=[Image.new('RGB',(160,80),'blue')])
            rev=identity(src)
            line=dict(tool='line',points=[dict(x=0,y=.5),dict(x=1,y=.5)],color='#ffffff',width=4)
            export_annotated(src,1,[line],160,out,rev)
            with Image.open(out) as im:
                self.assertEqual(im.getpixel((4,4)),(0,0,255));self.assertGreater(im.getpixel((80,40))[0],230)
            with self.assertRaises(ValueError):export_annotated(src,1,[line],160,src,rev)
            self.assertEqual(rev,identity(src))
