from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys,time
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QObject
from PIL import Image
from main import QApplication,create,QFileDialog

app=QApplication([])
dbdir=TemporaryDirectory()
engine,bridge=create(folder=dbdir.name)
w=engine.rootObjects()[0]
errors=[]
engine.warnings.connect(lambda items:errors.extend(str(x) for x in items))
bridge.notice.connect(print)

def wait(test):
    until=time.monotonic()+7
    while not test():
        QTest.qWait(15)
        assert time.monotonic()<until,(bridge.s,errors)
    QTest.qWait(35)

def ready():return bridge.s['ready'] and not bridge.s['busy']

def snap(name):
    shot=w.grabWindow()
    assert not shot.isNull()
    if '--preview' in sys.argv: assert shot.save(name+'.png')

with TemporaryDirectory() as tmp:
    path=Path(tmp); gif=path/'test.gif'; mpo=path/'aux.jpg'
    a,b=[Image.new('RGB',(480,300),color) for color in ('red','blue')]
    a.save(gif,save_all=True,append_images=[b],duration=500,loop=0)
    a.save(mpo,format='MPO',save_all=True,append_images=[b])
    QTest.qWait(850); snap('Welcome10');print(w.rendererInterface().graphicsApi())
    bridge.openPath(str(gif));wait(ready)
    assert bridge.s['playing'] and bridge.s['count']==2
    QTest.keyClick(w,Qt.Key_Space);QTest.qWait(60);assert not bridge.s['playing']
    QTest.keyClick(w,Qt.Key_End);wait(ready);assert bridge.s['frame']==1
    assert bridge.provider.image.pixelColor(20,20).blue()>240
    QTest.keyClick(w,Qt.Key_E);QTest.qWait(300);assert w.property('edit')
    bridge.change(0,-1);wait(ready);assert bridge.provider.image.pixelColor(20,20).blue()<220
    bridge.action('undo');wait(ready)
    with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path/'chosen.png'),'PNG')):
        bridge.browse('save');bridge.go(0);wait(lambda: ready() and not bridge.s['exporting'])
    with Image.open(path/'chosen.png') as output:assert output.getpixel((5,5))[2]>240
    bridge.openPath(str(mpo));wait(ready);assert bridge.s['count']==1 and not bridge.s['playing']
    w.resize(780,540);QTest.qWait(300);snap('Narrow10')
    bridge.openPath(str(gif));bridge.openPath(str(mpo));wait(ready);assert bridge.s['name']=='aux.jpg'
    print('PASS keyboard, export, undo, static MPO, rapid switch',errors)
    assert not errors
    bridge.preset(1);wait(ready);bridge.rate(5)
    bridge.change(7,32);wait(ready);assert bridge.s['highlights']==32
    assert bridge.s['saved'] and len(bridge.s['rgb'][0])==64
    bridge.openPath(str(gif));wait(ready);assert bridge.s['rating']==0
    bridge.openPath(str(mpo));wait(ready);assert bridge.s['rating']==5 and bridge.s['highlights']==32
    bridge.shutdown();w.close();del engine
    engine,bridge=create(folder=dbdir.name);w=engine.rootObjects()[0]
    bridge.openPath(str(mpo));wait(ready);assert bridge.s['rating']==5 and bridge.s['highlights']==32
    bridge.action('undo');wait(ready);assert bridge.s['highlights']==-22
    print('PASS presets, RGB, per-photo persistence, restart, undo')
    bridge.shutdown();w.close();del engine
    dbdir.cleanup()
