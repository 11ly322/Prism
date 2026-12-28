"""Prism 11: local recovery, transactional photo-library snapshots and opt-in update checks."""
from pathlib import Path
from threading import Event
import update11
import sqlite3,os,json,re,sys,uuid,datetime,urllib.request
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import Signal, QUrl, Qt, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,
    QCheckBox,QComboBox,QFileDialog,QMessageBox,QTabWidget,QWidget,QLineEdit,QPlainTextEdit)
from library import valid,upgrade

PRODUCT='Prism 11 · 开发预览'
VERSION=(11,0,0)
BASE='https://github.com/11ly322/Prism/releases'
TABLES=('files','photos','albums','members','roots')


def snapshot(root,target):
    # Copy rows under one attached read transaction, excluding preview BLOBs and originals.
    root=Path(root);target=Path(target);tmp=target.with_name(uuid.uuid4().hex+'.part')
    edits=root/'recipes-v7.sqlite';catalog=root/'catalog11.sqlite'
    if not edits.is_file():raise ValueError('还没有可备份的编辑库')
    if target.exists():raise FileExistsError('请为备份使用新文件名')
    db=sqlite3.connect(edits.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    try:
        if catalog.exists():db.execute('ATTACH DATABASE ? AS cat',(catalog.resolve().as_uri()+'?mode=ro',))
        with tmp.open('x',encoding='utf8') as f:
            f.write(json.dumps({'format':'Prism11/1','catalog':catalog.exists()})+'\n')
            db.execute('BEGIN');count=0
            for table in ('edits',)+(TABLES if catalog.exists() else ()):
                owner='main' if table=='edits' else 'cat'
                for row in db.execute('SELECT * FROM '+owner+'.'+table):
                    f.write(json.dumps([table,row],ensure_ascii=False,separators=(',',':'))+'\n');count+=1
            f.flush();os.fsync(f.fileno())
        tmp.rename(target);return count
    finally:
        db.close();tmp.unlink(missing_ok=True)


def restore(root,source):
    from catalog11 import SCHEMA
    root=Path(root);source=Path(source)
    with source.open(encoding='utf8') as f:
        header=json.loads(f.readline(256));assert isinstance(header,dict)
        if header.get('format')!='Prism11/1' or type(header['catalog']) is not bool:raise ValueError('不是有效的本机备份')
        db=sqlite3.connect(root/'recipes-v7.sqlite',timeout=2)
        try:
            db.execute('PRAGMA foreign_keys=ON')
            if header['catalog']:
                cat=sqlite3.connect(root/'catalog11.sqlite')
                try:cat.executescript(SCHEMA)
                finally:cat.close()
                db.execute('ATTACH DATABASE ? AS cat',(str(root/'catalog11.sqlite'),))
            db.execute('BEGIN IMMEDIATE')
            if header['catalog']:
                for t in reversed(TABLES):db.execute('DELETE FROM cat.'+t)
            db.execute('DELETE FROM edits');count=0
            for line in f:
                name,row=json.loads(line)
                if not isinstance(row,list) or not 1<=len(row)<=40:raise ValueError('无效行')
                if name=='edits':
                    settings,undo,redo,rating=json.loads(row[1])
                    if rating not in range(6) or len(undo)>60 or len(redo)>60 or not all(valid(upgrade(r)) for r in [settings]+undo+redo):raise ValueError('编辑参数损坏')
                    dest='main.edits'
                elif header['catalog'] and name in TABLES:dest='cat.'+name
                else:raise ValueError('未知数据表')
                db.execute('INSERT INTO '+dest+' VALUES('+','.join('?' for _ in row)+')',row);count+=1
            if header['catalog'] and db.execute('PRAGMA cat.foreign_key_check').fetchone():raise ValueError('目录关联异常')
            db.commit();return count
        finally:db.close()


def backup_name(root,label='auto'):
    folder=Path(root)/'backups';folder.mkdir(parents=True,exist_ok=True)
    return folder/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+label+'.prismbackup')


def auto_backup(root):
    target=backup_name(root);snapshot(root,target)
    for p in sorted(target.parent.glob('????????-??????-??????-auto.prismbackup'))[:-7]:
        if p.is_file() and not p.is_symlink() and p.resolve().parent==target.parent.resolve():p.unlink()
    return target


def parse_versions(data,beta=False):
    candidates=[]
    for item in data:
        tag=item.get('tag_name','');match=re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)(?:-[a-zA-Z0-9.-]+)?',tag)
        if not match or item.get('draft') or (not beta and (item.get('prerelease') or '-' in tag)):continue
        candidates.append((tuple(map(int,match.groups())),not item.get('prerelease'),tag,str(item.get('body') or '')[:6000]))
    if not candidates:raise ValueError('未找到可用发布版本')
    return max(candidates)


