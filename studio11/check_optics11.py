"""Offscreen RAW II optics check. No access to the user's QSettings store."""
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from check_develop11 import Host
from develop11 import Panel, _image
from library import DEFAULT
import optics11 as optics
from rawengine import RawDocument, as_image
from workspace11 import apply_develop, style


class Settings(dict):
    Status = QSettings.Status
    value = dict.get
    setValue = dict.__setitem__

    def sync(self):
        pass

    def status(self):
        return self.Status.NoError


def check():
    app = QApplication.instance() or QApplication(['test', '-platform', 'offscreen'])
    path = Path(__file__).resolve().parents[1]/'raw-more'/'Nikon-Z5.NEF'
    host = Host()
    host.paths, host.s, host.config = [path], {'index': 0}, Settings()
    if path.is_file():
        doc = RawDocument(path)
        try:
            src = doc.render(DEFAULT, None, 900)
        finally:
            doc.close()
        host.provider.original = host.provider.image = _image(np.asarray(as_image(src)))
        meta = optics.metadata(path)
        assert 'NIKKOR Z 50mm f/1.8 S' == meta['lens'] and 'NIKON Z 5' == meta['body']
    else:
        src = np.arange(480*320*3, dtype=np.uint16).reshape(320, 480, 3)
        meta = dict(optics.metadata(None), body='Synthetic', lens='Test lens 28mm')
    settings = {'distortion': 4, 'caRed': -16, 'caBlue': 12, 'defringe': 40}
    other = optics.make_profile('Other', dict(meta, lens='Another lens'), {'caBlue': 22})
    optics.store_profiles(host.config, [other])

    def panel():
        with patch.object(optics, 'metadata', return_value=meta) if not path.is_file() else patch.object(
                optics, 'metadata', wraps=optics.metadata):
            p = Panel(host)
        p.setStyleSheet(style())
        p.tabs.setCurrentIndex(2)
        p.show()
        app.processEvents()
        assert meta['lens'] in p.camera_info.text() and not p.grab().isNull()
        return p

    p = panel()
    assert host.history == [{}] and not p.load_lens.isEnabled()
    for key, val in {**settings, 'rotate': 33, 'kelvin': 6000}.items():
        p.controls[key][0].setValue(val)
    with patch('develop11.QInputDialog.getText', return_value=('Test A', True)):
        p.save_lens.click()
    assert optics.profiles(host.config)[1]['corrections'] == settings
    p.shutdown()
    host.history = [dict(zoom=124, vignette=22, rotate=-50)]
    p = panel()
    p.match_lens.click()
    assert len(host.history) == 1 and p.lens_list.count() == 2
    assert p.lens_list.currentData()['name'] == 'Test A'
    p.load_lens.click()
    assert len(host.history) == 2 and host.history[-1] == dict(settings, zoom=124, rotate=-50)
    out = apply_develop(src, {'develop': settings}, raw=True)
    assert out.dtype == np.uint16 and out.shape == src.shape and not np.array_equal(out, src)
    print(optics.describe(meta), src.shape, out.dtype, 'sample horizon:', optics.horizon(src))
    p.match_lens.click()
    p.lens_list.setCurrentIndex(1)
    with patch('develop11.QMessageBox.question', return_value=QMessageBox.No) as ask:
        p.load_lens.click()
        ask.assert_called_once()
    assert len(host.history) == 2
    with patch('develop11.QMessageBox.question', return_value=QMessageBox.Yes):
        p.remove_lens.click()
    assert len(optics.profiles(host.config)) == 1 and len(host.history) == 2
    img = np.zeros((320, 640, 3), np.uint8)
    host.provider.original = _image(img)
    p.straighten.click()
    assert len(host.history) == 2
    cv2.line(img, (0, 110), (639, 175), (255,)*3, 5)
    host.provider.original = _image(img)
    p.straighten.click()
    assert abs(host.history[-1]['rotate'] + 58) <= 2
    p.straighten.click()
    assert len(host.history) == 3
    host.history.pop()
    p.refresh()
    assert p.controls['rotate'][0].value() == -50
    p.shutdown()
    print('RAW II optics: save, reopen, filter, single history commit, mismatch guard, delete, straighten, undo OK')


if __name__ == '__main__':
    check()
