"""Standalone offscreen smoke test using the real Studio bridge and decoder."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time
from PIL import Image
from PySide6.QtCore import Qt, QEventLoop, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from main import Studio, Provider
from library import identity, PRESETS


def wait_until(condition, timeout=15):
    end = time.monotonic()+timeout
    while not condition():
        assert time.monotonic()<end, 'Qt worker timeout'
        loop = QEventLoop()
        QTimer.singleShot(12, loop.quit)
        loop.exec()
    QApplication.processEvents()


def check():
    app = QApplication(['Prism catalog check','-platform','offscreen'])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        left, right = root/'left'/'nested', root/'right'
        left.mkdir(parents=True)
        right.mkdir()
        p = left/'A.jpg'
        q = right/'B.png'
        Image.new('RGB',(1200,850),'#804326').save(p)
        Image.new('RGB',(960,640),'#176090').save(q)
        studio = Studio(Provider(),folder=root)
        notices, calls = [], []
        studio.notice.connect(notices.append)
        try:
            studio.openTool('catalog')
            panel = studio.tools['catalog']
            assert panel.isVisible() and not panel.isModal()
            panel.import_paths([left.parent,right])
            wait_until(lambda:not panel.job)
            assert len(panel.model.rows)==2, panel.status.text()
            assert panel.model.index(0).data(Qt.DecorationRole).width()>0
            assert panel.grid.grab().width()>0
            a,b = sorted(panel.model.rows, key=lambda r:r['path'])
            with panel.catalog.db as db:
                db.execute('DELETE FROM previews')
                db.execute('DELETE FROM roots')
            panel.model.pixmaps.clear()
            assert panel.catalog.preview(a['file'])==b''
            assert not panel.catalog.cached()
            panel.rescan()
            wait_until(lambda:not panel.job)
            assert len(panel.catalog.cached())==2 and not panel.catalog.missing_previews()
            assert panel.catalog.preview(a['file'])[:2]==b'\xff\xd8'
            assert len(panel.model.rows)==2
            print('PASS rebuild missing previews for restored catalog without directory roots')
            panel.reload([a['id'],b['id']])
            assert studio.selected_paths==[str(p),str(q)],studio.selected_paths
            panel.grid.setFocus()
            QTest.keyClick(panel.grid,Qt.Key_4)
            QTest.keyClick(panel.grid,Qt.Key_P)
            QTest.keyClick(panel.grid,Qt.Key_7)
            assert all((r['stars'],r['flag'],r['label'])==(4,1,2) for r in panel.selected()) and len(panel.selected())==2
            panel.mark('tags','A, B')
            assert 'A, B' in panel.info.toPlainText()
            panel.stack(False)
            panel.show_group('stack')
            assert len(panel.model.rows)==2
            panel.reset()
            print('PASS recursive import, thumbnails, selection, flag/rating/color shortcuts, keywords, stacks')

            studio.store.write(a['asset'],PRESETS[1],[],[],4)
            pid = panel.catalog.copy(a,'alternate')
            panel.reload([pid,a['id']])
            copy = panel.selected()[0]
            assert studio.selected_paths==[str(p)]
            assert studio.selected_variants==[(str(p),copy['variant']),(str(p),'')]
            old = studio.openTool
            studio.openTool = calls.append
            panel.send('delivery')
            panel.send('compute')
            assert calls==['delivery','compute']
            studio.openTool=old
            panel.open_current()
            wait_until(lambda:not studio.s['busy'])
            assert studio.s['ready'] and studio.key==identity(p)+'::'+copy['variant'], notices
            studio.preset(2)
            wait_until(lambda:not studio.s['busy'])
            assert studio.store.read(a['asset'])[0]==PRESETS[1]
            studio.openTool('catalog')
            wait_until(lambda:not panel.job)
            panel.reload([pid,a['id']])
            panel.mark('stars',5)
            assert studio.s['rating']==5
            dlg = panel.compare()
            wait_until(lambda:all('6144' in x.text() for x in dlg.labels))
            dlg.scale(2)
            dlg.focus(.3,.7)
            # The two panes can differ by a layout pixel. The image point
            # under each viewport center (not the top-left offset) must match.
            for view in dlg.views:
                rect = view.target()
                assert rect.width()==2400 and rect.height()==1700, rect
                assert abs((view.width()/2-rect.x())/rect.width()-.3)<1e-6, rect
                assert abs((view.height()/2-rect.y())/rect.height()-.7)<1e-6, rect
            assert dlg.views[0].image!=dlg.views[1].image
            dlg.close()
            panel.sync_rows([a,copy],[0])
            wait_until(lambda:not studio.s['busy'])
            assert studio.values==PRESETS[1] and studio.s['rating']==5
            panel.undo_sync()
            wait_until(lambda:not studio.s['busy'])
            assert studio.values==PRESETS[2] and studio.s['rating']==5
            print('PASS variant dispatch, delivery/compute routing, live Studio refresh, rendered comparison, synchronized zoom, sync/undo')

            with panel.catalog.db as db:
                db.execute('INSERT INTO roots VALUES(?)',(str(right),))
            q.write_bytes(p.read_bytes())
            panel.refresh()
            wait_until(lambda:not panel.job)
            offline, = panel.catalog.query({'online':0})
            panel.reload([offline['id']])
            panel.open_current()
            assert panel.isVisible() and studio.key==copy['asset']
            dlg=panel.compare()
            assert not dlg.jobs and not dlg.views[0].image.isNull()
            dlg.close()
            panel.rescan()
            wait_until(lambda:not panel.job)
            similar = panel.catalog.query({'kind':'duplicates'})
            assert len(similar)==3
            panel.reload([r['id'] for r in similar])
            panel.analyze()
            wait_until(lambda:not panel.job)
            assert panel.analysis_total==2 and panel.order.currentIndex()==7, panel.status.text()
            assert len(panel.catalog.query({'suggest':'new'}))==1
            panel.suggest.setCurrentIndex(panel.suggest.findData('similar'))
            assert len(panel.model.rows)==3 and all(r['score'] is not None for r in panel.model.rows)
            panel.select_candidates()
            chosen, = panel.selected()
            assert chosen['candidate'] and not chosen['variant']
            assert 'YuNet' in panel.info.toPlainText()
            panel.show_group('similar')
            assert len(panel.model.rows)==3 and panel.grid.grab().width()>0
            print('PASS async YuNet scoring, selected subset, similarity filter, candidate selection')
            panel.import_paths([left.parent,right])
            panel.shutdown()
            assert panel.closed and not any(t.is_alive() for t in panel.worker._threads | panel.views._threads)
            app.processEvents()
            print('PASS revision/offline detection, offline preview, rescanning, pending worker shutdown')
        finally:
            studio.shutdown()
            app.processEvents()


if __name__=='__main__':
    check()
