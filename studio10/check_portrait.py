"""Qt pointer exercise. Optionally pass a portrait; defaults to a blank negative case."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from PIL import Image
from PySide6.QtCore import QEventLoop, QPointF, QSettings, QTimer, Qt
from PySide6.QtTest import QTest
from main import create, QApplication


def settle():
    loop=QEventLoop();tick=QTimer();deadline=QTimer(singleShot=True)
    tick.timeout.connect(lambda:loop.quit() if b.s['ready'] and not b.s['busy'] else None)
    deadline.timeout.connect(loop.quit);tick.start(25);deadline.start(30000)
    loop.exec();tick.stop();deadline.stop();QTest.qWait(240)
    assert b.s['ready'] and not b.s['busy'],messages


def find(obj,key):
    if obj.objectName()==key and obj.isVisible():return obj
    for child in obj.childItems():
        item=find(child,key)
        if item is not None:return item


def hit(key,x=.5,double=False):
    item=find(w.contentItem(),key)
    assert item is not None and item.isEnabled(),(key,messages)
    pos=item.mapToScene(QPointF(item.width()*x,item.height()/2)).toPoint()
    assert 0<pos.x()<w.width() and 0<pos.y()<w.height(),(key,pos)
    click=QTest.mouseDClick if double else QTest.mouseClick
    click(w,Qt.LeftButton,Qt.NoModifier,pos);settle()


app=QApplication([])
with TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/'portrait.png'
    if len(sys.argv)>1:
        with Image.open(sys.argv[1]) as image:image.convert('RGB').save(src)
    else:Image.new('RGB',(512,512),'#ae836e').save(src)
    engine,b=create(False,root);w=engine.rootObjects()[0];messages=[];warnings=[]
    b.config=QSettings(str(root/'settings.ini'),QSettings.IniFormat)
    b.notice.connect(messages.append);engine.warnings.connect(lambda batch:warnings.extend(map(str,batch)))
    try:
        w.resize(1240,920);b.openPath(str(src));settle();hit('显影');hit('beautySwitch')
        assert b.s['beauty']==35 and b.s['beautyDetails']==[50]*6
        assert (b.s['faces']>0 if len(sys.argv)>1 else b.s['faces']==0), messages
        original=b.provider.image
        hit('beautyFine');hit('beautyProfile1')
        assert b.s['beautyDetails']==[72,74,65,62,68,38]
        assert (b.provider.image!=original)==(len(sys.argv)>1)
        b.action('undo');settle();assert b.s['beautyDetails']==[50]*6
        for i in range(6):
            hit('beautyDetail'+str(i),.82);assert 79<b.s['beautyDetails'][i]<90
        hit('beautyValue5',double=True);assert b.s['beautyDetails'][5]==50
        hit('beautyProfile2');hit('beautyFine');b.openPath(str(src));settle()
        assert b.s['beautyDetails']==[29,39,36,35,28,88]
        assert not warnings,warnings
        print('PASS portrait UI: six sliders, presets, undo, reset, reopen; faces:',b.s['faces'])
    finally:
        b.shutdown();w.close();del engine
