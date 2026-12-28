"""Integrated, native or QT_QPA_PLATFORM=offscreen. Never opens a user's database."""
import sys,time,tempfile
from pathlib import Path
from PIL import Image
from PySide6.QtCore import QEventLoop,QTimer,QPointF,QObject,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from main import create
from library import DEFAULT,identity
from rawengine import ICC

app=QApplication([])

def settle(ms=80):
    l=QEventLoop();QTimer.singleShot(ms,l.quit);l.exec()

def wait(cond):
    end=time.monotonic()+25
    while not cond():
        settle(30)
        assert time.monotonic()<end,(warn,notices)

def click(name):
    # Repeater delegates have visual parents; avoid wrapping the complete
    # scene graph in Python while thumbnail textures are changing.
    if name=='workspaces':
        item=win.findChild(QObject,name)
        assert item and item.isVisible() and item.isEnabled(),name
        point=item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
    else:
        cards=['proof','system'] if stage else ['catalog','develop','local','negative','compute','delivery','proof','connect','system']
        i=cards.index(name.removeprefix('workspace_'));cols=2 if stage else 3
        width,height=(520,202) if stage else (740,392)
        point=QPointF((win.width()-width)/2+16+(width-32)/cols*(i%cols+.5),(win.height()-height)/2+110+(i//cols)*104).toPoint()
    assert 0<=point.x()<=win.width() and 0<=point.y()<=win.height(),point
    QTest.mouseMove(win,point);QTest.mousePress(win,Qt.LeftButton,Qt.NoModifier,point);settle(40);QTest.mouseRelease(win,Qt.LeftButton,Qt.NoModifier,point);settle(220)

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/'one.png';scene=root/'two.jpg';icc=root/'rgb.icc';icc.write_bytes(ICC)
    Image.linear_gradient('L').resize((560,400)).convert('RGB').save(src);Image.new('RGB',(310,240),'blue').save(scene)
    for stage in [True,False]:
        engine,host=create(stage,root);win=engine.rootObjects()[0];warn=[];notices=[]
        engine.warnings.connect(lambda w:warn.extend(map(str,w)));host.notice.connect(notices.append)
        win.show();win.requestActivate();win.resize(1280,780)
        try:
            host.openPath(str(src));wait(lambda:host.s['ready'] and not host.s['busy']);settle(410)
            keys=['system','proof'] if stage else ['system','proof','catalog','develop','local','negative','compute','delivery','connect']
            if '--core' in sys.argv:keys=keys[:2]
            shortcuts={'catalog':Qt.Key_F2,'develop':Qt.Key_F3,'local':Qt.Key_F4,'negative':Qt.Key_F5,'compute':Qt.Key_F6,'delivery':Qt.Key_F7,'proof':Qt.Key_F8,'connect':Qt.Key_F9,'system':Qt.Key_F12}
            for key in keys:
                win.requestActivate();settle(100);QTest.keyClick(win,shortcuts[key]);settle(220)
                assert key in host.tools,(key,notices)
                panel=host.tools[key];assert panel.isVisible(),key
                if key=='proof':
                    wait(lambda:not panel.views[1].image.isNull());panel.pin();wait(lambda:not panel.views[0].image.isNull() and not panel.views[1].image.isNull())
                    if stage:panel.star(4);panel.mark(2)
                    else:assert panel.stars.currentIndex()==4 and panel.flag.currentIndex()==2
                print('PASS',stage,key,panel.size().toTuple(),flush=True)
                panel.close();settle(140)
            if not stage:
                host.display_profile=str(icc);host.action('clipping');wait(lambda:not host.s['busy']);assert host.provider.image!=host.provider.original
                host.action('clipping');wait(lambda:not host.s['busy']);host.display_profile=''
                src_key=identity(src);host.store.write(src_key+'::a',DEFAULT,[],[],2);host.openVariant(str(src),'a');wait(lambda:host.s['ready'])
                host.setPro('develop',{'texture':22});wait(lambda:not host.s['busy']);host.setBeauty(53);wait(lambda:not host.s['busy'])
                assert host.proSettings('develop')=={'texture':22};host.openPath(str(src));wait(lambda:host.s['ready']);assert not host.proSettings('develop')
                host.openVariant(str(src),'a');wait(lambda:host.s['ready']);assert host.proSettings('develop')=={'texture':22}
                assert host.s['beauty']==53 and host.s['rating']==2
            assert not warn,warn
            assert not any('失败' in n or '无法' in n for n in notices),notices
        finally:
            host.shutdown();win.close();del engine;settle(50)
print('PASS workspace routing, hand-off, variants and monitor')
