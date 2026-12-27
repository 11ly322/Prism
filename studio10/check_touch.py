"""Exercise actual Qt Quick touch delivery, not direct JS calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from PySide6.QtCore import QObject, QPoint, QSettings
from PySide6.QtTest import QTest
from main import QApplication, create

app = QApplication([])
with TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for name in ('a.png', 'b.png'):
        Image.new('RGB', (640, 400), '#303235').save(folder / name)
    engine, bridge = create(True, folder)
    bridge.config = QSettings(str(folder / 'test.ini'), QSettings.IniFormat)
    errors = []
    engine.warnings.connect(lambda items: errors.extend(map(str, items)))
    w = engine.rootObjects()[0]
    stage = w.findChild(QObject, 'stage')
    get = stage.property
    device = QTest.createTouchDevice()
    seq = QTest.touchEvent(w, device, False)

    def event(*steps):
        for action, i, x, y in steps:
            getattr(seq, action)(i, QPoint(x, y), w)
        seq.commit()
        QTest.qWait(30)
        assert not errors, errors

    def check(z, x, y):
        actual = tuple(get(k) for k in ('zoom', 'dx', 'dy'))
        assert all(abs(a-b) < .1 for a, b in zip(actual, (z, x, y))), actual

    def ready(index):
        for _ in range(200):
            QTest.qWait(25)
            if bridge.s['ready'] and not bridge.s['busy'] and bridge.s['index'] == index:
                return
        raise AssertionError((bridge.s['index'], errors))

    try:
        w.resize(1280, 800)
        bridge.openPath(str(folder / 'a.png'))
        ready(0)
        w.chooseTool('pen')
        event(('press', 0, 480, 320))
        event(('move', 0, 500, 320))
        assert get('draft') is not None
        seq.stationary(0)
        event(('press', 1, 700, 320))
        assert get('draft') is None
        event(('move', 0, 440, 360), ('move', 1, 840, 360))
        check(2, 80, 120)
        event(('move', 0, 470, 380), ('move', 1, 870, 380))
        check(2, 110, 140)
        seq.stationary(1)
        event(('release', 0, 470, 380))
        event(('move', 1, 590, 350))
        event(('release', 1, 590, 350))
        check(2, 110, 140)
        assert not get('interacting') and not get('strokeCount')
        event(('press', 0, 490, 320))
        event(('move', 0, 560, 320))
        event(('release', 0, 580, 320))
        assert get('strokeCount') == 1, get('strokeCount')
        # A fresh parallel drag must work without first crossing a scale threshold.
        w.chooseTool('eraser')
        event(('press', 0, 490, 320))
        seq.stationary(0)
        event(('press', 1, 690, 320))
        event(('move', 0, 450, 290), ('move', 1, 650, 290))
        check(2, 70, 110)
        event(('release', 0, 450, 290), ('release', 1, 650, 290))
        assert get('strokeCount') == 1 and not get('interacting')
        original = w.property('silver')
        bridge.action('theme')
        QTest.qWait(200)
        assert w.property('silver') != original and not w.grabWindow().isNull()
        bridge.action('theme')
        stage.fit()
        w.chooseTool('pan')
        event(('press', 0, 800, 360))
        event(('move', 0, 500, 360))
        seq.stationary(0)
        event(('press', 1, 700, 360))
        seq.stationary(0)
        event(('release', 1, 700, 360))
        event(('release', 0, 500, 360))
        assert bridge.s['index'] == 0
        event(('press', 0, 800, 360))
        event(('move', 0, 500, 360))
        event(('release', 0, 500, 360))
        ready(1)
        assert not errors, errors
        print('PASS Qt touch: cancel pen, anchored zoom + translation, parallel pan, lift guard, pen, cancel swipe, swipe')
    finally:
        bridge.shutdown()
        w.close()
        del engine