def check_update(beta):
    request=urllib.request.Request('https://api.github.com/repos/11ly322/Prism/releases?per_page=30',headers={'User-Agent':'Prism-Desktop/11'})
    try:
        with urllib.request.urlopen(request,timeout=10) as response:rows=json.loads(response.read(2_000_000))
    except OSError:return update11.stable_fallback()
    record=parse_versions(rows,beta)
    return record,update11.options(rows,record[2])


def startup(host):
    host.system_pool=ThreadPoolExecutor(max_workers=1)
    host.session_dirty=host.config.value('session/open',False,type=bool)
    host.restore_path=host.config.value('session/path','',type=str) if host.session_dirty else ''
    host.config.setValue('session/open',True);host.config.sync()
    if not host.stage and host.config.value('backup/daily',True,type=bool) and host.store.db:
        today=str(datetime.date.today())
        if host.config.value('backup/day')!=today:
            host.backup_job=host.system_pool.submit(auto_backup,host.data_dir)
            host.backup_day=today


def stop(host):
    host.system_pool.shutdown(wait=True,cancel_futures=True)
    task=getattr(host,'backup_job',None)
    if task and not task.cancelled() and not task.exception():host.config.setValue('backup/day',host.backup_day)
    host.config.setValue('session/open',False);host.config.sync()


