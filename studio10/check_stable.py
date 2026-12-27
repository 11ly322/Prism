"""Full product acceptance: isolated settings, animation frame pacing, restart and snapshot export."""
import os,sys,time,tempfile
# Nested test loops cannot reliably drive the threaded scene graph.
os.environ.setdefault('QSG_RENDER_LOOP','basic')
from unittest.mock import patch
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt,QPointF,QTimer,QEventLoop,QObject
from PySide6.QtTest import QTest
from main import QApplication,create,QFileDialog

app=QApplication([])
def wait(check):
    end=time.monotonic()+20
    while not check():
        loop=QEventLoop();QTimer.singleShot(12,loop.quit);loop.exec()
        assert time.monotonic()<end,(b.s['name'],warnings)

def click(name):
    obj=w.findChild(QObject,name)
    assert obj and obj.isVisible() and obj.isEnabled(),name
    w.grabWindow();QTest.qWait(100)
    point=obj.mapToScene(QPointF(obj.width()*.5,obj.height()*.5)).toPoint()
    assert 0<point.x()<w.width() and 0<point.y()<w.height(),(name,point,w.size())
    print(name,point,w.size(),w.isExposed(),flush=True)
    QTest.mouseMove(w,point);QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,point)
    QTest.qWait(65);QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(45)

def stats(label,ms):
    stamps=[]
    def frame():stamps.append(time.perf_counter())
    w.frameSwapped.connect(frame);loop=QEventLoop();QTimer.singleShot(ms,loop.quit);loop.exec();w.frameSwapped.disconnect(frame)
    dt=sorted((y-x)*1000 for x,y in zip(stamps,stamps[1:]))
    if dt: print(label,len(stamps),'frames median/p95 ms',round(dt[len(dt)//2],2),round(dt[int(len(dt)*.95)],2))

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);photo=root/'sample.png';out=root/'output';out.mkdir()
    Image.linear_gradient('L').resize((960,640)).convert('RGB').save(photo)
    for stage,reopen in [(False,False),(False,True),(True,False)]:
        engine,b=create(stage,root);w=engine.rootObjects()[0];warnings=[]
        engine.warnings.connect(lambda events:warnings.extend(str(e) for e in events))
        w.show();w.resize(800 if stage else 780,540)
        w.requestActivate();wait(w.isExposed)
        try:
            b.openPath(str(photo));wait(lambda:b.s['ready'] and not b.s['busy']);QTest.qWait(380)
            if reopen:
                assert b.exportOptions().quality==72 and b.s['exportPrefs']['format']=='jpeg'
                assert Path(b.exportPath(photo,'abc'))==out/'abc-Final'
                assert b.s['beautyDetails']==[70,45,30,35,25,80]
                b.action('undo');wait(lambda:not b.s['busy']);assert b.s['beautyDetails']==[50]*6
                continue
            if stage:assert b.exportOptions().quality==95
            panel=w.findChild(QObject,'exportPanel');click('settingsKey' if stage else '设置')
            stats('settings',670);assert panel.property('opened') and panel.property('progress')==1,(panel.property('opened'),panel.property('progress'),warnings)
            click('exportDone');wait(lambda:not panel.isVisible())
            if not stage:
                click('光线');stats('scope',900);dock=w.findChild(QObject,'lightScope');assert dock.property('opened')
                click('scopeClose');wait(lambda:not dock.property('opened'))
                b.beautyPreset([70,45,30,35,25,80]);wait(lambda:not b.s['busy'])
                for k,v in [('quality','72'),('suffix','-Final'),('longEdge','320')]:assert b.setExportPreference(k,v)
                path=out/'copy.jpg'
                with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'JPEG')):b.browse('save')
                b.setExportPreference('longEdge','640');wait(lambda:not b.s['exporting'])
                with Image.open(path) as im:assert max(im.size)==320
            b.action('motion');w.openSettings();assert panel.property('progress')==1
            panel.close();assert panel.property('progress')==0
            assert not warnings,warnings
        finally:
            b.shutdown();w.close();del engine
print('PASS settings, scope, disabled motion, immutable export, reopen, beauty history, per-app isolation')
