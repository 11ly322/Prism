"""Portable stage notes and a cancellable, current-frame LUT contact sheet."""
import json, re
from pathlib import Path
from threading import Event
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Slot, Signal, Property, QSaveFile, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog
from PySide6.QtQuick import QQuickImageProvider
from rawengine import is_raw, is_prism_tiff, RawDocument, as_image
from media import Document, load_cube, adjust
from tone import develop
from grade import apply_grade

MAX_BYTES = 16*1024*1024


def check_notes(notes):
    if not isinstance(notes, list) or len(notes)>5000: raise ValueError('笔迹列表无效')
    length = 0
    for item in notes:
        if not isinstance(item,dict): raise ValueError('无效笔迹')
        kind = item.get('tool','pen')
        points = item.get('points')
        if kind not in ('pen','highlighter','arrow','rect','line','ellipse') or not isinstance(points,list) or not points:
            raise ValueError('工具或采样点不正确')
        if kind in ('arrow','rect','line','ellipse') and len(points)!=2: raise ValueError('形状需两个端点')
        length += len(points)
        if length>200000 or not 1 <= item.get('width',4) <= 64 or not re.fullmatch('#[0-9a-fA-F]{6}',item.get('color','')):
            raise ValueError('笔迹数量、粗细或颜色不正确')
        for pt in points:
            if not isinstance(pt,dict) or not all(0<=pt.get(k,-1)<=1 for k in ('x','y')): raise ValueError('无效坐标')
    return notes


def note_meta(state):
    return {k:state[k] for k in ('name','width','height','frame')}


def write_notes(path, state, text):
    body = dict(format='prism.notes.1',photo=note_meta(state),strokes=check_notes(json.loads(text)))
    data = json.dumps(body,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if len(data)>MAX_BYTES: raise ValueError('文件超过 16 MiB')
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(data)!=len(data) or not out.commit():
        raise OSError(out.errorString())


def read_notes(path,state):
    with open(path,'rb') as stream: data=stream.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES: raise ValueError('文件超过 16 MiB')
    doc=json.loads(data)
    if not isinstance(doc,dict) or doc.get('format')!='prism.notes.1' or doc.get('photo')!=note_meta(state):
        raise ValueError('请选择与当前文件名、尺寸及帧号匹配的标注')
    return json.dumps(check_notes(doc['strokes']),allow_nan=False)


def process(image, values, lut):
    # Keep the legacy tone pass, grade between tone and the creative LUT.
    result=apply_grade(develop(image,values[:12],None), values[12:65])
    if lut is not None: result=adjust(result,0,0,0,lut,values[4])
    return result


class Samples(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self.cache={}

    def requestImage(self,key,size,requested):
        image=self.cache.get(key,QImage())
        size.setWidth(image.width());size.setHeight(image.height())
        return image


class Looks(QObject):
    opened=Signal()
    shown=Signal()
    changed=Signal()
    sample=Signal(int,int,object)

    def __init__(self, studio, provider):
        super().__init__(studio)
        self.studio=studio
        self.provider=provider
        self.queue=ThreadPoolExecutor(max_workers=1)
        self.cancel=Event()
        self.serial=0
        self.rows=[]
        self.paths=['']
        self._open=False
        self.sample.connect(self.accept)

    @Property(bool,notify=shown)
    def isOpen(self): return self._open

    @Property('QVariantList',notify=changed)
    def items(self):return self.rows

    @Property(str,notify=changed)
    def status(self):
        done=sum(bool(r['src']) or r['bad'] for r in self.rows)
        return f'当前帧  /  强度 {self.studio.values[4]:.0f}%       {done} / {len(self.rows)}    ·    最多 48 个 LUT'

    def open(self):
        owner=self.studio
        self.paths=['']
        self.include([owner.values[3]]+owner.config.value('looks',[],type=list))
        self._open=True
        self.shown.emit()
        self.opened.emit()

    def include(self, paths):
        for path in paths:
            if path and path not in self.paths and len(self.paths)<49:
                self.paths.append(path)
        self.refresh()

    @Slot(bool)
    def add(self, folder):
        if folder:
            path=QFileDialog.getExistingDirectory(None,'选择 LUT 目录')
            if not path:return
            try: paths=[str(p) for p in sorted(Path(path).iterdir()) if p.is_file() and p.suffix.lower()=='.cube']
            except OSError as exc: self.studio.notice.emit(str(exc));return
        else: paths=QFileDialog.getOpenFileNames(None,'添加 LUT','','3D LUT (*.cube)')[0]
        self.include(paths)
        self.studio.config.setValue('looks',self.paths[1:])

    @Slot(int)
    def remove(self,index):
        if 0<index<len(self.paths):
            self.paths.pop(index); self.studio.config.setValue('looks',self.paths[1:]);self.refresh()

    @Slot(int)
    def select(self,index):
        if not 0<=index<len(self.rows) or not self.rows[index]['src']:return
        host=self.studio
        values=list(host.values); values[3]=self.paths[index]
        if host.original:host.action('compare')
        host.commit(tuple(values))

    @Slot()
    @Slot()
    def close(self):
        if self._open:
            self._open=False; self.shown.emit()
        self.stop()

    def stop(self):
        self.serial+=1
        self.cancel.set()
        self.rows=[];self.provider.cache.clear()
        self.changed.emit()

    def refresh(self):
        self.stop(); self.cancel=Event()
        host=self.studio
        self.rows=[dict(name=Path(p).stem if p else '无 LUT',src='',bad=False,active=p==host.values[3]) for p in self.paths]
        self.changed.emit()
        self.queue.submit(self.compute,self.serial,self.cancel,host.s['asset'],host.s['frame'],host.values,tuple(self.paths))

    def compute(self,serial,cancel,path,frame,values,paths):
        if cancel.is_set():return
        try:
            raw=is_raw(path) or is_prism_tiff(path)
            doc=RawDocument(path) if raw else Document(path)
            from framing import region,bounds,retouch
            box=bounds(doc.size,values[77:81])
            full=box[2]-box[0],box[3]-box[1]
            try:
                if raw:
                    from floatpipe import resize_linear
                    source=resize_linear(region(doc.linear,box),360)
                else:
                    base=region(doc.frame(frame),box)
                    base.thumbnail((360,240));base=process(base,values,None)
            finally:doc.close()
        except Exception:
            for i in range(len(paths)):self.sample.emit(serial,i,None)
            return
        for i,p in enumerate(paths):
            if cancel.is_set():return
            try:
                if raw:
                    from floatpipe import render16
                    im=as_image(render16(source,values,load_cube(p) if p else None))
                else: im=adjust(base,0,0,0,load_cube(p),values[4]) if p else base
                import workspace11 as workspace, json
                pro=json.loads(values[88]);im=workspace.apply_develop(im,pro,raw)
                im,_=retouch(im,values[81],values[82:88])
                im=workspace.apply_negative(workspace.apply_local(im,pro),pro)
                if values[65]:
                    from darkroom import film_image
                    im=film_image(im,values[65:77],full)
                buf=im.convert('RGBA').tobytes()
                img=QImage(buf, im.width, im.height, im.width*4, QImage.Format_RGBA8888).copy()
            except Exception: img=None
            self.sample.emit(serial,i,img)

    @Slot(int,int,object)
    def accept(self,serial,index,img):
        if serial!=self.serial:return
        key=f'{serial}/{index}'
        if img is None:self.rows[index]['bad']=True
        else:
            self.provider.cache[key]=img
            self.rows[index]['src']='image://samples/'+key
        self.changed.emit()
