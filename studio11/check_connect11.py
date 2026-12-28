"""Run with ../.rawenv/Scripts/python -B check_connect11.py; no real device or process."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QEventLoop,QTimer
from PySide6.QtWidgets import QApplication

import connect11 as c
from main import Studio, Provider
from test_connect11 import png
from test_dng import make_dng
from rawengine import is_prism_tiff
from library import identity, DEFAULT


def wait(test, timeout=12):
    until = monotonic()+timeout
    while not test():
        assert monotonic()<until, 'Qt timeout'
        loop=QEventLoop()
        QTimer.singleShot(25,loop.quit)
        loop.exec()


def check():
    app=QApplication(['Prism connect check','-platform','offscreen'])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        hot=root/'Hot folder'
        hot.mkdir()
        old=hot/'start.png'
        old.write_bytes(png())
        host=Studio(Provider(),folder=root/'private')
        notices=[]
        host.notice.connect(notices.append)
        try:
            host.openTool('connect')
            p=host.tools['connect']
            assert p.isVisible() and not p.isModal() and p.tabs.count()==4
            assert p.plugins.count()==2 and p.archives.count()==1
            p.inbox.setText(str(hot))
            p.watch_button.click()
            wait(lambda:p.watch)
            assert not host.s['asset']
            p.hide()
            shot=hot/'new.png'
            shot.write_bytes(png()[:15])
            wait(lambda:'1 ' in p.watch_status.text())
            assert not host.s['asset']
            shot.write_bytes(png('green'))
            wait(lambda:host.s['ready'] and host.s['asset']==str(shot))
            p.watch_button.click()
            assert not p.watch
            print('PASS offscreen Studio: hot folder, partial file, baseline, hidden auto-open, stop')
            copies=root/'copies'
            copies.mkdir()
            p.destination.setText(str(copies))
            p.start_import([old])
            wait(lambda:host.s['ready'] and host.s['asset']==str(copies/old.name))
            assert old.read_bytes()==png()
            p.tabs.setCurrentIndex(2)
            p.show()
            p.enable_button.click()
            assert p.apply_button.isEnabled()
            p.apply_button.click()
            wait(lambda:not host.s['busy'])
            assert host.values[0]==.18 and len(host.undo_stack)==1
            host.action('undo')
            wait(lambda:not host.s['busy'])
            assert host.values==DEFAULT
            p.disable_all()
            assert not p.apply_button.isEnabled()
            print('PASS import, apply JSON to actual Studio recipe, undo and disable')
            p.tabs.setCurrentIndex(1)
            exe=root/'stub editor.exe'
            exe.write_bytes(b'not a program')
            p.editor.setText(str(exe))
            with patch.object(c,'QProcess') as launcher:
                launcher.startDetached.return_value=(True,0)
                with patch.object(p,'confirm',return_value=False):
                    p.send_button.click()
                    launcher.startDetached.assert_not_called()
                with patch.object(p,'confirm',return_value=True):
                    p.send_button.click()
                    wait(lambda:p.send_button.isEnabled())
                assert p.returns, p.log.toPlainText()
                target,=p.returns
                launcher.startDetached.assert_called_once_with(str(exe),[str(target)],str(root))
                assert target!=old and Image.open(target).size==(18,20)
                target.write_bytes(png('blue'))
                wait(lambda:host.s['ready'] and host.s['asset']==str(target))
                p.stop_return()
                assert not p.returns and target.exists()
            print('PASS full-size PNG render, explicit consent + mocked EXE handoff, actual stable save return')
            raw=root/'shot.dng'
            make_dng(raw)
            out=c.external_copy(raw,copies,(0,DEFAULT,identity(raw),'.tif'))
            assert is_prism_tiff(out)
            print('PASS synthetic DNG -> Studio full-size 16-bit TIFF')
            p.tabs.setCurrentIndex(3)
            p.check_model()
            wait(lambda:p.verify_button.isEnabled())
            assert c.YUNET_SHA in p.log.toPlainText()
            p.toggle_watch()
            wait(lambda:p.watch)
        except Exception:
            if 'p' in locals(): print(ascii(p.log.toPlainText()))
            print(ascii(notices))
            raise
        finally:
            host.shutdown()
        assert p.stop.is_set() and not p.timer.isActive() and not p.jobs
        print('PASS YuNet verification and shutdown during active watch')


if __name__=='__main__':
    check()
