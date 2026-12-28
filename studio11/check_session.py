"""Exercise the real bridge across repeated metering, crop, undo and reopen."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from PySide6.QtCore import QEventLoop,QTimer
from main import QApplication, create
import sys

app=QApplication([])
with TemporaryDirectory() as tmp:
    root=Path(tmp);p=root/'scene.png'
    image=Image.new('RGB',(800,400),'#eee');image.paste('#333',(0,0,400,400));image.save(p)
    engine,b=create(False,root);w=engine.rootObjects()[0]
    messages=[];b.notice.connect(messages.append)
    def settle():
        loop=QEventLoop();timer=QTimer();timer.timeout.connect(lambda:loop.quit() if not b.s['busy'] else None)
        timer.start(20);timeout=QTimer(singleShot=True);timeout.timeout.connect(loop.quit);timeout.start(20000)
        loop.exec();timer.stop();timeout.stop();assert not b.s['busy'] and b.s['ready'],messages
    try:
        b.openPath(str(p));settle();b.setCrop(0,0,.5,1);settle()
        b.autoExposure();settle();ev=b.s['ev'];assert ev>0
        b.autoExposure();settle();assert ev==b.s['ev'] and len(b.undo_stack)==2
        b.action('undo');settle();assert b.s['ev']==0 and b.s['width']==400
        b.action('redo');settle();b.beginCrop();settle();assert b.s['width']==800
        b.cancelCrop();settle();assert b.s['width']==400
        b.setCrop(.5,0,.5,1);settle();b.autoExposure();settle();assert b.s['ev']<0
        b.openPath(str(p));settle();assert b.s['ev']<0 and b.s['crop'][0]==.5
        print('PASS crop-aware EV, repeat, undo/redo, cancel and reopen')
        if len(sys.argv)>1:
            b.openPath(str(Path(sys.argv[1]).resolve()));settle();b.setBeauty(45);settle()
            assert b.s['faces']>0 and b.provider.image!=b.provider.original,messages
            print('PASS detected faces',b.s['faces'])
    finally:
        b.shutdown();w.close();del engine
