"""Run with ../.rawenv/Scripts/python -B check_compute11.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
from PIL import Image
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from compute11 import MODES, Panel
from test_dng import make_dng
from workspace11 import style


def run(panel, app, button):
    button.click()
    assert panel.job and not panel.export.isEnabled()
    loop = QEventLoop()
    panel.job.finished.connect(loop.quit)
    timeout = QTimer(singleShot=True)
    timeout.timeout.connect(loop.quit)
    timeout.start(30000)
    loop.exec()
    app.processEvents()
    assert panel.job is None and panel.progress.value() == 100, panel.status.text()
    assert panel.export.isEnabled() and not panel.canvas.pixmap().isNull()


def check():
    app = QApplication.instance() or QApplication(['check', '-platform', 'offscreen'])
    with TemporaryDirectory() as folder:
        root = Path(folder)
        dng, other = root/'原片.dng', root/'样本.png'
        make_dng(dng)
        Image.fromarray(np.random.default_rng(31).integers(0, 255, (320, 512, 3), 'u1')).save(other)
        before = {p:p.read_bytes() for p in (dng, other)}
        host = SimpleNamespace(selected_paths=[], s={'asset': str(dng)}, data_dir=root)
        panel = Panel(host)
        try:
            panel.setStyleSheet(style())
            panel.show()
            app.processEvents()
            assert panel._paths() == [str(dng)]
            assert panel.mode.count() == len(MODES)
            run(panel, app, panel.preview)
            assert not panel.folder.exists()
            panel.mode.setCurrentIndex(panel.mode.findData('x2'))
            run(panel, app, panel.export)
            out, = panel.folder.glob('*.png')
            with Image.open(out) as result:
                assert result.size == (1024, 640)
            panel.mode.setCurrentIndex(panel.mode.findData('bayer'))
            assert panel.edge.currentData() == 0 and not panel.opencl.isChecked()
            run(panel, app, panel.export)
            import tifffile
            tiff, = panel.folder.glob('*.tif')
            assert tifffile.imread(tiff).dtype == np.uint16
            panel.hide()
            host.selected_paths = [str(other), str(dng)]
            panel.show()
            app.processEvents()
            assert panel._paths() == host.selected_paths
            panel.mode.setCurrentIndex(panel.mode.findData('mean'))
            panel.align.setChecked(False)
            run(panel, app, panel.export)
            assert len(list(panel.folder.glob('*.png'))) == 2
            panel._remove()
            assert not panel.export.isEnabled()
            panel.refresh(True)
            panel.mode.setCurrentIndex(panel.mode.findData('clean'))
            panel.export.click()
            panel.cancel.click()
            panel.shutdown()
            panel.shutdown()
            app.processEvents()
            assert panel.job is None and len(list(panel.folder.glob('*.png'))) == 2
            assert all(p.read_bytes() == data for p, data in before.items())
        finally:
            panel.shutdown()
            panel.close()
        print('compute11: offscreen preview, RAW x2, selection refresh, multi-frame export, cancellation, shutdown OK')


if __name__ == '__main__':
    check()
