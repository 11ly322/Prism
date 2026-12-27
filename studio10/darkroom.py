"""Non-destructive film recipes and cancellable contact sheet generation."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Signal, Slot, QSaveFile, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog
from PIL import Image
import numpy as np
from film import DEFAULT_FILM, FILM_NAMES, apply_film
from library import valid_film
from rawengine import as_image


def film_image(im, settings, full):
    if not settings[0] or not settings[1]:return im
    rgb=np.asarray(im.convert('RGB'),dtype=np.uint16)*257
    result=as_image(apply_film(rgb,settings,full))
    if im.mode=='RGBA':result.putalpha(im.getchannel('A'))
    if im.info.get('icc_profile'):result.info['icc_profile']=im.info['icc_profile']
    return result


def qimage(im):
    buf=im.convert('RGBA').tobytes()
    return QImage(buf,im.width,im.height,im.width*4,QImage.Format_RGBA8888).copy()


def save_recipe(path,film):
    if not valid_film(film):raise ValueError('胶片参数超出范围')
    obj={'format':'prismfilm/2','stock':FILM_NAMES[film[0]-1] if film[0] else 'Off','values':film}
    data=json.dumps(obj,ensure_ascii=False,indent=2).encode()
    out=QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(data)!=len(data) or not out.commit():raise OSError(out.errorString())


def read_recipe(path):
    with open(path,'rb') as f:data=f.read(16385)
    if len(data)>16384:raise ValueError('配方太大')
    obj=json.loads(data)
    if not isinstance(obj,dict) or obj.get('format') not in ('prismfilm/1','prismfilm/2'):
        raise ValueError('不是有效的 Prism 胶片配方')
    vals=obj.get('values')
    if obj['format']=='prismfilm/1':
        if not isinstance(vals,list) or len(vals)!=7:raise ValueError('旧版配方无效')
        vals=tuple(vals)+tuple(DEFAULT_FILM[7:])
    if not valid_film(vals):raise ValueError('配方超出范围')
    return tuple(vals)


class ContactSheet(QObject):
    finished=Signal(int,object)
    def __init__(self,host):
        super().__init__(host)
        self.host=host; self.pool=ThreadPoolExecutor(max_workers=1)
        self.token=0;self.key=None;self.finished.connect(self.receive)

    def refresh(self,base,full,key):
        if not base or key==self.key:return
        self.key=key; self.token+=1
        self.pool.submit(self.compute,base,full,key[-1],self.token)

    def compute(self,base,full,settings,token):
        if token!=self.token:return
        try:
            imgs=[]
            for n in range(1,len(FILM_NAMES)+1):
                if token!=self.token:return
                imgs.append(qimage(film_image(base,(n,*settings),full)))
            self.finished.emit(token,imgs)
        except Exception as e:self.finished.emit(token,str(e))

    @Slot(int,object)
    def receive(self,token,images):
        if self.token!=token:return
        if isinstance(images,str):self.host.notice.emit(images);return
        self.host.provider.frames={f'sheet/{token}/{i}':img for i,img in enumerate(images)}
        self.host.s['samples']=['image://photo/'+key for key in self.host.provider.frames]
        self.host.sync()

    def stop(self):
        self.token+=1;self.key=None


from boards import BoardActions


class LabActions(BoardActions):
    @Slot(int,int)
    def filmSet(self,index,value):
        if self.stage or not self.s['ready'] or not 0<=index<len(DEFAULT_FILM):return
        self.pause(); self.hover=0
        vals=list(self.values);vals[65+index]=value
        if not valid_film(vals[65:77]):return
        if tuple(vals)==self.values:
            self.original=False;self.request();return
        self.commit(tuple(vals))

    @Slot(int)
    def filmHover(self,stock):
        if self.stage or not self.s['ready'] or self.s['playing'] or self.original or not 0<=stock<=len(FILM_NAMES) or stock==self.hover:return
        self.hover=stock;self.request()

    @Slot()
    def filmSheet(self):
        if self.stage or not self.s['ready']:return
        self.sheet_enabled=True
        self.decoder.want_sheet=True
        if self.s['playing']:self.pause()
        if self.original:self.original=False;self.sheet_base=None
        if self.sheet_base is None and not self.original:
            self.request()
        else:self.update_sheet()

    def update_sheet(self):
        if self.sheet_enabled and self.sheet_base is not None and not self.s['busy']:
            self.sheet.refresh(self.sheet_base,(self.s['width'],self.s['height']),
                (self.key,self.s['frame'],self.values[:65],self.values[77:],self.values[66:77]))

    @Slot(str)
    def filmFile(self,operation):
        if self.stage or not self.s['ready']:return
        self.pause();self.hover=0
        try:
            if operation=='save':
                name=QFileDialog.getSaveFileName(None,'保存胶片配方','Prism.prismfilm','Prism Film (*.prismfilm)')[0]
                if not name:return
                if not name.lower().endswith('.prismfilm'):raise ValueError('请使用 .prismfilm 扩展名')
                save_recipe(name,self.values[65:77]);self.notice.emit('已保存胶片配方')
            elif operation=='load':
                path=QFileDialog.getOpenFileName(None,'载入胶片配方','','Prism Film (*.prismfilm)')[0]
                if path:self.commit(self.values[:65]+read_recipe(path)+self.values[77:])
        except Exception as exc:self.notice.emit('配方操作失败：'+str(exc)[:90])
