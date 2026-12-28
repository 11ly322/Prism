import sys, os, time
os.environ.setdefault('OMP_NUM_THREADS', '4')
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Signal, Slot, Property, QTimer, QUrl, QSize, QSettings
from PySide6.QtGui import QIcon, QImage
import json
from framing import bounds, region, retouch, meter
from batch import apply_batch, undo_batch
from extras import check_notes
from print_notes import export_annotated
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider
from PIL import Image
from rawengine import EXTENSIONS, is_prism_tiff, RawDocument, RawThumbs, as_image, save16, is_raw
from urllib.parse import quote
from media import Document, load_cube, save
from library import Library, identity, DEFAULT, describe, valid, PRESETS
from film import FILM_NAMES, apply_film
from darkroom import LabActions, ContactSheet, film_image, qimage
from tone import rgb_histogram
from extras import Looks, Samples, process, write_notes, read_notes
from grade import curve_table, DEFAULT_GRADE
from PySide6.QtCore import QStandardPaths
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
EXT = 'jpg jpeg jpe jfif png apng gif webp bmp tif tiff mpo ico avif'.split() + sorted(EXTENSIONS)


def export_snapshot(path, frame, recipe, destination, revision, options=None):
    if identity(Path(path)) != revision:
        raise ValueError('原片已改变，请重新打开后导出')
    out = Path(destination)
    with NamedTemporaryFile(dir=out.parent, suffix=out.suffix, delete=False) as handle:
        temp = Path(handle.name)
    try:
        decoder = Decoder()
        try: decoder.render(path, frame, recipe, str(temp), 0, options)
        finally:
            if decoder.doc: decoder.doc.close()
        os.replace(temp, out)
    finally:
        if temp.exists() and temp.parent == out.parent:
            temp.unlink()



class Provider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self.image = self.original = QImage()
        self.frames = {}

    def requestImage(self, key, size, requested):
        image = self.original if key.startswith("original/") else self.frames.get(key,self.image)
        size.setWidth(image.width()); size.setHeight(image.height())
        return image


class Decoder:
    # Only the single worker thread touches the lazy Pillow decoder.
    def __init__(self):
        self.doc = self.path = self.lut = self.cube = None
        self.cached = self.cache_key = self.origin_key = self.origin = None
        self.studio = self.want_sheet = False

    def render(self, path, frame, values, dest, limit, options=None):
        revision = identity(Path(path))
        settings=values[65:77]
        crop,strength,details=values[77:81],values[81],values[82:]
        values=values[:65]+DEFAULT[65:]
        if self.path != revision:
            new = RawDocument(path) if is_raw(path) or is_prism_tiff(path) else Document(path)
            if self.doc:
                self.doc.close()
            self.doc, self.path = new, revision
        doc = self.doc
        cube = values[3]
        lut_revision = identity(Path(cube)) if cube else None
        if self.cube != lut_revision:
            self.lut = load_cube(cube) if cube else None
            self.cube = lut_revision
        duration = doc.duration(frame) if doc.count > 1 else 0
        raw = isinstance(doc,RawDocument)
        box=bounds(doc.size,crop)
        l,t,r,b=box
        size=r-l,b-t
        view_key=(revision,frame,limit,box)
        cache_key=(view_key,values,lut_revision,strength,details)
        def develop(recipe,table):
            if raw:
                if size==doc.size:return doc.render(recipe,table,0 if dest else limit)
                if doc.is_tiff and recipe==DEFAULT and (dest or max(size)<=limit):
                    return region(doc.encoded,box)
                from floatpipe import render16
                return render16(region(doc.linear,box),recipe,table,0 if dest else limit)
            image=region(doc.frame(frame),box)
            if not dest and max(image.size)>limit:
                image.thumbnail((limit,limit),Image.Resampling.LANCZOS,reducing_gap=2)
            return process(image,recipe,table) if recipe!=DEFAULT else image
        if not dest and self.cache_key==cache_key:
            base=self.cached
        else:
            self.cached=self.cache_key=None
            base,self.faces=retouch(develop(values,self.lut),strength,details)
            if not dest and doc.count==1 and limit<=4096:
                self.cached,self.cache_key=base,cache_key
        if raw:
            result=apply_film(base,settings,size) if settings[0] else base
            if dest and Path(dest).suffix.lower() in ('.tif','.tiff'):
                save16(result,dest);return None
            im=as_image(result)
        else:im=film_image(base,settings,size)
        if dest:
            save(im,dest,options);return None
        sheet=None
        if self.studio:
            if self.origin_key!=view_key:
                original=base if values==DEFAULT and not strength else develop(DEFAULT,None)
                self.origin=qimage(as_image(original) if raw else original)
                self.origin_key=view_key
            if self.want_sheet:
                if raw:
                    from floatpipe import resize_linear
                    sheet=as_image(resize_linear(base,280))
                else:
                    sheet=base.copy();sheet.thumbnail((280,280))
        small = im.resize((128, 80)).convert('L').histogram()
        hist = [sum(small[i:i+4]) for i in range(0, 256, 4)]
        return qimage(im), size, doc.count, duration, hist, rgb_histogram(im), self.origin, sheet


