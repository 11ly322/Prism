"""Run with no arguments for a headless exercise or --demo for an interactive shelf."""
from pathlib import Path
import os, sys, time
if '--demo' not in sys.argv: os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QPointF, QUrl, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from film import FILM_NAMES

app=QGuiApplication([])
engine=QQmlApplicationEngine()
messages=[]
engine.warnings.connect(lambda lines:messages.extend(str(m) for m in lines))
engine.rootContext().setContextProperty('stocks',list(FILM_NAMES))
engine.loadData('''import QtQuick
Window {
    width: 1080; height: 760; visible: true; color: '#151618'
    title: 'Prism 10.0.1   /   Motion • 01 03 07 08'
    property bool effects: true
    property int chosen: 0
    property int hovered: 0
    QtObject {
        id: studio
        property var state: ({filmNames:stocks, film:[chosen], silver:false, motion:effects})
        function filmHover(n) { hovered=n }
        function filmSet(i,n) { chosen=n }
    }
    LabStocks {
        id: shelf; objectName: 'rack'; x: 20; y: 12; width: 280; height: parent.height-y
        dataState: studio.state; motion: effects; sheet: false
    }
    Column {
        x: 360; y: 70; spacing: 16
        Text { text: 'PRISM   /   MOTION STUDY'; color: '#ff7356'; font.pixelSize: 13; font.letterSpacing: 1 }
        Text { text: '按住胶片盒滑动 · 点击右上角 ⤢ 展开 · Esc 返回'; color: '#eee'; font.pixelSize: 18 }
        Text { text: stocks[(hovered || chosen || 1)-1]; color: '#eee'; font.pixelSize: 30 }
        Row {
            spacing: 16
            Chip { objectName: 'chip'; label: '重新弹入'; onClicked: shelf.reveal() }
            StageKey { objectName: 'stageKey'; label: effects ? '关闭动效' : '开启动效'; onClicked: effects=!effects }
        }
    }
}'''.encode(),QUrl.fromLocalFile(str(Path(__file__).with_name('StockMotionDemo.qml').resolve())))
assert engine.rootObjects(),messages
w=engine.rootObjects()[0]
if '--demo' in sys.argv:sys.exit(app.exec())


def find(name,root=None):
    node=root if root is not None else w.contentItem()
    if node.objectName()==name:return node
    for c in node.childItems():
        child=find(name,c)
        if child is not None:return child
    if root is None:raise AssertionError(name)


def point(item,x=.5,y=.5):
    return item.mapToScene(QPointF(item.width()*x,item.height()*y)).toPoint()


def click(name):
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(find(name)))


def wait(fn,sec=2.):
    end=time.monotonic()+sec
    while not fn() and time.monotonic()<end:QTest.qWait(10)
    assert fn(),messages


w.requestActivate();wait(w.isActive);QTest.qWait(650)
rack=find('rack');arrival=find('arrival1');late=find('arrival6')
rack.reveal();wait(lambda: arrival.property('rise')>0)
assert late.property('rise')<arrival.property('rise')
wait(lambda: not late.property('arriving'))
assert late.property('rise')==1
print('PASS 07 staggered viewport reveal')
box=find('filmStock1');panel=find('tilt1');glare=find('specular',panel)
QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,point(box,.26,.4));QTest.qWait(100)
assert panel.property('yaw')<0 and panel.property('pitch')>0 and glare.opacity()>.5
QTest.mouseMove(w,point(box,.7,.42));QTest.qWait(40)
assert panel.property('yaw')>0
QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,point(box,.7,.42))
wait(lambda: abs(panel.property('yaw'))<.01 and glare.opacity()==0)
assert w.property('chosen')==1
print('PASS 01 drag-tracked tilt, gloss, spring return and stock selection')
viewer=find('filmBoxViewer');detail=find('stockDetail');source=point(box)
click('filmZoom1');wait(lambda: .08<viewer.property('progress')<.92)
assert box.width()<detail.width()<800 and not arrival.isVisible()
wait(lambda: viewer.property('progress')==1 and find('stockHires').opacity()>.99)
assert viewer.isVisible() and detail.width()>500
QTest.keyClick(w,Qt.Key_Escape);wait(lambda: .08<viewer.property('progress')<.92)
wait(lambda: not viewer.isVisible());assert arrival.isVisible() and point(box)==source
print('PASS 03 shared geometry, full texture, reverse to exact origin')
for name in ['chip','stageKey']:
    control=find(name);face=control if name=='chip' else find('keyFace',control)
    pos=point(control)
    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,pos);QTest.qWait(420)
    assert abs(face.scale()-.96)<.004 and find('pressShade',control).opacity()>.95,face.scale()
    QTest.mouseMove(w,point(rack,.1,.1))
    QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,point(rack,.1,.1))
    wait(lambda:face.scale()>1.0002)
    wait(lambda:face.scale()==1)
print('PASS 08 Studio and Stage: .96 compression, inset, overshoot and settle')
w.setProperty('effects',False);rack.reveal();click('filmZoom1')
assert viewer.property('progress')==1 and not arrival.property('arriving')
click('stockBack');assert not viewer.isVisible()
QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,point(box,.2,.3));QTest.qWait(80)
assert panel.property('yaw')==0 and glare.opacity()==0
QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,point(box,.2,.3))
assert not messages,messages
print('PASS reduced motion and no QML warnings')
w.close();del engine
