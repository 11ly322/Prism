"""Offline Qt smoke check. Tests use in-memory images, not the user's library."""
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtCore import QEventLoop, QTimer, Qt, QBuffer, QIODevice
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from PIL import Image
import negative11 as lab


class Host:
    def __init__(self):
        scan = Image.new('RGB', (470, 231), (244, 155, 118))
        scan.paste((140, 80, 43), (0, 0, 180, 231))
        self.provider = SimpleNamespace(negative_base=lab._qimage(scan), original=QImage(), image=QImage())
        self.key = 'a'
        self.recipe = {'mode': 'color'}
        self.selected_paths = [f'example{i}.png' for i in range(25)]
        self.history, self.opened = [], []

    def proSettings(self, key):
        assert key == 'negative'
        return self.recipe.copy()

    def setPro(self, key, recipe):
        assert key == 'negative'
        self.history.append((self.key, recipe))
        self.recipe = recipe

    def openTool(self, key):
        self.opened.append(key)


def settle(panel):
    # Wait for the relevant queued signal, not a wall-clock delay that might
    # starve the Python worker or accidentally accept a stale preview.
    loop = QEventLoop()
    deadline = QTimer(singleShot=True)
    deadline.timeout.connect(loop.quit)
    serial = panel._serial
    received = []

    def done(token, result):
        if token == serial:
            received.append(result)
            loop.quit()

    panel.ready.connect(done, Qt.QueuedConnection)
    deadline.start(10000)
    loop.exec()
    panel.ready.disconnect(done)
    deadline.stop()
    assert received and not isinstance(received[0], str), (received, panel.status.text(), panel._future)
    assert not panel.view.output.isNull(), panel.status.text()


def check():
    app = QApplication.instance() or QApplication(['PrismNegative', '-platform', 'offscreen'])
    host = Host()
    p = lab.Panel(host)
    try:
        p.show()
        settle(p)
        assert p.view.output != host.provider.negative_base and p.mode.currentData() == 'color'
        assert '244 / 155 / 118' in p.meter.text(), p.meter.text()
        p.pick.click()
        assert p.view.pick
        QTest.mouseClick(p.view, Qt.LeftButton, Qt.NoModifier, p.view.area().center().toPoint())
        assert p._cfg['rgb'] == [244, 155, 118] and p._cfg['base'] == 'sample'
        assert not p.view.pick and not host.history
        p.split.setChecked(True)
        p.tabs.setCurrentIndex(1)
        p._controls['gain_g'].setValue(121)
        p.auto_range.setChecked(False)
        p.tabs.setCurrentIndex(2)
        p._controls['contrast'].setValue(31)
        p.tabs.setCurrentIndex(3)
        p._controls['grain'].setValue(72)
        settle(p)
        assert p.view.split and p._cfg['gain_g'] == 121
        p.apply_button.click()
        assert not p.isVisible() and p._pool is None
        assert len(host.history) == 1 and not host.opened and host.recipe['grain'] == 72
        assert host.recipe['auto_range'] is False and host.recipe['base'] == 'sample'
        host.key = 'b'
        host.recipe = {'mode': 'bw'}
        host.provider.negative_base = lab._qimage(Image.new('RGB', (200, 120), '#985443'))
        p.show()
        settle(p)
        assert p.mode.currentData() == 'bw' and p.view.output.width() == 200
        assert p._cfg['grain'] == 0 and p._cfg['gain_g'] == 100
        p.preset.activated.emit(1)
        assert p.mode.currentData() == 'color'
        with patch.object(lab, '_thumb', return_value=Image.new('RGB', (48, 32), '#c79866')):
            p.tabs.setCurrentIndex(p.proof_tab)
            p.cols.setValue(6)
            settle(p)
            assert p.save_sheet.isEnabled() and p._sheet.width() == 6*420+18
            p.page.setValue(2)
            settle(p)
            assert p._sheet.width() == 438 and p._sheet.height() == 364
            buf = QBuffer()
            assert buf.open(QIODevice.WriteOnly) and p._sheet.save(buf, 'PNG')
            assert QImage.fromData(buf.data()).size() == p._sheet.size()
            buf.close()
        assert len(host.history) == 1
        p.tabs.setCurrentIndex(0)
        p._reset()
        with patch.object(host, 'setPro', return_value=False):
            p.delivery.click()
            assert p.isVisible() and not host.opened
        p.delivery.click()
        assert host.history[-1] == ('b', {}) and host.opened == ['delivery']
        p.show()
        p.mode.setCurrentIndex(2)
        host.key = 'c'
        p.apply_button.click()
        assert p.isVisible() and len(host.history) == 2
        p.reject()
        p.show()
        p.reject()
        app.processEvents()
        assert p._pool is None and len(host.history) == 2
        print('PASS: preview, sample, split, draft/history, reuse, 25-image proof pagination, PNG, delivery, cancel')
    finally:
        p.shutdown()
        p.close()


if __name__ == '__main__':
    check()
