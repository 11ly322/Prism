import json, sqlite3, time, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from PySide6.QtCore import Qt, QObject, QPoint, QEventLoop, QTimer, QSettings
from PySide6.QtTest import QTest
from main import QApplication, create, QFileDialog
from library import DEFAULT, identity
from extras import read_notes

app=QApplication([])
errors=[]

def wait(test):
    loop=QEventLoop();timer=QTimer();timer.timeout.connect(lambda:loop.quit() if test() else None)
    timer.start(20);timeout=QTimer();timeout.setSingleShot(True);timeout.timeout.connect(loop.quit);timeout.start(9000)
    loop.exec();timer.stop();timeout.stop();assert test(),errors
    QTest.qWait(60)

def snap(name):
    if '--preview' in sys.argv:
        QTest.qWait(400);assert w.grabWindow().save(name+'.png')

def open_app(stage):
    global engine,w,b
    engine,b=create(stage,folder)
    engine.warnings.connect(lambda items:errors.extend(str(x) for x in items))
    b.notice.connect(print)
    b.config=QSettings(str(folder/'test.ini'),QSettings.IniFormat)
    w=engine.rootObjects()[0];w.resize(1350,860);b.openPath(str(src));wait(ready)

def ready():return b.s['ready'] and not b.s['busy']

def draw(tool):
    w.setProperty('tool',tool); QTest.qWait(50)
    pos=QPoint(580,360)
    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,pos)
    QTest.mouseMove(w,pos+QPoint(140,40)); QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,pos+QPoint(140,80)); QTest.qWait(50)

with TemporaryDirectory() as tmp:
    folder=Path(tmp);src=folder/'test.png'
    if '--preview' in sys.argv:
        with Image.open(sys.argv[-1]) as im: im.convert('RGB').save(src)
    else:Image.new('RGB',(480,320),(120,70,30)).save(src)
    old=folder/'recipes-v1.sqlite';db=sqlite3.connect(old);db.execute('create table edits(asset text primary key, recipe text not null)');db.execute('insert into edits values(?,?)',(identity(src),json.dumps([DEFAULT[:12],[DEFAULT[:12]],[],3])));db.commit();db.close();unchanged=old.read_bytes()
    open_app(False)
    try:
        assert b.s['rating']==3 and len(b.s['grade'])==53
        w.setProperty('edit',True);w.setProperty('developTool',1);QTest.qWait(260)
        b.setGrade(2,151);wait(ready);assert b.s['grade'][2]==151;snap('StudioCurve')
        w.setProperty('developTool',2);b.setGrade(21,-26);wait(ready)
        w.setProperty('developTool',3);b.setWheel(1,145,23);wait(ready);assert b.s['grade'][47:49]==[145,23];snap('StudioGrade')
        cube=folder/'swap.cube';cube.write_text('LUT_3D_SIZE 2\n'+'\n'.join(f'{z} {y} {x}' for z in (0,1) for y in (0,1) for x in (0,1)))
        b.browse('manager');b.looks.include([str(cube)]);wait(lambda:len(b.looks.rows)==2 and bool(b.looks.rows[1]['src']))
        assert any(x.isVisible() and 'LUT' in x.title() for x in app.topLevelWindows())
        b.looks.select(1);wait(ready);assert b.s['lut']==cube.name
        for window in app.topLevelWindows():
            if window!=w:window.hide()
        out=folder/'export.png'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(out),'PNG')):b.browse('save')
        wait(lambda:not b.s['exporting'])
        with Image.open(out) as result:
            for x,y in [(1,2),(80,50),(250,220)]:assert result.getpixel((x,y))[:3]==b.provider.image.pixelColor(x,y).getRgb()[:3]
        assert old.read_bytes()==unchanged
        b.action('undo');wait(ready);assert b.s['lut']==''
        print('PASS migration / advanced grade / LUT / preview and export match')
    finally:b.shutdown();w.close();del engine
    open_app(True)
    try:
        area=w.findChild(QObject,'stage');assert b.values==DEFAULT
        for tool in ('pen','highlighter','rect','arrow'):draw(tool)
        assert area.property('strokeCount')==4,area.property('strokeCount')
        file=folder/'notes.prism.json'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(file),'JSON')):w.transferNotes(True)
        assert len(json.loads(read_notes(file,b.s)))==4
        draw('eraser');assert area.property('strokeCount')<4
        area.undo();assert area.property('strokeCount')==4
        area.clearInk();assert area.property('strokeCount')==0
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(file),'JSON')):w.transferNotes(False)
        assert area.property('strokeCount')==4
        area.undo();assert area.property('strokeCount')==0
        w.chooseTool('pen');snap('StageTools')
        assert not errors,errors
        print('PASS 4 drawing tools / eraser undo / JSON roundtrip / undo load')
    finally:b.shutdown();w.close();del engine
