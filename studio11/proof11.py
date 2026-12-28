"""Local two-screen proofing. BigScreen never writes directly to Studio recipes."""
import os,sqlite3,uuid,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import Qt,Signal,QTimer
from PySide6.QtGui import QShortcut,QKeySequence,QImage
from PySide6.QtWidgets import (QApplication,QDialog,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,
    QComboBox,QFileDialog,QMessageBox,QCheckBox,QLineEdit)
from catalog11 import ZoomView,render_view
from library import identity,DEFAULT


class Picks:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=2)
        self.db.execute('CREATE TABLE IF NOT EXISTS picks(asset TEXT PRIMARY KEY,path TEXT NOT NULL,stars INTEGER,flag INTEGER,note TEXT,stamp INTEGER)')
    def get(self,k):return self.db.execute('SELECT stars,flag,note FROM picks WHERE asset=?',(k,)).fetchone() or (0,0,'')
    def set(self,k,path,stars,flag,note):
        if not k or stars not in range(6) or flag not in (-1,0,1):raise ValueError('无效的选片记录')
        with self.db:self.db.execute('INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?)',(k,str(path),stars,flag,str(note)[:512],time.time_ns()))
    def selected(self,paths):
        allowed={os.path.normcase(str(Path(p).absolute())) for p in paths}
        for key,path,stars,flag,note in self.db.execute('SELECT asset,path,stars,flag,note FROM picks ORDER BY stamp'):
            if os.path.normcase(path) not in allowed or flag<0 or not (stars or flag==1):continue
            try:
                if identity(Path(path))!=key:continue
                yield dict(path=path,key=key,stars=stars,flag=flag,note=note)
            except OSError:continue
    def close(self):self.db.close()