class Studio(LabActions):
    changed = Signal()
    albumChanged = Signal()
    notice = Signal(str)
    result = Signal(object, object)
    exported = Signal(object, str)
    def __init__(self, provider, stage=False, folder=None):
        super().__init__()
        self.provider = provider
        self.stage = stage
        self.key = None
        self.outbox = ThreadPoolExecutor(max_workers=1)
        self.exported.connect(self.on_export)
        home = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation))/'Prism10'/'Studio'
        self.store = Library(None if stage else (folder or home))
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.decoder = Decoder()
        self.decoder.studio = not stage
        self.hover=0
        self.sheet=ContactSheet(self)
        self.sheet_base=None
        self.sheet_enabled=False
        self.result.connect(self.receive)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.advance)
        product = 'BigScreen10' if stage else 'Studio10'
        self.config = (QSettings(str(Path(folder)/(product+'.ini')),QSettings.IniFormat)
                       if folder else QSettings('PrismStudio', product))
        self.paths = []
        self.urls = []
        self.thumbs = RawThumbs()
        self.folder_serial = 0
        self.undo_stack = []
        self.redo_stack = []
        self.values = DEFAULT
        self.pending = self.task = None
        self.generation = 0
        self.limit = 3000
        self.original = False
        self.last_batch={}
        self.s = dict(cropping=False,faces=-1,canUndoBatch=False,filmNames=list(FILM_NAMES),silver=self.config.value('silver',False,type=bool),splitSource='',samples=['']*len(FILM_NAMES),raw=False, camera='', whiteBalance='', saved=self.store.available, rating=0, rgb=[[],[],[]], asset='', index=-1, frame=0, count=1, playing=False, ready=False, name='', info='',
                      serial=0, busy=False, exporting=False, hist=[], motion=self.config.value('motion', True, type=bool), speed=1., width=1, height=1)
        self.initSettings()
        self.sync()

    @Property('QVariantMap', notify=changed)
    def state(self): return self.s

    @Property('QStringList', notify=albumChanged)
    def album(self): return self.urls

    def sync(self):
        e,c,s,l,m,temp,tint,high,shad,white,black,vib = self.values[:12]
        self.s['grade'] = list(self.values[12:65])
        self.s['film'] = list(self.values[65:77])
        self.s.update(crop=list(self.values[77:81]),beauty=self.values[81],beautyDetails=list(self.values[82:]))
        chain = self.undo_stack + [self.values]
        labels = [describe(chain[i-1] if i else DEFAULT, item) for i,item in enumerate(chain)]
        self.s.update(temp=temp, tint=tint, highlights=high, shadows=shad, whites=white,
                      blacks=black, vibrance=vib, history=labels)
        self.s.update(ev=e, contrast=c, saturation=s, lut=Path(l).name if l else '', strength=m,
                      undo=bool(self.undo_stack), redo=bool(self.redo_stack), comparing=self.original)
        self.changed.emit()

    def persist(self):
        if self.stage: return
        self.s['saved'] = self.store.write(self.key, self.values, self.undo_stack, self.redo_stack, self.s['rating'])
        if not self.s['saved']: self.notice.emit('未写入磁盘，当前会话内保留调整')

    @Slot('QVariantList',result='QVariantList')
    def curve(self, points):
        if len(points)!=5: return list(range(256))
        return list(curve_table(tuple(map(int,points))))

    @Slot()
    def beginCrop(self):
        if self.stage or not self.s['ready']:return
        self.pause();self.hover=0;self.original=False
        self.s['cropping']=True;self.request()

    @Slot()
    def cancelCrop(self):
        if self.s['cropping']:
            self.s['cropping']=False;self.request()

    @Slot(float,float,float,float)
    def setCrop(self,x,y,w,h):
        if self.stage or not self.s['ready']:return
        row=self.values[:77]+(x,y,w,h)+self.values[81:]
        if not valid(row):return self.notice.emit('裁切范围无效')
        self.pause();self.s['cropping']=False
        if row==self.values:self.request()
        else:self.commit(row)

    @Slot(int)
    def setBeauty(self,amount):
        if self.stage or not self.s['ready']:return
        self.pause();self.commit(self.values[:81]+(amount,)+self.values[82:])

    @Slot(int,int)
    def setBeautyDetail(self,index,value):
        if not 0<=index<6:return
        details=list(self.values[82:]);details[index]=value
        self.beautyPreset(details)

    @Slot('QVariantList')
    def beautyPreset(self,details):
        if self.stage or not self.s['ready'] or len(details)!=6:return
        if not all(type(n) in (int,float) and 0<=n<=100 for n in details):return
        self.pause();self.commit(self.values[:82]+tuple(map(round,details)))

    @Slot()
    def autoExposure(self):
        if self.stage or not self.s['ready'] or self.s['cropping']:return
        if self.s['busy']:return self.notice.emit('请在预览更新后测光')
        import numpy as np
        from PySide6.QtCore import Qt
        self.pause()
        sample=self.provider.original.scaled(384,384,Qt.KeepAspectRatio,Qt.SmoothTransformation).convertToFormat(QImage.Format_RGBA8888)
        if sample.isNull():return
        ev=meter(np.frombuffer(sample.constBits(),np.uint8).reshape(sample.height(),sample.width(),4))
        self.original=False;self.hover=0
        if self.values[0]==ev:self.request()
        else:self.commit((ev,)+self.values[1:])
        self.notice.emit(f'自动曝光  {ev:+.2f} EV')

    @Slot(int,float)
    def setGrade(self,index,value):
        if not self.s['ready'] or not 0<=index<53:return
        self.pause(); row=list(self.values);row[index+12]=round(value)
        self.commit(tuple(row))

    @Slot(int,float,float)
    def setWheel(self,zone,hue,saturation):
        if not self.s['ready'] or not 0<=zone<3:return
        self.pause(); row=list(self.values);start=56+zone*3
        row[start:start+2]=[round(hue)%360,max(0,min(100,round(saturation)))]
        self.commit(tuple(row))

    @Slot(str)
    def resetGrade(self,group):
        groups={'curve':(12,32),'hsl':(32,56),'wheels':(56,65)}
        if not self.s['ready'] or group not in groups:return
        self.pause(); a,b=groups[group];self.commit(self.values[:a]+DEFAULT[a:b]+self.values[b:])

    @Slot(str)
    def saveNotes(self, strokes):
        if not self.stage or not self.s['ready']:return
        self.pause()
        name=Path(self.s['asset']).stem+'-%04d.prism.json' % (self.s['frame']+1)
        path=QFileDialog.getSaveFileName(None,'保存当前帧标注',name,'Prism 标注 (*.prism.json)')[0]
        if not path:return
        try:
            if not path.lower().endswith('.json'):raise ValueError('请使用 .prism.json 扩展名')
            write_notes(path,self.s,strokes);self.notice.emit('标注已保存')
        except Exception as exc:self.notice.emit('无法保存：'+str(exc)[:90])

    @Slot(result=str)
    def loadNotes(self):
        if not self.stage or not self.s['ready']:return ''
        self.pause()
        path=QFileDialog.getOpenFileName(None,'载入当前帧标注','','Prism 标注 (*.json)')[0]
        if not path:return ''
        try:return read_notes(path,self.s)
        except Exception as exc:
            self.notice.emit('无法载入：'+str(exc)[:90]);return ''

    @Slot(int)
    def rate(self, stars):
        if self.s['ready'] and 0 <= stars <= 5 and not self.stage:
            self.s['rating'] = stars; self.persist(); self.sync()

    @Slot(int)
    def preset(self, index):
        if self.s['ready'] and 0 <= index < len(PRESETS):
            self.pause(); self.commit(PRESETS[index][:77]+self.values[77:])

    @Slot(int)
    def restore(self, index):
        if self.s['ready'] and 0 <= index < len(self.undo_stack):
            self.pause(); self.commit(self.undo_stack[index])

    @Slot()
    def batchFilm(self):
        if self.stage or not self.s['ready']:return
        self.pause()
        if not self.values[65]:return self.notice.emit('请先选择一款胶片')
        film=self.values[65:77]
        files=QFileDialog.getOpenFileNames(None,'选择要套用胶片的照片',str(Path(self.s['asset']).parent),
            '图片 ('+' '.join('*.'+x for x in EXT)+')')[0]
        if not files:return
        try:
            keys={identity(Path(f)) for f in files if Path(f).suffix.lower()[1:] in EXT}
            keys.discard(self.key)
            if not keys:return self.notice.emit('请选择当前原片以外的照片')
            msg=f'将 {FILM_NAMES[film[0]-1]} 应用到 {len(keys)} 张照片？\n仅更新本地胶片参数，保留各自显影、评级和原文件。上次批次撤销记录将被替换。'
            if QMessageBox.question(None,'批量套用胶片',msg,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            changes=apply_batch(self.store,keys,film)
            if changes:self.last_batch=changes
            self.s['canUndoBatch']=bool(self.last_batch);self.sync()
            self.notice.emit(f'已更新 {len(changes)} 张，跳过相同设置 {len(keys)-len(changes)} 张')
        except Exception as exc:self.notice.emit('批量套用失败：'+str(exc)[:90])

    @Slot()
    def undoBatch(self):
        if self.stage or not self.last_batch:return
        try:
            restored=undo_batch(self.store,self.last_batch)
            skipped=len(self.last_batch)-len(restored)
            self.last_batch={};self.s['canUndoBatch']=False
            if self.key in restored:self.go(self.s['index'])
            else:self.sync()
            self.notice.emit(f'已撤销 {len(restored)} 张，保留后续改动 {skipped} 张')
        except Exception as exc:self.notice.emit('撤销失败：'+str(exc)[:90])

    @Slot(str,float)
    def exportNotes(self,text,view_width):
        if not self.stage or not self.s['ready'] or self.s['exporting']:return
        self.pause()
        try:
            notes=check_notes(json.loads(text))
            if not notes:return self.notice.emit('当前帧还没有标注')
            src=Path(self.s['asset']);frame=self.s['frame'];key=self.key
            name=src.stem+f'-标注-{frame+1:04d}'
            path,fmt=QFileDialog.getSaveFileName(None,'导出带标注图片',self.exportPath(src,name),self.exportFilters())
            if not path:return
            out=Path(path)
            if not out.suffix:
                out=Path(path+('.jpg' if fmt.startswith('JPEG') else '.png'))
                if out.exists():return self.notice.emit('同名文件已存在，请重新命名')
            if out.exists() and src.samefile(out):return self.notice.emit('不能覆盖当前原片')
            if out.suffix.lower() not in ('.png','.jpg','.jpeg'):return self.notice.emit('请选择 PNG 或 JPEG')
            self.s['exporting']=True;self.sync()
            task=self.outbox.submit(export_annotated,str(src),frame,notes,view_width,str(out),key,self.exportOptions())
            task.add_done_callback(lambda future:self.exported.emit(future,str(out)))
        except Exception as exc:
            self.s['exporting']=False;self.sync();self.notice.emit('标注导出失败：'+str(exc)[:90])

    @Slot(object,str)
    def on_export(self, future, path):
        self.s['exporting'] = False
        try:
            future.result()
            self.rememberExport(path)
            self.notice.emit('已导出   ·   '+Path(path).name)
        except Exception as exc: self.notice.emit('导出失败：'+str(exc)[:100])
        self.sync()

    @Slot(str)
    def browse(self, kind):
        if kind == 'save' and self.s['cropping']:return self.notice.emit('请先确认或取消裁切')
        if kind == 'save' and self.s['exporting']: return
        self.pause()
        if kind == 'manager':
            if not self.stage and self.s['ready']: self.looks.open()
            return
        if kind == 'folder':
            path = QFileDialog.getExistingDirectory(None, '选择照片文件夹')
        elif kind == 'lut':
            path = QFileDialog.getOpenFileName(None, '载入 3D LUT', '', '3D LUT (*.cube)')[0]
            if path:
                try: load_cube(path)
                except Exception as exc:
                    self.notice.emit('LUT 无法读取：'+str(exc)[:80]); return
                self.commit((*self.values[:3], path, *self.values[4:]))
            return
        elif kind == 'save':
            if not self.s['ready']: return
            src = self.paths[self.s['index']]
            name = src.stem + ('-%04d' % (self.s['frame']+1) if self.s['count']>1 else '')
            filters = self.exportFilters(self.s['raw'])
            path, fmt = QFileDialog.getSaveFileName(None, '导出当前画面', self.exportPath(src,name,self.s['raw']), filters)
            if path:
                out = Path(path)
                allowed = ('.png','.jpg','.jpeg') + (('.tif','.tiff') if self.s['raw'] else ())
                if out.suffix.lower() not in allowed:
                    out = Path(path + ('.tif' if fmt.startswith('TIFF') else '.jpg' if fmt.startswith('JPEG') else '.png'))
                    if out.exists(): return self.notice.emit('文件已存在，请指定完整文件名')
                if out.exists() and out.samefile(src): return self.notice.emit('请选择其他文件名，保留原片')
                self.s['exporting'] = True
                self.sync()
                job = self.outbox.submit(export_snapshot, str(src), self.s['frame'], self.values, str(out), self.key, self.exportOptions())
                job.add_done_callback(lambda future: self.exported.emit(future, str(out)))
            return
        else:
            path = QFileDialog.getOpenFileName(None, '打开照片', '', '所有图片 ('+' '.join('*.'+x for x in EXT)+');;相机 RAW ('+' '.join('*.'+x for x in sorted(EXTENSIONS))+')')[0]
        if path: self.openPath(path)

    @Slot(QUrl)
    def drop(self, url):
        if url.isLocalFile(): self.openPath(url.toLocalFile())

    @Slot(str)
    def openPath(self, path):
        try:
            p = Path(path).absolute()
            folder = p if p.is_dir() else p.parent
            paths = sorted((f for f in folder.iterdir() if f.suffix.lower()[1:] in EXT and f.is_file()), key=lambda f:f.name.casefold())
            if not paths or (p != folder and p not in paths): return self.notice.emit('请选择可读取的图片或照片文件夹')
            self.paths = paths
            self.folder_serial += 1
            urls, registry = [], {}
            for i,f in enumerate(paths):
                if is_raw(f):
                    key=f'{self.folder_serial}-{i}'
                    registry[key]=f
                    urls.append('image://rawthumb/'+key+'/'+quote(f.name))
                else: urls.append(QUrl.fromLocalFile(str(f)).toString())
            self.thumbs.files=registry
            self.urls=urls
            self.albumChanged.emit()
            self.go(paths.index(p) if p != folder else 0)
        except OSError as exc: self.notice.emit(str(exc))

    @Slot(int)
    def go(self, index):
        if not self.paths: return
        index %= len(self.paths)
        self.timer.stop()
        self.original = False
        self.hover=0; self.sheet.stop(); self.sheet_base=None; self.sheet_enabled=False; self.decoder.want_sheet=False
        self.s.update(cropping=False,faces=-1,samples=['']*len(FILM_NAMES),splitSource='')
        self.limit = 4096 if self.stage else 3000
        path = self.paths[index]
        try: self.key = identity(path)
        except OSError: self.key = None
        self.values, self.undo_stack, self.redo_stack, stars, saved = self.store.read(self.key)
        if self.values[3] and not Path(self.values[3]).is_file():
            self.original = True
            self.notice.emit('找不到 LUT，暂时显示原片，请重新载入或移除 LUT')
        self.s.update(raw=is_raw(path),camera='',whiteBalance='',asset=str(path),rating=stars,saved=saved,rgb=[[],[],[]])
        self.s.update(index=index, name=self.paths[index].name, ready=False, playing=False, frame=0, count=1, info='', hist=[])
        self.request()

    def request(self, dest=''):
        self.timer.stop()
        self.generation += 1
        recipe=self.values if not self.original else DEFAULT[:77]+self.values[77:81]+DEFAULT[81:]
        if self.s['cropping']:recipe=recipe[:77]+DEFAULT[77:81]+recipe[81:]
        if self.hover:recipe=recipe[:65]+(self.hover,)+recipe[66:]
        args = (self.generation, str(self.paths[self.s['index']]), self.s['frame'], recipe, dest, self.limit)
        self.s['busy'] = True
        self.sync()
        if self.task:
            self.pending = args
        else: self.launch(args)

    def launch(self, args):
        self.task = self.worker.submit(self.decoder.render, *args[1:])
        self.task.add_done_callback(lambda future:self.result.emit(args, future))

    @Slot(object, object)
    def receive(self, args, future):
        self.task = None
        if self.pending:
            new, self.pending = self.pending, None
            self.launch(new)
            return
        self.s['busy'] = False
        try:
            data = future.result()
            if args[4]:
                self.notice.emit('已导出   ·   '+Path(args[4]).name)
            else:
                img, (w,h), count, duration, hist, rgb, original, base = data
                if original is not None:
                    self.provider.original=original
                    self.s['splitSource']=f"image://photo/original/{args[0]}"
                    if not self.original:self.sheet_base=base
                first = not self.s['ready']
                self.provider.image = img
                raw = isinstance(self.decoder.doc,RawDocument)
                tag = ('  ·  TIFF 16' if self.decoder.doc.is_tiff else '  ·  RAW 16') if raw else ''
                self.s.update(raw=raw, camera=getattr(self.decoder.doc,'details',''),whiteBalance=getattr(self.decoder.doc,'wb',''))
                self.s.update(faces=self.decoder.faces,width=w, height=h, serial=self.s['serial']+1, hist=hist, rgb=rgb, count=count, ready=True,
                              info=f'{w} × {h}    ·    {Path(args[1]).suffix[1:].upper()}{tag}')
                if first: self.s['playing'] = count > 1
                if self.s['playing']: self.timer.start(max(16, round(duration/self.s['speed'])))
        except Exception as exc:
            self.s['playing'] = False
            self.notice.emit('处理失败：'+str(exc)[:100])
        self.sync()
        if not self.original:self.update_sheet()

    def advance(self):
        if self.s['playing']:
            self.s['frame'] = (self.s['frame']+1)%self.s['count']
            self.request()

    def pause(self):
        self.timer.stop(); self.s['playing'] = False; self.sync()

    @Slot()
    def play(self):
        if self.s['count'] < 2: return
        if self.s['playing']: self.pause()
        else:
            self.hover=0
            self.sheet_enabled=False;self.decoder.want_sheet=False
            self.s['playing'] = True
            self.request()

    @Slot(int)
    def seek(self, frame):
        if self.s['count'] < 2: return
        self.pause()
        self.s['frame'] = max(0,min(frame,self.s['count']-1))
        self.request()

    @Slot(str)
    def action(self, kind):
        if kind == 'theme':
            self.s['silver']=not self.s['silver'];self.config.setValue('silver',self.s['silver']);self.sync();return
        if kind == 'motion':
            self.s['motion'] = not self.s['motion']
            self.config.setValue('motion', self.s['motion']); self.sync(); return
        if not self.s['ready']: return
        if kind == 'speed':
            v=self.s['speed']; self.s['speed'] = {1.:2.,2.:0.5,0.5:1.}[v]; self.sync(); return
        if kind == 'full':
            if self.limit != max(self.s['width'],self.s['height']):
                self.limit = max(self.s['width'],self.s['height']); self.request()
            return
        self.hover=0
        self.pause()
        if kind == 'reset': return self.commit(DEFAULT)
        if kind == 'clear': return self.commit((*self.values[:3], '', 100., *self.values[5:]))
        if kind == 'compare': self.original = not self.original
        elif kind in ('undo','redo'):
            a,b = (self.undo_stack,self.redo_stack) if kind=='undo' else (self.redo_stack,self.undo_stack)
            if not a: return
            b.append(self.values); self.values=a.pop(); self.original=False; self.persist()
        self.request()

    def commit(self, values):
        if self.stage or not valid(values) or values == self.values: return
        self.undo_stack = (self.undo_stack+[self.values])[-60:]
        self.redo_stack.clear(); self.original=False
        self.hover=0;self.values=values; self.persist(); self.request()

    @Slot(int,float)
    def change(self, index, value):
        if self.s['ready']:
            self.pause()
            args=list(self.values); args[index]=value; self.commit(tuple(args))


    def shutdown(self):
        self.timer.stop()
        if hasattr(self, 'looks'):
            self.looks.stop(); self.looks.queue.shutdown()
        self.sheet.stop();self.sheet.pool.shutdown()
        self.worker.shutdown()
        self.outbox.shutdown()
        if self.decoder.doc: self.decoder.doc.close()
        self.store.close()


def create(stage=False, folder=None):
    engine = QQmlApplicationEngine()
    provider = Provider()
    engine.addImageProvider('photo', provider)
    studio = Studio(provider, stage, folder)
    engine.addImageProvider('rawthumb', studio.thumbs)
    engine.rootContext().setContextProperty('studio', studio)
    if not stage:
        provider2=Samples();engine.addImageProvider('samples',provider2)
        studio.looks=Looks(studio,provider2)
        engine.rootContext().setContextProperty('looks',studio.looks)
    engine.load(QUrl.fromLocalFile(str(ROOT/('BigScreen.qml' if stage else 'Main.qml'))))
    if not engine.rootObjects():
        studio.shutdown()
        raise RuntimeError('QML startup failed')
    return engine, studio


def run(stage=False):
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ROOT/'Prism.ico')))
    engine, studio = create(stage)
    files = [x for x in sys.argv[1:] if x != '--bigscreen']
    if files: studio.openPath(files[0])
    code = app.exec()
    studio.shutdown()
    del engine
    sys.exit(code)


if __name__ == '__main__':
    run('--bigscreen' in sys.argv)
