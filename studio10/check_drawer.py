"""Standalone Qt demo + checks: python check_drawer.py [--demo] [--native]."""
import os, sys
from pathlib import Path
if '--native' not in sys.argv and '--demo' not in sys.argv:
    os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtCore import QObject, Property, Signal, QUrl, Qt, QPointF, QPoint
from PySide6.QtQuick import QQuickView
from PySide6.QtQml import QQmlComponent
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

class Lab(QObject):
    changed = Signal()
    data = dict(silver=False, motion=True, hist=[(i-25)**2 % 61 + 1 for i in range(64)])
    @Property('QVariantMap', notify=changed)
    def state(self):return self.data
    def update(self, **values):self.data.update(values);self.changed.emit()

base=Path(__file__).resolve().parent
app=QGuiApplication([]);lab=Lab();view=QQuickView();warnings=[]
view.rootContext().setContextProperty('studio',lab)
view.engine().warnings.connect(lambda messages:warnings.extend(m.toString() for m in messages))
for name in ['MotionChart','MotionGlow']:
    comp=QQmlComponent(view.engine(),QUrl.fromLocalFile(str(base/(name+'.qml'))))
    assert comp.isReady(),comp.errorString()
    print('Loaded',name)
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.resize(800,540);view.setColor('#171819');view.setTitle('Prism 10   /   LUMA')
view.setSource(QUrl.fromLocalFile(str(base/'MotionDrawer.qml')))
root=view.rootObject();assert root,warnings
view.show()
assert QTest.qWaitForWindowExposed(view,10000)
view.grabWindow();root.toggle()  # start timing only after the native scene graph has rendered

def at_stop(which):
    import time
    deadline=time.monotonic()+5
    while abs(root.property('lift')-root.property(which))>.25 and time.monotonic()<deadline:
        QTest.qWait(25)
    QTest.qWait(90)
if '--demo' in sys.argv:
    from PySide6.QtGui import QShortcut
    shortcut=QShortcut('H',view);shortcut.activated.connect(root.toggle)
    view.setTitle('Prism 10   /   LUMA     ·     H')
    code=app.exec();view.setSource(QUrl());sys.exit(code)

def item(s):return root.findChild(QObject,s)
def pos(s,frac=.5):
    o=item(s);return o.mapToScene(QPointF(o.width()*frac,o.height()/2)).toPoint()
def drag(start,end):
    QTest.mousePress(view,Qt.LeftButton,Qt.NoModifier,start)
    QTest.mouseMove(view,end,15);QTest.qWait(16)
def release(end):QTest.mouseRelease(view,Qt.LeftButton,Qt.NoModifier,end)

at_stop('midLift')
assert root.property('opened') and abs(root.property('lift')-root.property('midLift'))<1,root.property('lift')
chart=item('motionChart');glow=item('motionGlow');phase=glow.property('phase')
a,b=pos('scopePlot',.1),pos('scopePlot',.8);drag(a,b);release(b)
assert chart.property('selected')==50,chart.property('selected')
QTest.qWait(170);assert glow.property('phase')!=phase
lab.update(silver=True,hist=[0]*50+[300]+[0]*13)
assert chart.property('count')==300 and chart.property('fraction')==100
start=pos('scopeHandle',.56);end=start-QPoint(0,201);drag(start,end)
assert 374<root.property('lift')<401,root.property('lift')
release(end);at_stop('maxLift')
assert root.property('level')==2 and abs(root.property('lift')-374)<1
lab.update(motion=False)
start=pos('scopeHandle',.56);end=QPoint(start.x(),539);drag(start,end)
assert 20<root.property('lift')<48,root.property('lift')
release(end);assert root.property('level')==0 and root.property('lift')==48
view.resize(304,360);QTest.qWait(40)
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,pos('scopeHandle'))
assert root.property('level')==1
lab.update(hist=[]);assert chart.property('count')==0
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,pos('scopeClose'))
assert not root.property('opened') and root.property('lift')==0
assert not warnings,warnings
print('PASS chart snap, live meter, rotating halo, both rubber stops, 3 detents, small viewport, motion off and close')
view.close();view.setSource(QUrl())  # release QML bindings before destroying the fake bridge
