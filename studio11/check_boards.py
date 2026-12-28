"""Run directly: python check_boards.py [--preview]."""
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt, QPoint, QPointF, QObject, QEventLoop, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog
from main import create

app = QApplication([])
engine, bridge = create(stage=True)
w = engine.rootObjects()[0]
stage = w.findChild(QObject, 'stage')
warnings = []
engine.warnings.connect(lambda rows: warnings.extend(map(str, rows)))


def wait(check):
    end = time.monotonic() + 10
    while not check():
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()
        assert time.monotonic() < end, (warnings, w.property('message'))


def click(control):
    item = w.findChild(QObject, control)
    # A delayed native first frame can leave the hidden welcome dock's old
    # geometry in place. Settle the nested positioners before hit testing.
    row = item.parentItem()
    for child in row.parentItem().childItems():
        if child.isVisible():
            child.forceLayout()
    row.parentItem().forceLayout()
    QTest.qWait(80)
    pos = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
    assert item.isVisible() and item.isEnabled() and 0 < pos.x() < w.width()
    # Move into the target first, then allow a native frame for the press.
    QTest.mouseMove(w, pos)
    QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, pos)
    QTest.qWait(40)
    QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, pos)
    QTest.qWait(80)


def draw(y):
    p = QPoint(200,y)
    QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    QTest.mouseMove(w, p + QPoint(150, 0))
    QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p + QPoint(300, 0))
    QTest.qWait(70)


def check(key, count):
    actual = (stage.property('pageKey'), stage.property('strokeCount'))
    assert actual == (key,count), (actual, warnings)


with TemporaryDirectory() as tmp:
    try:
        w.resize(800,540)
        w.requestActivate()
        wait(w.isActive)
        w.switchBoard('white')
        QTest.qWait(300)
        draw(210)
        check('board:white:1', 1)
        click('addPage')
        check('board:white:2', 0)
        draw(250)
        draw(280)
        check('board:white:2', 2)
        w.switchBoard('black')
        check('board:black:1', 0)
        QTest.keyClick(w, Qt.Key_N, Qt.ControlModifier)
        check('board:black:2', 0)
        draw(230)
        check('board:black:2', 1)
        path = Path(tmp)/'black.png'
        stage.magnify(2,400,270)
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'PNG')):
            click('exportBoard')
        w.switchBoard('white')
        check('board:white:2', 2)
        QTest.keyClick(w,Qt.Key_Left)
        check('board:white:1', 1)
        QTest.keyClick(w,Qt.Key_Z,Qt.ControlModifier)
        check('board:white:1', 0)
        QTest.keyClick(w,Qt.Key_Right)
        check('board:white:2', 2)
        wait(lambda: not bridge.s['exporting'])
        with Image.open(path) as im:
            assert im.size == (3840,2592), im.size
            assert im.getpixel((0,0)) == (19,39,36)
            assert im.getpixel((1440,1104)) == (128,255,204)
        path = Path(tmp)/'white.jpg'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'JPEG')):
            QTest.keyClick(w,Qt.Key_S,Qt.ControlModifier)
        wait(lambda: not bridge.s['exporting'])
        with Image.open(path) as im:
            assert im.format == 'JPEG' and im.size == (3840,2592)
            assert min(im.getpixel((0,0))) > 240 and im.getpixel((1440,1200))[0] < 80
        if '--preview' in sys.argv:
            w.resize(1280,800)
            w.wake()
            QTest.qWait(400)
            assert w.grabWindow().save('Stage6-Boards.png')
        w.switchBoard('')
        w.switchBoard('black')
        check('board:black:2', 1)
        w.chooseTool('pan')
        QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, QPoint(200,230))
        QTest.mouseMove(w,QPoint(420,230))
        QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, QPoint(550,230))
        check('board:black:1', 0)
        for _ in range(65): w.addPage()
        check('board:black:64', 0)
        assert not warnings, warnings
        print('PASS BigScreen 6: independent 64-page decks, undo, swipe, shortcuts, 800x540 dock, full-page PNG and JPEG pixels')
    finally:
        bridge.shutdown()
        w.close()
        del engine
