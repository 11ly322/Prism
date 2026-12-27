import os, unittest, sqlite3, json
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
import numpy as np
import tifffile
from main import Decoder, export_snapshot
from framing import bounds, meter
from batch import apply_batch
from library import DEFAULT, valid, identity, Library


class Framing(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)

    def test_v4_and_batch(self):
        path=self.root/'recipes-v4.sqlite'
        db=sqlite3.connect(path);db.execute('create table edits(asset text primary key,recipe text not null)')
        db.execute('insert into edits values(?,?)',('a',json.dumps([DEFAULT[:77],[],[],3])))
        db.commit();db.close();old=path.read_bytes()
        store=Library(self.root);self.addCleanup(store.close)
        self.assertEqual(store.read('a'),(DEFAULT,[],[],3,True))
        row=DEFAULT[:77]+(.1,.2,.5,.5,45)+DEFAULT[82:];store.write('a',row,[],[],3)
        apply_batch(store,['a'],(4,)+DEFAULT[66:77])
        self.assertEqual(store.read('a')[0][77:],row[77:]);self.assertEqual(path.read_bytes(),old)
        self.assertFalse(valid(DEFAULT[:77]+(.8,0,.6,1,0)+DEFAULT[82:]))

    def test_meter(self):
        def ev(c):return meter(np.full((80,80,4),(c,c,c,255),np.uint8))
        self.assertGreater(ev(55),1);self.assertLess(ev(210),-1);self.assertLess(abs(ev(118)),.05)
        self.assertEqual(meter(np.zeros((20,20,4),np.uint8)),0)
        self.assertEqual(bounds((1,1),(.8,.8,.1,.1)),(0,0,1,1))

    def test_gif_frame(self):
        path=self.root/'motion.gif';out=self.root/'still.png'
        Image.new('RGB',(100,80),'red').save(path,save_all=True,append_images=[Image.new('RGB',(100,80),'blue')])
        key=identity(path);export_snapshot(str(path),1,DEFAULT[:77]+(.25,.25,.5,.5,0)+DEFAULT[82:],out,key)
        with Image.open(out) as im:
            self.assertEqual(im.size,(50,40));self.assertEqual(im.convert('RGB').getpixel((0,0)),(0,0,255))
        self.assertEqual(identity(path),key)

    def test_alpha_exif(self):
        p=self.root/'oriented.png';out=self.root/'crop.png';exif=Image.Exif();exif[274]=6
        Image.new('RGBA',(200,100),(77,33,44,84)).save(p,exif=exif)
        export_snapshot(str(p),0,DEFAULT[:77]+(0.,0.,.5,.5,65)+DEFAULT[82:],out,identity(p))
        with Image.open(out) as im:
            self.assertEqual(im.size,(50,100));self.assertEqual(im.getpixel((0,0)),(77,33,44,84))

    @unittest.skipUnless(os.getenv('PRISM_ASTRONAUT'),'external portrait')
    def test_portrait_snapshot(self):
        p=Path(os.environ['PRISM_ASTRONAUT']);out=self.root/'beauty.png'
        vals=DEFAULT[:77]+(.125,0.,.75,.75,70)+DEFAULT[82:]
        dec=Decoder();dec.studio=True
        try:
            data=dec.render(str(p),0,vals,'',3000)
            self.assertGreater(dec.faces,0);self.assertNotEqual(data[0],data[6]);self.assertEqual(data[0].size(),data[6].size())
            export_snapshot(str(p),0,vals,out,identity(p))
            with Image.open(out) as im:np.testing.assert_array_equal(np.asarray(im),np.asarray(dec.cached))
        finally:dec.doc.close()

    @unittest.skipUnless(os.getenv('PRISM_NEF'),'external Nikon Z5')
    def test_nef(self):
        p=Path(os.environ['PRISM_NEF']);out=self.root/'crop.tif';key=identity(p)
        vals=(.35,)+DEFAULT[1:77]+(.25,.25,.5,.5,35)+DEFAULT[82:]
        export_snapshot(str(p),0,vals,out,key);pixels=tifffile.imread(out)
        self.assertEqual(pixels.shape,(2016,3020,3));self.assertEqual(pixels.dtype,np.uint16)
        self.assertTrue((pixels%257).any());self.assertEqual(identity(p),key)
