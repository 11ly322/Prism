"""Validate offline non-destructive edits, real panel path and return to the same original."""
import tempfile
from pathlib import Path
from PIL import Image
from unittest.mock import patch
from main import QApplication,Studio,Provider,QFileDialog,QMessageBox
from check_catalog11 import wait_until
from library import identity

app=QApplication(['offline','-platform','offscreen']);app.setQuitOnLastWindowClosed(False)
with tempfile.TemporaryDirectory() as folder:
    d=Path(folder);p=d/'test.jpg';Image.new('RGB',(1450,1080),(45,45,45)).save(p)
    key=identity(p);host=Studio(Provider(),folder=d);hints=[];host.notice.connect(hints.append)
    try:
        host.openTool('catalog');panel=host.tools['catalog'];panel.import_paths([p]);wait_until(lambda:not panel.job)
        row=panel.catalog.query()[0];moved=d/'detached.jpg';assert p.parent==d and not moved.exists();p.rename(moved)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):panel.open_row(row)
        wait_until(lambda:not host.s['busy']);assert host.s['offline'] and host.key==key and host.s['width']<=768
        host.change(0,1.0);wait_until(lambda:not host.s['busy'])
        with patch.object(QFileDialog,'getSaveFileName') as dialog:
            host.browse('save');assert not dialog.called
        assert moved.parent==d and not p.exists();moved.rename(p);host.openPath(str(p));wait_until(lambda:not host.s['busy'])
        assert host.s['width']==1450 and host.s['ev']==1.0 and not host.s['offline']
        print('PASS offline proxy edit, export blocked, original reconnected with edit')
    finally:host.shutdown()