class Panel(QDialog):
    loaded=Signal(int,int,object)
    def __init__(self,host):
        super().__init__();self.host=host;self.paths=[];self.views=[];self.jobs=[];self.dead=False;self.serial=0
        self.pool=ThreadPoolExecutor(max_workers=1);self.loaded.connect(self.accept_image)
        self.zoom=0;self.cx=self.cy=.5;self.index=self.ref=0;self.key=None
        root=host.data_dir.parent if host.data_dir.name in ('Studio','BigScreen') else host.data_dir
        self.picks=Picks(root/'client-picks.sqlite')
        self.setWindowTitle('Prism 11   /   客户选片');self.resize(1130,710)
        layout=QVBoxLayout(self)
        def row():
            l=QHBoxLayout();layout.addLayout(l);return l
        def add(l,s,fn):
            b=QPushButton(s);b.clicked.connect(lambda:fn());l.addWidget(b);return b
        top=row();self.source=QComboBox();self.source.addItems(['当前文件夹','图库所选']);top.addWidget(self.source);self.source.currentIndexChanged.connect(self.reload)
        self.compare=QCheckBox('双图联动');top.addWidget(self.compare);self.compare.toggled.connect(self.draw)
        add(top,'固定左图',self.pin);add(top,'适应',lambda:self.scale(0));add(top,'预览 1:1',lambda:self.scale(1));top.addStretch()
        self.displays=QComboBox();top.addWidget(self.displays);add(top,'切换屏幕',self.move_screen);add(top,'全屏 F11',self.full)
        self.info=QLabel();layout.addWidget(self.info)
        strip=QHBoxLayout();layout.addLayout(strip,1)
        for _ in range(2):
            v=ZoomView(self);self.views.append(v);strip.addWidget(v,1)
        bottom=row();add(bottom,'‹ 上张',lambda:self.step(-1));add(bottom,'下张 ›',lambda:self.step(1))
        self.stars=QComboBox();self.stars.addItems(['无星级']+['★'*i for i in range(1,6)]);bottom.addWidget(self.stars);self.stars.activated.connect(self.save)
        self.flag=QComboBox();self.flag.addItems(['拒绝  X','未标记  U','选中  P']);bottom.addWidget(self.flag);self.flag.activated.connect(self.save)
        self.note=QLineEdit();self.note.setPlaceholderText('客户备注 · 回车保存');self.note.setMaxLength(512);bottom.addWidget(self.note,1);self.note.editingFinished.connect(self.save)
        ops=row();self.status=QLabel();ops.addWidget(self.status,1);add(ops,'导出选片清单',self.output)
        if not host.stage:add(ops,'将选中项交给批量交付',self.send);add(ops,'同步星级至原片',self.sync_stars)
        add(ops,'关闭',self.close)
        keys={'Left':lambda:self.step(-1),'Right':lambda:self.step(1),'P':lambda:self.mark(2),'U':lambda:self.mark(1),'X':lambda:self.mark(0),'F11':self.full}
        for i in range(6):keys[str(i)]=lambda i=i:self.star(i)
        for key,fn in keys.items():
            shortcut=QShortcut(QKeySequence(key),self);shortcut.activated.connect(fn)
        for button in self.findChildren(QPushButton):button.setAutoDefault(False)
    def full(self):self.showNormal() if self.isFullScreen() else self.showFullScreen()
    def move_screen(self):
        screens=QApplication.screens();idx=self.displays.currentIndex()
        if 0<=idx<len(screens):
            screen=screens[idx];self.showNormal();self.windowHandle().setScreen(screen);self.move(screen.availableGeometry().topLeft());self.showMaximized()
    def showEvent(self,event):
        super().showEvent(event)
        self.displays.clear();self.displays.addItems([f'{i+1}  {s.name()}' for i,s in enumerate(QApplication.screens())]);self.reload()
    def reload(self):
        self.paths=[Path(p) for p in (self.host.selected_paths if self.source.currentIndex() else self.host.paths)]
        path=Path(self.host.s['asset']);self.index=self.paths.index(path) if path in self.paths else 0;self.ref=self.index;self.draw()
    def focus(self,x,y):
        self.cx=min(1,max(0,x));self.cy=min(1,max(0,y))
        for view in self.views:view.update()
    def scale(self,z):self.zoom=z;self.focus(.5,.5)
    def step(self,delta):
        if not self.paths:return
        self.save();self.index=(self.index+delta)%len(self.paths);self.draw()
    def pin(self):
        self.ref=self.index;self.compare.setChecked(True);self.step(1)
    def mark(self,i):self.flag.setCurrentIndex(i);self.save()
    def star(self,i):self.stars.setCurrentIndex(i);self.save()
    def save(self):
        if self.dead or not self.key:return
        try:self.picks.set(self.key,self.paths[self.index],self.stars.currentIndex(),self.flag.currentIndex()-1,self.note.text());self.status.setText('已记入本机选片库 · 不修改照片')
        except Exception as e:self.status.setText(str(e))
    def draw(self):
        self.serial+=1;self.key=None
        for job in self.jobs:job.cancel()
        self.jobs.clear();self.views[0].setVisible(self.compare.isChecked())
        for v in self.views:v.image=QImage();v.update()
        if not self.paths:self.info.setText('请先打开照片目录或从图库选择照片');return
        current=self.paths[self.index];self.info.setText(f'{self.index+1} / {len(self.paths)}     '+(self.paths[self.ref].name+'    |    ' if self.compare.isChecked() else '')+current.name)
        self.status.setText('原片预览 · 最长边 2400 px · 仅记录到共享选片库')
        try:self.key=identity(current)
        except OSError:self.status.setText('找不到原片');return
        stars,flag,note=self.picks.get(self.key);self.stars.setCurrentIndex(stars);self.flag.setCurrentIndex(flag+1);self.note.setText(note)
        for col,p in enumerate((self.paths[self.ref],current)):
            if col==0 and not self.compare.isChecked():continue
            try:rev=identity(p)
            except OSError:continue
            job=self.pool.submit(render_view,type(self.host.decoder),str(p),rev,DEFAULT,2400);self.jobs.append(job)
            job.add_done_callback(lambda f,token=self.serial,i=col:None if self.dead or f.cancelled() else self.loaded.emit(token,i,f))
    def accept_image(self,token,col,f):
        if self.dead or token!=self.serial:return
        try:self.views[col].image=f.result();self.views[col].update()
        except Exception as e:self.status.setText(str(e)[:120])
    def selection(self):
        self.save();items=list(self.picks.selected(self.paths))
        if not items:self.status.setText('没有已选照片 · 标记 P 或设为 1～5 星，拒绝项除外')
        return items
    def output(self):
        items=self.selection()
        if not items:return
        name=QFileDialog.getSaveFileName(self,'另存客户选片清单','Prism-Picks.json','JSON (*.json)')[0]
        if not name:return
        try:
            target=Path(name).with_suffix('.json')
            with target.open('x',encoding='utf8') as f:json.dump({'version':1,'photos':items},f,ensure_ascii=False,indent=2)
            self.status.setText(f'已导出 {len(items)} 条 · {target.name}')
        except OSError as exc:self.status.setText(str(exc))
    def send(self):
        items=self.selection()
        if items:
            self.host.selected_paths=[p['path'] for p in items];self.host.selected_variants=[];self.host.openTool('delivery')
    def sync_stars(self):
        items=[x for x in self.selection() if x['stars']]
        if not items:return
        if QMessageBox.question(self,'确认同步',f'更新 {len(items)} 张原片在 Studio 内的星级？不更改虚拟副本。',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        h=self.host;done=0
        for item in items:
            key=item['key'];v,u,r,_,ok=h.store.read(key)
            if ok and h.store.write(key,v,u,r,item['stars']):
                done+=1
                if h.key==key:h.s['rating']=item['stars'];h.sync()
        self.status.setText(f'已同步 {done} / {len(items)} 张')
    def shutdown(self):
        self.dead=True;self.pool.shutdown(wait=True,cancel_futures=True);self.picks.close()
