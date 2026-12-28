"""Film workspace end-to-end test. Optional argument: real RAW sample."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import Qt,QPointF,QSettings,QTimer,QEventLoop
from PySide6.QtTest import QTest
from main import create, QApplication, QFileDialog
from test_dng import make_dng
from darkroom import read_recipe
from PIL import Image
import sys, tifffile, numpy as np

app=QApplication([])
errors=[]

def wait(predicate):
    if not predicate():
        loop=QEventLoop(); timer=QTimer(); timer.timeout.connect(lambda:loop.quit() if predicate() else None);timer.start(25)
        timeout=QTimer(singleShot=True);timeout.timeout.connect(loop.quit);timeout.start(90000)
        loop.exec();timer.stop();timeout.stop()
    assert predicate(), (errors,b.s['name'],b.s['busy'])
    QTest.qWait(90)

def ready():return b.s['ready'] and not b.s['busy']

def find(node,name):
    if node.objectName()==name:return node
    for c in node.childItems():
        target=find(c,name)
        if target is not None:return target

def click(name):
    widget=find(w.contentItem(),name)
    assert widget and widget.isVisible() and widget.isEnabled(),name
    center=widget.mapToScene(QPointF(widget.width()/2,widget.height()/2)).toPoint()
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,center);QTest.qWait(80)

def shot(name):
    if len(sys.argv)>1:
        QTest.qWait(400); assert w.grabWindow().save(name+'.png')

with TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/'Scene.dng';make_dng(src)
    if len(sys.argv)>1:src=Path(sys.argv[1]).resolve()
    engine,b=create(False,root);w=engine.rootObjects()[0];w.setFlag(Qt.WindowTransparentForInput,True);w.show();w.resize(1410,815)
    b.config=QSettings(str(root/'test.ini'),QSettings.IniFormat);b.s['silver']=False
    engine.warnings.connect(lambda items:errors.extend(str(x) for x in items))
    b.notice.connect(print)
    try:
        b.openPath(str(src));wait(ready);QTest.keyClick(w,Qt.Key_F,Qt.ShiftModifier);QTest.qWait(360)
        assert w.property('filmMode')
        QTest.mouseMove(w,QPointF(640,360).toPoint());QTest.qWait(180);b.filmHover(0);wait(ready)
        assert b.s['name']==src.name and not b.undo_stack,(b.s['name'],b.undo_stack)
        orig=b.provider.image.copy();b.filmHover(3);wait(ready);assert not b.undo_stack and orig!=b.provider.image,(b.hover,b.s['name'],b.s['serial'])
        b.filmHover(0);wait(ready);assert orig==b.provider.image
        click('filmStock2');wait(ready);assert b.values[65]==2 and len(b.undo_stack)==1
        b.filmSet(3,38);wait(ready);click('splitToggle');assert w.property('splitMode')
        shot('FilmLab6-Graphite')
        click('filmSheet');wait(lambda:all(b.s['samples']));assert len(b.provider.frames)==24
        click('themeToggle');assert b.s['silver'];shot('FilmLab6-Silver')
        path=root/'example.prismfilm'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'Prism Film')):b.filmFile('save')
        assert read_recipe(path)==b.values[65:77]
        click('filmBypass');wait(ready);assert not b.values[65] and orig==b.provider.image
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'Prism Film')):b.filmFile('load')
        wait(ready);assert b.values[65]==2 and b.values[68]==38
        out=root/'frame.tiff'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(out),'TIFF')):b.browse('save')
        wait(lambda:not b.s['exporting']); data=tifffile.imread(out)
        assert data.dtype==np.uint16 and data.shape==(b.s['height'],b.s['width'],3)
        if len(sys.argv)==1:
            for x,y in [(10,9),(130,100),(290,89)]:assert tuple((data[y,x].astype(int)+128)//257)==b.provider.image.pixelColor(x,y).getRgb()[:3]
        print('PASS film render, split, 24 samples, hover, recipe, bypass, 16-bit export',data.shape)
        assert not errors,errors
    finally:b.shutdown(); w.close();del engine
