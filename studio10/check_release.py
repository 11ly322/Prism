from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import sys,json
from PIL import Image, ImageChops
from main import QApplication,create,QFileDialog,QMessageBox
from PySide6.QtCore import Qt,QEventLoop,QTimer,QPoint,QObject,QSettings
from PySide6.QtTest import QTest
from library import identity
from darkroom import read_recipe

app=QApplication([])
errors=[]
def wait(condition):
    timer=QTimer();loop=QEventLoop();timeout=QTimer(singleShot=True);timeout.timeout.connect(loop.quit)
    timer.timeout.connect(lambda:loop.quit() if condition() else None)
    timeout.start(25000);timer.start(20);loop.exec();timer.stop();timeout.stop();QTest.qWait(80);assert condition(),errors

def ready():return b.s['ready'] and not b.s['busy']
def shot(name):
    if '--preview' in sys.argv:
        QTest.qWait(450);assert w.grabWindow().save(name+'.png')

with TemporaryDirectory() as temp:
    folder=Path(temp);src=folder/'A.png';dst=folder/'B.png'
    if '--preview' in sys.argv:
        with Image.open(sys.argv[-1]) as image:image.convert('RGB').save(src)
    else:Image.new('RGB',(800,500),'#d09b6a').save(src)
    dst.write_bytes(src.read_bytes());orig=identity(dst)
    for stage in (False,True):
        engine,b=create(stage,folder);w=engine.rootObjects()[0];w.setFlag(Qt.WindowTransparentForInput,True);w.show();w.resize(1380,800)
        engine.warnings.connect(lambda rows:errors.extend(map(str,rows)))
        b.notice.connect(print);b.config=QSettings(str(folder/'tests.ini'),QSettings.IniFormat)
        try:
            b.openPath(str(src));wait(ready)
            if not stage:
                b.go(1);wait(ready);b.change(0,0.4);wait(ready);b.rate(4)
                b.go(0);wait(ready);w.toggleFilm();QTest.qWait(300)
                b.filmSet(0,17);wait(ready);b.filmSet(7,1);wait(ready);b.filmSet(8,-1);wait(ready)
                b.filmSet(9,70);wait(ready);b.filmSet(10,35);wait(ready);b.filmSet(11,15);wait(ready)
                recipe=b.values[65:77];assert recipe[7:]==(1,-1,70,35,15)
                shot('Studio6-Film')
                with patch.object(QFileDialog,'getOpenFileNames',return_value=([str(src),str(dst)],'')),patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):b.batchFilm()
                assert b.s['canUndoBatch'];b.go(1);wait(ready)
                assert b.values[65:77]==recipe and b.s['rating']==4 and b.values[0]==.4
                b.undoBatch();wait(ready);assert b.values[65]==0 and b.values[0]==.4 and not b.s['canUndoBatch']
                legacy=folder/'old.prismfilm';legacy.write_text(json.dumps({'format':'prismfilm/1','values':[4,83,15,20,10,0,1]}))
                assert read_recipe(legacy)==(4,83,15,20,10,0,1,0,0,50,0,0)
                assert identity(dst)==orig;print('PASS Studio batch across images, undo, v1 recipe, extra film controls')
            else:
                area=w.findChild(QObject,'stage')
                for tool,x in [('line',430),('ellipse',670)]:
                    w.chooseTool(tool);QTest.qWait(120);p=QPoint(x,280)
                    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,p);QTest.mouseMove(w,p+QPoint(100,60));QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,p+QPoint(170,140));QTest.qWait(80)
                assert area.property('strokeCount')==2
                out=folder/'marked.png';shot('Stage5-Notes')
                with patch.object(QFileDialog,'getSaveFileName',return_value=(str(out),'PNG')):
                    w.exportNotes()
                wait(lambda:not b.s['exporting']); assert out.is_file()
                with Image.open(src) as a,Image.open(out) as r:
                    assert a.size==r.size and ImageChops.difference(a.convert('RGB'),r.convert('RGB')).getbbox()
                for board in ('black','white',''):
                    w.switchBoard(board);QTest.qWait(100)
                    assert area.property('strokeCount')==(0 if board else 2)
                print('PASS BigScreen lines, ellipse, full-size annotated export, board isolation')
            assert not errors,errors
        finally:b.shutdown();w.close();del engine
