"""Run directly to include the Qt offscreen morph check, or use unittest discover."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from dataclasses import FrozenInstanceError
from PIL import Image
from PySide6.QtCore import Signal, Property, Slot, QSettings
from settings import ExportOptions, ExportSettings
from media import save


class Stub(ExportSettings):
    changed = Signal()
    notice = Signal(str)

    def __init__(self, folder, stage=False):
        super().__init__()
        self.config = QSettings(str(folder/'prefs.ini'), QSettings.IniFormat)
        self.stage = stage
        self.s = dict(ready=True, exporting=False, cropping=False, silver=False, motion=True)
        self.initSettings()
        self.requests = []

    @Property('QVariantMap', notify=changed)
    def state(self): return self.s

    @Slot(str)
    def browse(self, kind): self.requests.append(kind)

    def sync(self): self.changed.emit()


class TestExport(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.b = Stub(self.root)

    def test_memory_and_snapshot(self):
        src = self.root/'photo.nef'
        self.assertEqual(self.b.exportPath(src, 'photo'), str(self.root/'photo-Prism'))
        self.assertTrue(self.b.exportFilters(True).startswith('TIFF'))
        for key,value in [('quality','78'),('longEdge','2048'),('compression','1'),('suffix','-作品')]:
            self.assertTrue(self.b.setExportPreference(key, value))
        old = self.b.exportOptions()
        self.assertEqual(old, ExportOptions(78,1,2048))
        with self.assertRaises(FrozenInstanceError): old.quality = 30
        self.b.setExportPreference('quality', '90')
        self.assertEqual(old.quality,78)
        folder = self.root/'我的照片'; folder.mkdir()
        self.b.rememberExport(folder/'image.JPEG')
        b = Stub(self.root)
        self.assertEqual(b.exportOptions(), ExportOptions(90,1,2048))
        self.assertTrue(b.exportFilters(True).startswith('JPEG'))
        self.assertEqual(b.exportPath(src, 'photo'), str(folder/'photo-作品'))
        b.setExportPreference('location','source')
        self.assertEqual(b.exportPath(src,'photo'), str(self.root/'photo-作品'))
        with patch('settings.QFileDialog.getExistingDirectory', return_value=str(folder)):
            b.chooseExportFolder()
        b.rememberExport(self.root/'another.png')
        self.assertEqual(Stub(self.root).exportPath(None,'board'), str(folder/'board-作品'))
        b.resetExportSettings()
        self.assertEqual(Stub(self.root).exportOptions(),ExportOptions())

    def test_guardrails(self):
        for key,v in [('suffix','/../../'),('suffix','bad.'),('quality','0'),('quality','101'),('compression','10'),('longEdge','63'),('format','xyz'),('folder','oops')]:
            self.assertFalse(self.b.setExportPreference(key,v))
        self.b.config.setValue('export/v1/quality','invalid')
        self.assertEqual(Stub(self.root).exportOptions().quality,95)
        self.assertNotIn('TIFF',Stub(self.root,True).exportFilters(True))

    def test_encoding(self):
        src = Image.effect_noise((640,320),64).convert('RGB')
        for ext in ('.jpg','.png'):
            a,b = self.root/('a'+ext),self.root/('b'+ext)
            save(src,a,ExportOptions(25,0,200));save(src,b,ExportOptions(97,9,200))
            self.assertEqual(src.size,(640,320))
            with Image.open(a) as x, Image.open(b) as y:
                self.assertEqual(x.size,(200,100))
                if ext=='.jpg': self.assertLess(a.stat().st_size,b.stat().st_size)
                else:
                    self.assertEqual(x.tobytes(),y.tobytes())
                    self.assertGreater(a.stat().st_size,b.stat().st_size)
        save(src,a,ExportOptions(longEdge=4096))
        with Image.open(a) as x: self.assertEqual(x.size,src.size)


def check_morph():
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtCore import Qt, QUrl, QPointF
    from PySide6.QtWidgets import QApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    source = b'''import QtQuick
Window {
    visible: true; width: 780; height: 540
    Chip { id: launch; objectName: 'launch'; x: 680; y: 10; width: 76; height: 30; onClicked: capsule.openFrom(launch) }
    MotionExport { id: capsule; anchors.fill: parent }
}'''
    for stage in [False,True]:
        with TemporaryDirectory() as tmp:
            b=Stub(Path(tmp),stage)
            errors=[]; engine=QQmlApplicationEngine()
            engine.warnings.connect(lambda l:errors.extend(m.toString() for m in l))
            engine.rootContext().setContextProperty('studio',b)
            engine.loadData(source,QUrl.fromLocalFile(str(Path(__file__).resolve().with_name('Demo.qml'))))
            assert engine.rootObjects(), errors
            w=engine.rootObjects()[0]
            def item(name): return w.findChild(QQuickItem,name)
            def click(name,ratio=.5):
                target=item(name)
                assert target.isVisible() and target.isEnabled(),name
                point=target.mapToScene(QPointF(target.width()*ratio,target.height()/2)).toPoint()
                QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point)
            try:
                QTest.qWait(120);click('launch');QTest.qWait(75)
                panel=item('exportPanel');card=item('exportCapsule')
                assert 76 < card.width() < 508 and 30 < card.height() < 452
                QTest.qWait(420)
                assert card.width()==508 and card.height()==452 and panel.property('opened')
                click('jpegQuality',.6);click('format_jpeg')
                assert 55 <= b.exportOptions().quality <= 65 and b.exportFilters().startswith('JPEG')
                assert item('exportNow').isVisible() != stage
                click('exportDone' if stage else 'exportNow');QTest.qWait(420)
                assert not panel.isVisible() and b.requests==([] if stage else ['save'])
                b.s.update(motion=False,silver=True);b.sync();click('launch')
                assert card.height()==452
                click('exportDone');assert not panel.isVisible()
                assert not errors,errors
            finally:
                w.close();engine.deleteLater();QTest.qWait(60)
    print('PASS capsule intermediate geometry, preferred format, quality, stage gating, motion off')


if __name__ == '__main__':
    if not unittest.main(exit=False).result.wasSuccessful(): raise SystemExit(1)
    check_morph()
