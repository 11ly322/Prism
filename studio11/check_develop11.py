"""Offscreen RAW II interactions; use only the public Studio adapter contract."""
from copy import deepcopy
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from develop11 import Panel
from workspace11 import style


class Host:
    def __init__(self):
        image = QImage(620, 350, QImage.Format_RGB32)
        image.fill(0xff2288aa)
        original = image.copy()
        original.fill(0xff8b7781)
        self.provider = SimpleNamespace(image=image, original=original)
        self.history = [{}]

    def proSettings(self, section):
        assert section == 'develop'
        return deepcopy(self.history[-1])

    def setPro(self, section, opts):
        assert section == 'develop'
        self.history.append(deepcopy(opts))
        return True


def check():
    app = QApplication.instance() or QApplication(['test', '-platform', 'offscreen'])
    host = Host()
    panel = Panel(host)
    panel.setStyleSheet(style())
    panel.show()
    app.processEvents()
    assert not panel.isModal() and panel.poll.isActive()
    assert len(host.history) == 1
    panel.gamut.setCurrentIndex(2)
    panel.controls['kelvin'][1].setValue(5800)
    assert host.history[-1] == {'kelvin': 5800, 'gamut': '2020'}
    panel.wb_button.click()
    assert panel.preview.image.cacheKey() == host.provider.original.cacheKey()
    QTest.mouseClick(panel.preview, Qt.LeftButton, pos=panel.preview.area().center().toPoint())
    assert 'wb' in host.history[-1] and 'kelvin' not in host.history[-1]
    panel._clear_wb()
    assert host.history[-1] == {'gamut': '2020'}
    panel.tabs.setCurrentIndex(3)
    panel.point_button.click()
    QTest.mouseClick(panel.preview, Qt.LeftButton, pos=panel.preview.area().center().toPoint())
    assert host.history[-1]['point'] == [34, 136, 170]
    panel.controls['hue'][0].setValue(125)
    assert host.history[-1]['hue'] == 125
    panel.tabs.setCurrentIndex(4)
    panel.channel.setCurrentIndex(1)
    app.processEvents()
    pos = panel.curve.to_pos((.35, .55)).toPoint()
    QTest.mouseClick(panel.curve, Qt.LeftButton, pos=pos)
    assert len(host.history[-1]['curves']['R']) == 3
    QTest.mouseClick(panel.curve, Qt.RightButton, pos=pos)
    assert len(host.history[-1]['curves']['R']) == 2
    n = len(host.history)
    for i in range(panel.monitor.count()):
        panel.monitor.setCurrentIndex(i)
        panel.overlay.setCurrentIndex(i % 3)
        app.processEvents()
        assert not panel.grab().isNull()
        if i:
            assert not panel.scopes.graph.isNull()
    assert len(host.history) == n
    panel._reset()
    assert host.history[-1] == {}
    host.history.pop()  # External undo while the non-modal window is visible.
    panel.refresh()
    assert panel.opts == host.history[-1]
    panel.close()
    assert not panel.poll.isActive()
    panel.show()
    panel.shutdown()
    assert not panel.isVisible() and not panel.pending.isActive() and not panel.poll.isActive()
    print('RAW II: non-modal panel, two samplers, history, spline, overlays, four scopes, shutdown OK')


if __name__ == '__main__':
    check()
