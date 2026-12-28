"""Offline Qt interaction checks; no global environment changes or output files."""
import json
import sys
from types import SimpleNamespace
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import local11 as m


class Host:
    def __init__(self, pixels):
        self.provider = SimpleNamespace(beforeLocal=m._image(pixels), image=QImage(), original=QImage())
        self.opts = {}
        self.commits = []

    def proSettings(self, name):
        assert name == 'local'
        return self.opts

    def setPro(self, name, opts):
        assert name == 'local'
        self.opts = json.loads(json.dumps(opts, allow_nan=False))
        self.commits.append(self.opts)


def main():
    app = QApplication.instance() or QApplication(['local-check', '-platform', 'offscreen'])
    errors = []
    def record(t, ex, tb):
        errors.append(ex)
        sys.__excepthook__(t, ex, tb)
    sys.excepthook = record
    a = np.full((320, 480, 3), [150, 170, 185], 'B')
    cv.circle(a, (240, 160), 48, (117, 40, 23), -1)
    cv.circle(a, (65, 49), 3, (0, 0, 0), -1)
    cv.line(a, (74, 252), (405, 280), (5, 5, 5), 1)
    host = Host(a)
    panel = m.Panel(host)
    panel.resize(920, 650)
    panel.show()
    app.processEvents()
    canvas = panel.canvas

    def paint(first, last=None, button=Qt.LeftButton):
        p = canvas.position(first).toPoint()
        end = canvas.position(last).toPoint() if last else p
        QTest.mousePress(canvas, button, pos=p)
        QTest.mouseMove(canvas, end)
        QTest.mouseRelease(canvas, button, pos=end)
        panel.refresh()
        app.processEvents()
        assert panel.commit.isEnabled(), panel.status.text()
        assert not errors, errors

    paint((.25, .5), (.75, .5))
    assert len(panel.layers) == 1
    panel.sliders['ev'].setValue(100)
    panel.refresh()
    assert not panel.overlay.isChecked()
    assert m._rgb(canvas.frame)[160, 240, 0] > a[160, 240, 0]
    paint((.5, .5), button=Qt.RightButton)
    assert panel.current()['parts'][-1]['op'] == 'subtract'
    panel.undo()
    assert len(panel.current()['parts']) == 1
    panel.redo()
    assert len(panel.current()['parts']) == 2
    panel.inverse.click()
    assert panel.current()['invert']
    panel.inverse.click()
    for key in ['radial', 'linear', 'color', 'luma', 'subject', 'background']:
        panel.new()
        panel.choose(key)
        paint((.25, .2), (.75, .8))
        assert panel.current()['parts'], (key, panel.status.text())
        panel.delete()
    panel.choose('clone')
    paint((.5, .5))
    paint((.8, .5))
    assert panel.current()['method'] == 'clone'
    assert m._rgb(canvas.frame)[160, 384, 0] == a[160, 240, 0]
    panel.choose('heal')
    paint((.135, .154))
    assert panel.current()['method'] == 'heal'
    panel.tabs.setCurrentIndex(3)
    for wires in [False, True]:
        panel.find(wires)
        panel.refresh()
        assert panel.current()['parts'][0]['type'] == 'outline'
        panel.delete()
    panel.commit.click()
    assert len(host.commits) == 1 and not panel.isVisible()
    assert len(host.opts['layers']) == 3
    snapshot = json.dumps(host.opts)
    panel.show()
    panel.clear()
    panel.reject()
    assert json.dumps(host.opts) == snapshot and len(host.commits) == 1
    host.opts = {}
    fixture = Path(__file__).resolve().parents[1]/'.rawenv'/'astronaut.png'
    if fixture.is_file():
        with Image.open(fixture) as image:
            face = np.array(image.convert('RGB'))
        host.provider.beforeLocal = m._image(np.hstack([face, face]))
        panel.show()
        panel.tabs.setCurrentIndex(1)
        panel.detect()
        assert len(panel.detected) == 2
        panel.people.setCurrentIndex(1)
        panel.make_face()
        panel.sliders['retouch'].setValue(85)
        panel.refresh()
        app.processEvents()
        result = m._rgb(panel.canvas.frame)
        np.testing.assert_array_equal(result[:, :512], face)
        assert np.count_nonzero(result[:, 512:] != face) > 1000
        panel.zone.setCurrentIndex(panel.zone.findData('eyes'))
        panel.make_face()
        panel.sliders['ev'].setValue(40)
        panel.save()
        assert len(host.opts['layers']) == 2 and host.opts['layers'][1]['parts'][0]['zone'] == 'eyes'
        print('two-person YuNet, skin and eyes OK')
    host.provider.beforeLocal = QImage()
    panel.show()
    assert not panel.commit.isEnabled()
    m.shutdown()
    app.processEvents()
    assert not panel.timer.isActive() and not panel.isVisible()
    assert not errors, errors
    print('offscreen strokes, gradients, range, GrabCut, clone, repairs, history and panel reuse OK')


if __name__ == '__main__':
    main()
