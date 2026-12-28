from main import QApplication, create
from PySide6.QtCore import Qt, QObject, QPoint
from PySide6.QtTest import QTest
from pathlib import Path
from PIL import Image
from tempfile import TemporaryDirectory
import sys, time

app=QApplication([])
engine,bridge=create(stage=True)
w=engine.rootObjects()[0]
area=w.findChild(QObject,'stage')
errors=[]
engine.warnings.connect(lambda items:errors.extend(str(x) for x in items))

def wait(check):
    end=time.monotonic()+6
    while not check():
        QTest.qWait(20)
        assert time.monotonic()<end,(bridge.s['name'],errors)
    QTest.qWait(50)

def ready():return bridge.s['ready'] and not bridge.s['busy']

def key(code):
    QTest.keyClick(w,code);QTest.qWait(100)

with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    a,b=[Image.new('RGB',(600,400),color) for color in ('#165854','#20467a')]
    a.save(folder/'a.gif',save_all=True,append_images=[b],duration=1000,loop=0)
    b.save(folder/'b.jpg')
    QTest.qWait(400)
    if '--preview' in sys.argv: assert w.grabWindow().save('StageWelcome.png')
    try:
        w.requestActivate();wait(w.isActive)
        bridge.openPath(str(folder));wait(ready)
        assert bridge.s['playing']
        key(Qt.Key_Space);assert not bridge.s['playing']
        key(Qt.Key_Period);wait(ready);assert bridge.s['frame']==1
        key(Qt.Key_Right);wait(ready);assert bridge.s['name']=='b.jpg'
        w.setProperty('tool','pen'); QTest.qWait(100)
        point=QPoint(w.width()//2,w.height()//2)
        QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,point)
        QTest.mouseMove(w,point+QPoint(80,0));QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,point+QPoint(80,60));QTest.qWait(100)
        assert area.property('strokeCount')==1,(errors,area.property('strokeCount'))
        key(Qt.Key_Left);wait(ready);assert area.property('strokeCount')==0
        key(Qt.Key_Right);wait(ready);assert area.property('strokeCount')==1
        QTest.keyClick(w,Qt.Key_Z,Qt.ControlModifier);QTest.qWait(100);assert area.property('strokeCount')==0
        w.setProperty('tool','pan');key(Qt.Key_G);assert w.property('gallery');key(Qt.Key_G)
        w.setProperty('seconds',1);key(Qt.Key_Space);wait(lambda:ready() and bridge.s['index']==0);assert w.property('slideshow')
        key(Qt.Key_Space);assert not w.property('slideshow')
        w.resize(800,540);QTest.qWait(300);assert not w.grabWindow().isNull()
        assert not errors,errors
        print('PASS BigScreen: playback, frame, pen, undo, gallery, timed slideshow, 800x540')
    finally:
        bridge.shutdown(); w.close();del engine