class Panel(QDialog):
    finishedJob=Signal(str,object)
    progress=Signal(int)
    def __init__(self,host):
        super().__init__();self.host=host;self.busy=False;self.dead=False;self.link=BASE
        self.setWindowTitle(PRODUCT+'  /  系统中心');self.resize(720,505)
        self.finishedJob.connect(self.finish)
        layout=QVBoxLayout(self);layout.setContentsMargins(22,18,22,18);layout.setSpacing(12)
        heading=QLabel(PRODUCT+'    /    系统中心');heading.setStyleSheet('font-size:18px;font-weight:600');layout.addWidget(heading)
        tabs=QTabWidget();layout.addWidget(tabs)
        def page(label):
            w=QWidget();l=QVBoxLayout(w);l.setSpacing(12);l.setContentsMargins(18,20,18,16);tabs.addTab(w,label);return l
        def note(l,text):
            label=QLabel(text);label.setWordWrap(True);l.addWidget(label);return label
        def button(l,text,fn):
            b=QPushButton(text);b.clicked.connect(lambda:fn());l.addWidget(b);return b
        def flag(l,label,k,default):
            c=QCheckBox(label);c.setChecked(host.config.value(k,default,type=bool));c.toggled.connect(lambda v:host.config.setValue(k,v));l.addWidget(c);return c
        general=page('常规与预览');form=QFormLayout();general.addLayout(form)
        limit=QComboBox();limit.addItems(['1600 · 节省内存','2400 · 均衡','3000 · 细节','4096 · 高分屏']);choices=[1600,2400,3000,4096]
        limit.setCurrentIndex(choices.index(host.preview_limit));limit.currentIndexChanged.connect(lambda i:self.limit(choices[i]));form.addRow('常规预览长边',limit)
        if not host.stage:
            self.icc=QLineEdit(host.config.value('monitor/profile','',type=str));self.icc.setReadOnly(True);form.addRow('显示器 ICC',self.icc)
            row=QHBoxLayout();general.addLayout(row);button(row,'选择 RGB 显示配置',self.profile);button(row,'恢复 sRGB 显示',lambda:self.profile(True))
            note(general,'配置只用于 Studio 主画面和原图对比，不会写入导出文件。移动到其他屏幕后请重新选取对应配置。')
        flag(general,'启动时恢复上次打开的照片','session/always',False)
        row=QHBoxLayout();general.addLayout(row);button(row,'切换石墨 / 钛银',lambda:host.action('theme'));button(row,'切换动效',lambda:host.action('motion'))
        note(general,'本地数据：'+str(host.data_dir));button(general,'打开数据目录',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(host.data_dir))));general.addStretch()
        if not host.stage:
            safe=page('备份与恢复');flag(safe,'每天首次启动时自动备份，保留最近 7 份自动备份','backup/daily',True)
            note(safe,'备份包含编辑历史、评分、目录和收藏关系。不包含原片、缩略图、外部 LUT 或模型。请另行备份原片。恢复前会生成安全副本，恢复后需重新导入离线预览。')
            button(safe,'立即备份到…',self.backup);button(safe,'从可信的本机备份恢复…',self.restore_dialog)
            button(safe,'打开自动备份目录',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(backup_name(host.data_dir).parent))))
            note(safe,'仅当图库和批量任务尚未打开时可恢复。若本次使用过它们，请重启后立即恢复。');safe.addStretch()
        update=page('更新');self.beta=flag(update,'包括预发布版本','updates/beta',False)
        note(update,'仅在点击检查时连接 GitHub。此版本为独立开发预览，不会自动替换程序或运行下载文件。')
        row=QHBoxLayout();update.addLayout(row);button(row,'检查更新',lambda:self.submit('update',check_update,self.beta.isChecked()));button(row,'前往官方发布页',lambda:QDesktopServices.openUrl(QUrl(self.link)))
        self.assets=QComboBox();self.cancel=Event();row=QHBoxLayout();update.addLayout(row);row.addWidget(self.assets,1)
        self.downloadButton=button(row,'下载并校验…',self.download);self.downloadButton.setEnabled(False)
        button(row,'取消下载',self.cancel.set)
        self.body=QPlainTextEdit();self.body.setReadOnly(True);update.addWidget(self.body)
        self.status=note(layout,'就绪');self.status.setTextFormat(Qt.PlainText)
        self.progress.connect(lambda i:self.status.setText(f'下载进度  {i}%'))
    def download(self):
        if self.busy or self.assets.currentIndex()<0:return
        folder=QFileDialog.getExistingDirectory(self,'下载到新目录 · 不会自动运行')
        if not folder:return
        self.cancel.clear();self.submit('download',update11.fetch,self.assets.currentData(),folder,self.progress.emit,self.cancel)
    def limit(self,n):
        h=self.host;h.preview_limit=h.limit=n;h.config.setValue('preview/limit',n)
        if h.s['ready']:h.request()
    def profile(self,reset=False):
        from display11 import load_profile
        path='' if reset else QFileDialog.getOpenFileName(self,'选择显示配置','','RGB ICC (*.icc *.icm)')[0]
        if not reset and not path:return
        try:
            if path:load_profile(path)
        except Exception as e:self.status.setText('无法使用此显示配置：'+str(e));return
        h=self.host;h.config.setValue('monitor/profile',path);self.icc.setText(path);h.display_profile=path
        if h.s['ready']:h.request()
    def backup(self):
        p=QFileDialog.getSaveFileName(self,'备份编辑目录',str(backup_name(self.host.data_dir,'manual')),'Prism (*.prismbackup)')[0]
        if p:self.submit('backup',snapshot,self.host.data_dir,Path(p))
    def restore_dialog(self):
        h=self.host
        if self.busy or h.s['busy'] or h.s['exporting'] or h.store.cache or set(h.tools)-{'system'}:self.status.setText('有未完成的任务或已打开其他工具，请先完成或重启。');return
        p=QFileDialog.getOpenFileName(self,'恢复编辑库',str(h.data_dir),'Prism (*.prismbackup)')[0]
        if not p or QMessageBox.question(self,'恢复目录','这会替换当前编辑记录。已确认备份来自可信来源？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:
            snapshot(h.data_dir,backup_name(h.data_dir,'before-restore'));n=restore(h.data_dir,p);h.last_batch.clear();h.s['canUndoBatch']=False
            if h.s['ready']:h.openVariant(h.s['asset'],h.variant_id)
            self.status.setText('已恢复 '+str(n)+' 条记录')
        except Exception as e:self.status.setText('恢复失败：'+str(e))
    def submit(self,key,fn,*args):
        if self.busy:return
        self.busy=True;self.status.setText('处理中…');task=self.host.system_pool.submit(fn,*args)
        task.add_done_callback(lambda f:None if self.dead else self.finishedJob.emit(key,f))
    def finish(self,key,task):
        self.busy=False
        try:
            result=task.result()
            if key=='update':
                self.assets.clear()
                for a in result[1]:self.assets.addItem(f'{a[0]}   ·   {a[1]/1048576:.1f} MiB' if a[1] else a[0],a)
                self.downloadButton.setEnabled(bool(result[1]))
                v,stable,tag,body=result[0];self.link=BASE+'/tag/'+tag;self.body.setPlainText(body)
                self.status.setText(('可用新版本：' if v>VERSION or v==VERSION and stable else '当前通道最近发布：')+tag)
            elif key=='download':self.status.setText('SHA-256 校验通过，未自动运行：'+str(result))
            else:self.status.setText('已备份 '+str(result)+' 条记录')
        except Exception as e:self.status.setText('操作失败：'+str(e)[:160])
    def shutdown(self):self.dead=True;self.cancel.set()
