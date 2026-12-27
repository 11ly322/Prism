"""Headed integration exercise, optionally passing paths to real camera files."""
import sys, tempfile, hashlib, json
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer,QEventLoop,QSize
from main import create,QApplication,QFileDialog
from test_dng import make_dng
from rawengine import thumbnail, ICC
import numpy as np
import tifffile

app=QApplication([])
errors=[]

def wait(done):
    if done():return
    loop=QEventLoop();timer=QTimer();timer.timeout.connect(lambda:loop.quit() if done() else None)
    timer.start(25);timeout=QTimer();timeout.setSingleShot(True);timeout.timeout.connect(loop.quit);timeout.start(90000)
    loop.exec();timer.stop();timeout.stop();assert done(),errors

def decoded():return not b.s['busy']

def run(src,stage):
    b.openPath(str(src));wait(decoded)
    assert b.s['ready'] and b.s['raw'] and b.s['count']==1 and not b.s['playing'],(src,errors)
    assert b.s['name']==src.name and b.s['whiteBalance'] and b.provider.image.width()>0
    key=b.urls[b.s['index']].split('rawthumb/')[1]
    assert not b.thumbs.requestImage(key,QSize(),QSize()).isNull()
    result={'file':src.name,'size':[b.s['width'],b.s['height']],'preview':[b.provider.image.width(),b.provider.image.height()],'capture':b.s['camera']}
    if not stage:
        b.change(0,-.25);wait(decoded)
        outfile=root/'developed.tif'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(outfile),'TIFF 16-bit sRGB (*.tif *.tiff)')):
            b.browse('save');wait(lambda:not b.s['exporting'])
        assert not errors,errors
        with tifffile.TiffFile(outfile) as t:
            page=t.pages[0]; assert page.bitspersample==16 and page.tags[34675].value==ICC
            assert page.shape==(b.s['height'],b.s['width'],3)
            data=page.asarray(out='memmap');assert data.dtype==np.uint16
            result['levels']=[int(np.count_nonzero(np.bincount(data[::3,::3,i].ravel()))) for i in range(3)]
            assert max(result['levels'])>256
            if src.suffix.lower()=='.dng':
                px=b.provider.image.pixelColor(75,141).getRgb()[:3]
                assert tuple((data[141,75].astype(int)+128)//257)==px
            del data
    print('Stage' if stage else 'Studio',result,flush=True)
    return result

with tempfile.TemporaryDirectory() as d:
    root=Path(d); dng=root/'渐变 test.dng';make_dng(dng)
    samples=[dng]+[Path(arg).resolve() for arg in sys.argv[1:]]
    report=[]
    for stage in (False,True):
        engine,b=create(stage,root);w=engine.rootObjects()[0];w.resize(1240,780)
        b.notice.connect(lambda text:errors.append(text) if not text.startswith('已导出') else None)
        engine.warnings.connect(lambda items:errors.extend(str(x) for x in items))
        try:
            for sample in samples:
                info=run(sample,stage)
                if not stage: report.append(info)
            assert not errors,errors
        finally:
            b.shutdown(); w.close(); del engine
    if len(report)>1:Path('raw-report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
