import os,tempfile,unittest,json,sqlite3
from pathlib import Path
from threading import Event
import numpy as np
from PIL import Image
from library import DEFAULT,Library,valid,identity,upgrade
from catalog11 import Catalog,scan
from main import Decoder,export_snapshot
from system11 import snapshot,restore,parse_versions,auto_backup
from proof11 import Picks
from display11 import monitor
from rawengine import ICC


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.src=self.root/'测试.png'
        img=Image.linear_gradient('L').resize((640,480)).convert('RGB');img.save(self.src)
    def test_catalog_restore(self):
        store=Library(self.root);self.addCleanup(store.close);cat=Catalog(self.root,store)
        scan([self.root],set(),Event(),lambda batch,counts:cat.ingest(batch));r=cat.query()[0];cat.close()
        key=r['asset'];store.write(key,DEFAULT,[],[],4)
        p=self.root/'library.prismbackup';self.assertGreater(snapshot(self.root,p),2)
        store.write(key,DEFAULT,[],[],1);restore(self.root,p);self.assertEqual(store.read(key)[3],4)
        cat=Catalog(self.root,store);self.assertEqual(len(cat.query()),1);cat.close()
        bad=self.root/'damaged';bad.write_bytes(p.read_bytes()+b'bad!')
        self.assertRaises(ValueError,restore,self.root,bad);self.assertEqual(store.read(key)[3],4)
        for _ in range(9):auto_backup(self.root)
        self.assertEqual(len(list((self.root/'backups').glob('*.prismbackup'))),7)
    def test_legacy(self):
        prior=self.root/'old';prior.mkdir();db=sqlite3.connect(prior/'recipes-v6.sqlite')
        db.execute('create table edits(asset text primary key,recipe text not null)');db.execute('insert into edits values(?,?)',('a',json.dumps([DEFAULT[:88],[],[],2])))
        db.commit();db.close();target=self.root/'new';store=Library(target,prior);self.addCleanup(store.close)
        self.assertEqual(store.read('a'),(DEFAULT,[],[],2,True));self.assertTrue(valid((5,)+DEFAULT[1:]));self.assertFalse(valid(DEFAULT[:-1]+('{"local":{"bad":NaN}}',)))
    def test_pro_recipe(self):
        opt={'develop':{'texture':15,'kelvin':5100},'local':{'layers':[{'parts':[{'type':'brush','points':[[.5,.5]],'radius':.15,'feather':.3}],'grade':{'ev':1}}]},'negative':{'mode':'bw','auto_range':False}}
        values=DEFAULT[:88]+(json.dumps(opt),);key=identity(self.src);d=Decoder();d.studio=True;out=self.root/'out.png'
        try:
            img=d.render(str(self.src),0,values,'',1400)[0]
            self.assertNotEqual(d.beforeLocal,d.negative_base);self.assertNotEqual(img,d.origin)
            export_snapshot(str(self.src),0,values,out,key+'::copy')
            with Image.open(out) as im:self.assertEqual(im.convert('RGB').tobytes(),d.cached.convert('RGB').tobytes())
            self.assertEqual(d.render(str(self.src),0,DEFAULT,'',1400)[0],d.origin)
            self.assertRaises(ValueError,export_snapshot,str(self.src),0,values,self.src,key)
        finally:d.doc.close()
    def test_monitor(self):
        profile=self.root/'display.icc';profile.write_bytes(ICC)
        im=Image.new('RGB',(2,1),'white');im.putpixel((0,0),(0,0,0));out=monitor(im,str(profile),True)
        self.assertEqual(out.getpixel((1,0)),(255,45,24));self.assertEqual(out.getpixel((0,0)),(28,96,255));self.assertEqual(im.getpixel((1,0)),(255,255,255))
    def test_session_handshake(self):
        db=self.root/'proof.sqlite';a=Picks(db);b=Picks(db);self.addCleanup(a.close);self.addCleanup(b.close)
        key=identity(self.src);a.set(key,self.src,4,1,'精修');self.assertEqual(list(b.selected([self.src]))[0]['note'],'精修')
        b.set(key,self.src,5,-1,'跳过');self.assertFalse(list(a.selected([self.src])))
    def test_versions(self):
        rows=[{'tag_name':'v11.1.0-beta','prerelease':True},{'tag_name':'v10.0.2'},{'tag_name':'v12.0.0','draft':True}]
        self.assertEqual(parse_versions(rows)[2],'v10.0.2');self.assertEqual(parse_versions(rows,True)[2],'v11.1.0-beta')
