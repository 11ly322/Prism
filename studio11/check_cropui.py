"""Qt pointer regression for Studio's non-destructive crop and portrait tools."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt, QPoint, QPointF, QSettings, QTimer, QEventLoop
from PySide6.QtTest import QTest
from PIL import Image
from main import create, QApplication

app = QApplication([])
errors = []


def wait():
    def ready():
        return b.s['ready'] and not b.s['busy']
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: loop.quit() if ready() else None)
    timer.start(30)
    timeout = QTimer(singleShot=True)
    timeout.timeout.connect(loop.quit)
    timeout.start(30000)
    loop.exec()
    timer.stop(); timeout.stop()
    QTest.qWait(240)
    assert ready(), (errors, b.s['name'])


def find(item, name):
    if item.objectName() == name and item.isVisible():
        return item
    for child in item.childItems():
        widget = find(child, name)
        if widget is not None:
            return widget


def point(name, x=.5, y=.5):
    widget = find(w.contentItem(), name)
    assert widget and widget.isEnabled(), (name, errors)
    pos = widget.mapToScene(QPointF(widget.width()*x, widget.height()*y)).toPoint()
    assert 0 <= pos.x() < w.width() and 0 <= pos.y() < w.height(), (name, pos)
    return pos


def click(name, x=.5):
    QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, point(name, x))
    wait()


def drag(x, y, dx, dy):
    start = point('cropFrame', x, y)
    QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, start)
    for i in range(1, 6):
        QTest.mouseMove(w, start + QPoint(round(dx*i/5), round(dy*i/5)), 10)
    QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, start + QPoint(dx, dy))
    QTest.qWait(50)
    return find(w.contentItem(), 'cropSurface').property('box')


with TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root/'shadow.png'
    Image.new('RGB', (960, 640), (45, 38, 30)).save(src)
    engine, b = create(False, root)
    w = engine.rootObjects()[0]
    w.setFlag(Qt.WindowTransparentForInput, True)
    w.show(); w.resize(1152, 720)
    b.config = QSettings(str(root/'studio.ini'), QSettings.IniFormat)
    engine.warnings.connect(lambda messages: errors.extend(map(str, messages)))
    try:
        b.openPath(str(src)); wait()
        click('developToggle'); click('beginCrop')
        assert b.s['cropping']
        a = drag(0, 0, 71, 52)
        assert .01 < a.x() < .25 and .01 < a.y() < .25 and a.width() < 1, a
        c = drag(.5, .5, -30, -20)
        assert c.x() < a.x() and c.y() < a.y() and c.size() == a.size(), (a, c)
        click('cropRatio2')
        d = drag(1, 1, -56, -50)
        assert abs(d.width()*960 - d.height()*640) < .01 and d.height() < c.height(), d
        click('cropApply')
        saved = tuple(b.s['crop'])
        assert not b.s['cropping'] and saved[2] < .67 and saved[3] < 1, saved
        assert abs(b.s['width'] - b.s['height']) <= 1
        w.resize(780, 540); wait()
        click('beginCrop'); click('cropReset'); click('cropCancel')
        assert tuple(b.s['crop']) == saved
        click('beginCrop'); click('cropReset'); click('cropApply')
        assert tuple(b.s['crop']) == (0, 0, 1, 1)
        click('autoExposure'); assert b.s['ev'] > 0, b.s['ev']
        click('beautySwitch'); assert b.s['beauty'] == 35
        click('beautyAmount', .76); assert 70 < b.s['beauty'] < 85
        click('beautySwitch'); assert not b.s['beauty']
        assert not errors, errors
        print('PASS Studio crop drag, move, ratio, apply, cancel, reset, auto EV, AI controls at 1152x720 and 780x540')
    finally:
        b.shutdown(); w.close(); del engine
