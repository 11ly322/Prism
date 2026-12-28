"""Prism Studio • local camera inbox, external edits and data-only extensions."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile
from threading import Event

from PIL import Image
from PySide6.QtCore import Qt, QTimer, QProcess, QSaveFile, QIODevice
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from rawengine import EXTENSIONS, is_raw, open_raw
from library import valid

PHOTOS = frozenset('jpg jpeg jpe jfif png webp tif tiff bmp avif'.split()) | EXTENSIONS
PHOTO_FILTER = '照片 (' + ' '.join('*.' + s for s in sorted(PHOTOS)) + ')'
ROOT = Path(__file__).resolve().parent
MIB = 1024 * 1024


def photo(path):
    return not path.name.startswith(('.', '~')) and path.suffix[1:].lower() in PHOTOS


def stamp(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 1024:
        raise ValueError('不是普通本地文件')
    return s.st_size, s.st_mtime_ns, s.st_ino, s.st_ctime_ns


def readable(path):
    if is_raw(path):
        with open_raw(path) as raw:
            if not raw.sizes.width or not raw.sizes.height:
                raise ValueError('RAW 未写完')
    else:
        with Image.open(path) as image:
            image.draft('RGB', (512, 512))
            image.load()


class Inbox:
    """Worker-owned, non-recursive inbox. Existing files form a baseline, not a queue."""
    def __init__(self, directory=None, quiet=1.5):
        self.directory = directory
        self.quiet = quiet
        self.seen = self.snapshot() if directory is not None else {}
        self.pending = {}

    def snapshot(self):
        items = {}
        for p in self.directory.iterdir():
            if photo(p):
                try:
                    items[p] = stamp(p)
                except (OSError, ValueError):
                    continue
        return items

    def follow(self, path):
        self.seen[path] = stamp(path)
        self.pending.pop(path, None)

    def poll(self, now=None):
        now = time.monotonic() if now is None else now
        if self.directory is not None:
            current = self.snapshot()  # a disconnected volume must not reset the baseline
            for p in self.seen.keys() - current.keys():
                self.pending.pop(p, None)
            paths = current.items()
        else:
            current = {}
            for p in self.seen:
                try:
                    current[p] = stamp(p)
                except (OSError, ValueError):
                    self.pending.pop(p, None)  # editors often replace files via rename
            paths = current.items()
        ready, errors = [], []
        for p, rev in paths:
            if self.seen.get(p) != rev:
                self.seen[p] = rev
                self.pending[p] = now + self.quiet, 0
            if p not in self.pending or not rev[0]:
                continue
            due, failures = self.pending[p]
            if now < due:
                continue
            try:
                readable(p)
                if stamp(p) != rev:
                    continue
            except Exception as exc:
                if failures == 0:
                    errors.append(f'{p.name} 暂不可读，将重试：{str(exc)[:90]}')
                self.pending[p] = now + min(30, 2 ** min(failures, 5)), failures + 1
                continue
            self.pending.pop(p)
            ready.append(p)
        if self.directory is not None:
            self.seen = current
        ready.sort(key=lambda p: (current[p][1], is_raw(p), p.name))
        return ready, errors, len(self.pending)


def publish(temp, dest):
    """Publish only complete files; never replace even a racing same-name file."""
    for i in range(10000):
        candidate = dest if not i else dest.with_name(f'{dest.stem}-{i:03d}{dest.suffix}')
        try:
            if os.name == 'nt':
                os.rename(temp, candidate)  # no replace on Windows, including FAT cards
            else:
                os.link(temp, candidate)
            return candidate
        except FileExistsError:
            pass
    raise ValueError('同名文件过多，请换一个保存目录')


def copy_photo(source, folder, stop=None):
    # Virtual drops are (safe basename, immutable bytes), never a shell path.
    virtual = isinstance(source, tuple)
    if virtual:
        name, data = source
        check_name(name)
    else:
        name = source.name
        if not photo(source):
            raise ValueError('不支持的照片格式')
        revision = stamp(source)
    folder = Path(folder).resolve(strict=True)
    with NamedTemporaryFile(dir=folder, prefix='.prism-', suffix='.part', delete=False) as out:
        tmp = Path(out.name)
    try:
        if virtual:
            tmp.write_bytes(data)
        else:
            with source.open('rb') as inp, tmp.open('wb') as out:
                while block := inp.read(MIB):
                    if stop and stop.is_set():
                        raise InterruptedError('导入已停止')
                    out.write(block)
            if revision != stamp(source) or tmp.stat().st_size != revision[0]:
                raise ValueError('源文件仍在变化，请稍后重试')
        if is_raw(name):
            with open_raw(tmp):
                pass
        else:
            readable(tmp)
        return publish(tmp, folder / name)
    finally:
        tmp.unlink(missing_ok=True)


def import_photos(sources, folder, stop):
    copied, errors = [], []
    for source in sources:
        if stop.is_set():
            break
        try:
            copied.append(copy_photo(source, folder, stop))
        except Exception as exc:
            name = source[0] if isinstance(source, tuple) else source.name
            errors.append(f'{name}：{str(exc)[:120]}')
    return copied, errors


# Qt's Windows MIME converter bridges Explorer virtual photos on some WPD drivers.
DESCRIPTORS = 'application/x-qt-windows-mime;value="FileGroupDescriptorW"'
CONTENTS = 'application/x-qt-windows-mime;value="FileContents"'


def check_name(name):
    if (not name or PureWindowsPath(name).name != name or PureWindowsPath(name).is_reserved()
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or not photo(Path(name))):
        raise ValueError('设备返回了不安全的名称或不支持的格式')


def drop_sources(mime):
    urls = mime.urls()
    files = [Path(u.toLocalFile()) for u in urls if u.isLocalFile()]
    if files and len(files) == len(urls) and all(p.is_file() for p in files):
        return files
    blob = bytes(mime.data(DESCRIPTORS))
    if len(blob) < 4:
        raise ValueError('驱动未提供文件，请先用 Windows 照片导入或通过读卡器选片')
    count, = struct.unpack_from('<I', blob)
    if not 1 <= count <= 32 or len(blob) < 4 + count * 592:
        raise ValueError('设备描述无效，单次最多拖入 32 张')
    entries, total = [], 0
    for i in range(count):
        offset = 4 + i * 592  # FILEDESCRIPTORW, cFileName starts at +72
        flags, = struct.unpack_from('<I', blob, offset)
        high, low = struct.unpack_from('<II', blob, offset + 64)
        name = blob[offset+72:offset+592].decode('utf-16-le').split('\0')[0]
        check_name(name)
        size = high * (1 << 32) + low
        total += size
        if not flags & 0x40 or not size or total > 256 * MIB:
            raise ValueError('设备未报告大小或超过 256 MiB，请分次拖入或先导入到本地')
        entries.append((name, size))
    result = []
    for i, (name, size) in enumerate(entries):
        data = bytes(mime.data(f'{CONTENTS};index={i}'))
        if not data and count == 1:
            data = bytes(mime.data(CONTENTS))
        if len(data) != size:
            raise ValueError('驱动无法提供完整照片流，请通过 Windows 照片或读卡器导入')
        result.append((name, data))
    return result


def external_copy(source, folder, rendering=None):
    if rendering is None:
        return copy_photo(source, folder)
    from main import export_snapshot
    frame, recipe, key, suffix = rendering
    if suffix not in ('.png', '.tif'):
        raise ValueError('请选择 PNG 或 TIFF')
    folder = Path(folder).resolve(strict=True)
    with NamedTemporaryFile(dir=folder, prefix='.prism-', suffix=suffix, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        export_snapshot(str(source), frame, recipe, str(tmp), key)
        readable(tmp)
        return publish(tmp, folder / (source.stem + '-Edit' + suffix))
    finally:
        tmp.unlink(missing_ok=True)


# The only capabilities are numeric controls. No handler names, file paths,
# subprocess arguments, URLs, markup, callbacks or Python imports in a manifest.
CONTROLS = {'ev': 0, 'contrast': 1, 'saturation': 2, 'temperature': 5,
            'tint': 6, 'highlights': 7, 'shadows': 8, 'whites': 9,
            'blacks': 10, 'vibrance': 11, 'film': 65, 'mix': 66,
            'grain': 67, 'halation': 68, 'bloom': 69, 'beauty': 81}
IDENT = re.compile('[a-z][a-z0-9_-]{1,47}')
BUILTIN = ROOT/'models'/'face_detection_yunet_2023mar.onnx'
YUNET_SHA = '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError('重复字段')
    return d


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2).encode()


def small_json(path):
    if stamp(path)[0] > 65536:
        raise ValueError('清单超过 64 KiB')
    with path.open('rb') as fp:
        raw = fp.read(65537)
    if len(raw) > 65536:
        raise ValueError('清单过大')
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique)


def write_json(path, obj):
    raw = encoded(obj)
    if len(raw) > 65536:
        raise ValueError('清单过大')
    path.parent.mkdir(parents=True, exist_ok=True)
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
        raise OSError(out.errorString())


def recipe(values, params):
    if type(params) is not dict or not params or not params.keys() <= CONTROLS.keys():
        raise ValueError('参数为空或包含未授权字段')
    row = list(values)
    for k, value in params.items():
        if type(value) not in (int, float) or not -100 <= value <= 100:
            raise ValueError(f'参数 {k} 不是有效数值')
        row[CONTROLS[k]] = value
    if not valid(tuple(row)):
        raise ValueError('数值超出 Studio 的范围或类型不匹配')
    return tuple(row)


def manifest(path):
    from library import DEFAULT
    obj = small_json(path)
    if (type(obj) is not dict or set(obj) != {'api','id','name','version','params'}
            or type(obj['api']) is not int or obj['api'] != 1):
        raise ValueError('仅支持 Prism 声明式扩展 API 1')
    if not all(type(obj[k]) is str for k in ('id','name','version')):
        raise ValueError('扩展标识、名称与版本必须为文本')
    if not IDENT.fullmatch(obj['id']) or PureWindowsPath(obj['id']).is_reserved():
        raise ValueError('扩展标识无效')
    if not re.fullmatch(r'[0-9]{1,5}(\.[0-9]{1,5}){2}', obj['version']):
        raise ValueError('版本格式应为 1.0.0')
    name = obj['name']
    if not 1 <= len(name.strip()) <= 60 or not name.isprintable() or '<' in name or '>' in name:
        raise ValueError('扩展名称无效')
    recipe(DEFAULT, obj['params'])
    return obj


class Extensions:
    def __init__(self, data, bundled=ROOT/'extensions11'):
        self.bundled, self.local = bundled, data/'extensions'
        self.prefs = data/'enabled.json'
        try:
            pins = small_json(self.prefs)
        except (OSError, ValueError, RecursionError):
            pins = {}
        self.enabled = pins if type(pins) is dict else {}
        self.refresh()

    def refresh(self):
        self.entries, self.errors = {}, []
        for folder in (self.bundled, self.local):
            for path in sorted(folder.glob('*.json')):
                try:
                    obj = manifest(path)
                    key = obj['id']
                    if key in self.entries or key != path.stem:
                        raise ValueError('重复的 ID 或文件名与 ID 不一致')
                    self.entries[key] = obj
                except (ValueError, OSError, RecursionError) as exc:
                    self.errors.append(f'{path.name}：{str(exc)[:90]}')

    def install(self, path):
        obj = manifest(path)
        key = obj['id']
        if key in self.entries or (self.local/(key+'.json')).exists():
            raise ValueError('已存在同名扩展，请先移除旧版')
        self.disable(key)
        write_json(self.local/(key+'.json'), obj)
        self.refresh()
        return key

    def disable(self, key=None):
        pins = self.enabled.copy() if key else {}
        pins.pop(key, None)
        write_json(self.prefs, pins)
        self.enabled = pins

    def enable(self, key):
        pins = dict(self.enabled, **{key:self.fingerprint(key)})
        write_json(self.prefs, pins)
        self.enabled = pins

    def fingerprint(self, key):
        return hashlib.sha256(encoded(self.entries[key])).hexdigest()

    def active(self, key):
        return self.enabled.get(key) == self.fingerprint(key)

    def remove(self, key):
        if key not in self.entries or (self.bundled/(key+'.json')).exists():
            raise ValueError('内置样例只能停用')
        self.disable(key)
        path = self.local/(key+'.json')
        if path.resolve().parent != self.local.resolve() or path.is_symlink():
            raise ValueError('扩展路径无效')
        path.unlink()
        self.refresh()

    def apply(self, key, host):
        if not self.active(key):
            raise ValueError('扩展尚未启用或内容有变化')
        if not host.s['ready'] or host.s.get('cropping'):
            raise ValueError('请先打开照片并结束裁切')
        row = recipe(host.values, self.entries[key]['params'])
        host.pause()
        host.commit(row)


def model_archive(source, folder):
    # Archives are not a search path for the inference engine.
    rev = stamp(source)
    if source.suffix.lower() != '.onnx' or not 0 < rev[0] <= 512 * MIB:
        raise ValueError('只接受非空且不超过 512 MiB 的 ONNX 存档')
    folder.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=folder, delete=False, suffix='.part') as handle:
        tmp = Path(handle.name)
    try:
        digest = hashlib.sha256()
        with tmp.open('wb') as out, source.open('rb') as inp:
            while data := inp.read(MIB):
                if out.tell() + len(data) > 512 * MIB:
                    raise ValueError('模型过大')
                digest.update(data)
                out.write(data)
        if stamp(source) != rev or tmp.stat().st_size != rev[0]:
            raise ValueError('存档来源已改变')
        key = digest.hexdigest()
        if any(folder.glob(key + '-*.onnx')):
            raise ValueError('相同内容已存档')
        return publish(tmp, folder/(key+'-'+source.stem[:56]+'.onnx'))
    finally:
        tmp.unlink(missing_ok=True)


def verify_model(path):
    builtin = path == BUILTIN
    if not 0 < stamp(path)[0] <= 512 * MIB:
        raise ValueError('文件大小异常')
    with path.open('rb') as fp:
        if builtin:
            data = fp.read(4 * MIB)
            digest = hashlib.sha256(data).hexdigest()
        else:
            digest = hashlib.file_digest(fp, 'sha256').hexdigest()
    if digest != (YUNET_SHA if builtin else path.name.split('-')[0]):
        raise ValueError('SHA-256 不匹配，未加载模型')
    if builtin:
        import cv2 as cv
        import numpy as np
        detector = cv.FaceDetectorYN.create('onnx', np.frombuffer(data, np.uint8),
                                           np.empty(0,np.uint8), (64,64))
        detector.detect(np.zeros((64,64,3), np.uint8))
    return ('YuNet 自检通过' if builtin else '存档校验通过（未加载）') + ' · ' + digest


def label(text):
    view = QLabel()
    view.setTextFormat(Qt.PlainText)
    view.setWordWrap(True)
    view.setText(text)
    return view


def row(layout, *widgets):
    line = QHBoxLayout()
    for widget in widgets:
        line.addWidget(widget)
    layout.addLayout(line)


def directory(text, default=''):
    edit = QLineEdit(str(default))
    edit.setPlaceholderText(text)
    edit.setAccessibleName(text)
    return edit


def folder_from(edit):
    folder = Path(edit.text().strip())
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError('请先选择有效的保存目录')
    return folder.resolve(strict=True)


class Panel(QDialog):
    """A modeless tool: hiding it does not stop an active shoot."""
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.base = Path(host.data_dir)/'connect11'
        self.store = Extensions(self.base)
        self.models = self.base/'archives'
        self.pool = ThreadPoolExecutor(2, thread_name_prefix='prism-connect')
        self.jobs = []
        self.watch = None
        self.watch_id = 0
        self.polling = False
        self.returns = {}
        self.stop = Event()
        self.cancel = Event()
        self.setWindowTitle('联机与扩展  /  Prism Studio')
        self.setAcceptDrops(True)
        self.resize(790, 600)
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.log = QPlainTextEdit()
        self.log.setPlaceholderText('本次会话记录')
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(120)
        self.log.setMaximumHeight(90)
        outer.addWidget(self.log)
        self._camera_page()
        self._edit_page()
        self._extensions_page()
        self._model_page()
        row(outer, label('隐藏面板不停止监视；退出 Studio 后结束。'), self.button('隐藏', self.hide))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.next_poll = 0

    def page(self, title):
        page = QWidget()
        self.tabs.addTab(page, title)
        layout = QVBoxLayout(page)
        layout.setSpacing(12)
        return layout

    def button(self, title, action):
        button = QPushButton(title)
        button.setAutoDefault(False)
        button.clicked.connect(lambda: self.safe(action))
        return button

    def safe(self, action):
        try:
            return action()
        except Exception as exc:
            self.note('未完成 · ' + str(exc)[:300])

    def note(self, message):
        self.log.appendPlainText(time.strftime('%H:%M:%S')+'   '+message)

    def confirm(self, title, text):
        box = QMessageBox(QMessageBox.Question, title, '', QMessageBox.Yes | QMessageBox.No, self)
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes

    def submit(self, fn, done, finish=None):
        self.jobs.append((self.pool.submit(fn), done, finish))
        if not self.timer.isActive():
            self.timer.start(120)

    def tick(self):
        # Consume futures only on the GUI thread. No worker owns a Qt widget.
        completed = [j for j in self.jobs if j[0].done()]
        for item in completed:
            self.jobs.remove(item)
            future, done, finish = item
            self.safe(lambda: done(future.result()))
            if finish:
                finish()
        if not self.watch and not self.returns and not self.jobs:
            self.timer.stop()
            return
        if self.polling or time.monotonic() < self.next_poll or not (self.watch or self.returns):
            return
        self.next_poll = time.monotonic() + .6
        self.polling = True
        group = ([self.watch] if self.watch else []) + list(self.returns.values())
        def scan():
            for w in group:
                try:
                    yield w, w.poll()
                except OSError as exc:
                    yield w, ([], ['目录不可用：'+str(exc)], None)
        self.submit(lambda: list(scan()), self.receive, lambda: setattr(self,'polling',False))

    def receive(self, results):
        latest = None
        for w, (ready, errors, pending) in results:
            if w is self.watch:
                msg = '目录离线 · 等待恢复' if pending is None else f'监视中 · {pending} 张待稳定'
                if pending is None and self.watch_status.text() == msg:
                    errors = []
                self.watch_status.setText(msg)
                kind = '联机'
            elif w in self.returns.values():
                kind = '外编回传'
            else:
                continue
            for error in errors[:3]:
                self.note(error)
            if ready:
                latest = ready[-1]
                self.note(f'{kind} · {len(ready)} 张 · {latest.name}')
        if latest:
            self.display(latest)

    def display(self, path):
        if self.host.s.get('cropping'):
            self.note(f'裁切中，未自动切换：{path}')
            return
        self.host.openPath(str(path))

    def browse_folder(self, edit):
        value = QFileDialog.getExistingDirectory(self, '选择本地目录', edit.text())
        if value:
            edit.setText(value)

    def _camera_page(self):
        page = self.page('相机与导入')
        page.addWidget(label('Nikon Z5  /  将兼容的 Nikon 联机软件（如 NX Tether）的照片输出设为此目录，等待「监视中」再拍摄。此处不直控相机、不触发快门。'))
        self.inbox = directory('选择照片落盘目录')
        self.choose_inbox = self.button('选择目录', lambda:self.browse_folder(self.inbox))
        row(page, self.inbox, self.choose_inbox)
        self.watch_status = label('未启动')
        self.watch_button = self.button('开始监视', self.toggle_watch)
        row(page, self.watch_status, self.watch_button)
        page.addWidget(label('仅监视本层新增或改写的照片。大小和修改时间稳定 1.5 秒且可解码后显示最新一张。'))
        page.addStretch()
        page.addWidget(label('设备导入  /  选读卡器、DCIM 中的文件，或将照片从 Windows 资源管理器拖到这里。便携设备需驱动提供完整文件流，否则请先用 Windows 照片导入。'))
        self.destination = directory('导入副本保存位置')
        row(page, self.destination, self.button('保存到…', lambda:self.browse_folder(self.destination)))
        self.import_button = self.button('选择照片并复制…', self.choose_photos)
        self.cancel_button = self.button('停止导入',lambda:self.cancel.set())
        self.cancel_button.setEnabled(False)
        row(page, self.import_button, self.cancel_button)

    def toggle_watch(self):
        self.watch_id += 1
        token = self.watch_id
        if not self.inbox.isEnabled():
            self.watch = None
            self.watch_status.setText('已停止')
            self.watch_button.setText('开始监视')
            self.inbox.setEnabled(True)
            self.choose_inbox.setEnabled(True)
            return
        path = folder_from(self.inbox)
        self.inbox.setEnabled(False)
        self.choose_inbox.setEnabled(False)
        self.watch_status.setText('正在记录已有文件…')
        self.watch_button.setText('停止监视')
        def ready(w):
            if token == self.watch_id:
                self.watch = w
                self.watch_status.setText('监视中 · 等待新照片')
                self.note(f'开始监视 · 已跳过 {len(w.seen)} 张旧片')
        def finish():
            if token == self.watch_id and not self.watch:
                self.toggle_watch()
        self.submit(lambda: Inbox(path), ready, finish)

    def choose_photos(self):
        folder_from(self.destination)
        files = QFileDialog.getOpenFileNames(self, '从设备或读卡器导入', '', PHOTO_FILTER)[0]
        if files:
            self.start_import(list(map(Path,files)))

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if (self.tabs.currentIndex() == 0 and self.import_button.isEnabled()
                and (mime.hasUrls() or mime.hasFormat(DESCRIPTORS))
                and event.possibleActions() & Qt.CopyAction):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        try:
            if self.tabs.currentIndex() or not event.possibleActions() & Qt.CopyAction:
                return
            folder_from(self.destination)
            self.start_import(drop_sources(event.mimeData()))
            event.setDropAction(Qt.CopyAction)
            event.accept()
        except Exception as exc:
            self.note(str(exc)[:240])
            event.ignore()

    def start_import(self, paths):
        if not self.import_button.isEnabled():
            raise ValueError('请等待上次导入结束')
        folder = folder_from(self.destination)
        self.cancel = stop = Event()
        self.import_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.note(f'开始复制 {len(paths)} 张 · 原片不变，同名自动编号')
        def done(result):
            saved, errors = result
            for msg in errors[:3]:
                self.note(msg)
            self.note(f'已复制 {len(saved)} / {len(paths)} 张到 {folder}')
            if saved and (not self.watch or folder != self.watch.directory):
                self.display(saved[-1])
        def finish():
            self.import_button.setEnabled(True)
            self.cancel_button.setEnabled(False)
        self.submit(lambda: import_photos(paths,folder,stop), done, finish)

    def _edit_page(self):
        page = self.page('外部编辑')
        page.addWidget(label('将当前照片的新副本交给本地编辑器。原片不会被传递。外编保存回同一文件后，Studio 将自动显示修改版。'))
        self.editor = directory('选择受信任的本地编辑器（.exe）')
        self.editor.setReadOnly(True)
        row(page,self.editor,self.button('选择编辑器…',self.choose_editor))
        self.outdir = directory('副本位置（留空使用 Studio 数据目录）')
        row(page,self.outdir,self.button('副本目录…',lambda:self.browse_folder(self.outdir)))
        self.mode = QComboBox()
        self.mode.addItems(['显影副本 · 全尺寸 PNG','显影副本 · TIFF 16（仅 RAW / Prism 16 位 TIFF）','原样副本 · 不含 Studio 调整'])
        self.send_button = self.button('生成副本并发送…',self.send_copy)
        row(page,self.mode,self.send_button)
        page.addWidget(label('回传列表  /  另存为其他文件、仅改写 XMP 均不会触发。停止跟踪不会删除副本。'))
        self.edits = QListWidget()
        page.addWidget(self.edits,1)
        row(page,self.button('查看副本', lambda:self.display(self.selected(self.edits))),
            self.button('停止跟踪选中项',self.stop_return))

    def choose_editor(self):
        exe = QFileDialog.getOpenFileName(self, '选择你信任的本地程序','','应用程序 (*.exe)')[0]
        if exe:
            self.editor.setText(exe)

    @staticmethod
    def selected(view):
        if not view.currentItem():
            raise ValueError('请先选择一项')
        return view.currentItem().data(Qt.UserRole)

    def stop_return(self):
        del self.returns[self.selected(self.edits)]
        self.edits.takeItem(self.edits.currentRow())

    def send_copy(self):
        host = self.host
        if not host.s['ready'] or host.s.get('cropping'):
            raise ValueError('请打开照片并结束裁切')
        exe = Path(self.editor.text()).resolve(strict=True) if self.editor.text() else None
        if not exe or exe.suffix.lower() != '.exe' or str(exe).startswith('\\\\') or not exe.is_file():
            raise ValueError('请先选择受信任的本地 .exe 编辑器')
        exe_revision = stamp(exe)
        source = Path(host.s['asset'])
        mode = self.mode.currentIndex()
        if mode == 1 and not host.s['raw']:
            raise ValueError('此照片请使用 PNG 显影副本')
        rendering = None if mode == 2 else (host.s['frame'],host.values,host.key,('.png','.tif')[mode])
        folder = folder_from(self.outdir) if self.outdir.text() else self.base/'edits'
        if not self.confirm('启动外部程序',f'仅在信任以下程序时继续：\n{exe}\n\n发送 {source.name} 的新副本至：\n{folder}\n\n该程序具有当前用户权限，不受 Prism 限制。'):
            return
        folder.mkdir(parents=True,exist_ok=True)
        self.send_button.setEnabled(False)
        def done(path):
            self.note('副本 · '+str(path))
            w = Inbox()
            w.follow(path)
            self.returns[path] = w
            item = QListWidgetItem(str(path))
            item.setData(Qt.UserRole,path)
            self.edits.addItem(item)
            self.edits.setCurrentItem(item)
            if stamp(exe) != exe_revision:
                raise ValueError('编辑器已变化，未启动')
            started, _ = QProcess.startDetached(str(exe), [str(path)], str(exe.parent))
            if not started:
                raise OSError('未启动编辑器，副本已保留')
            self.note('已发送 · 等待同名保存')
        self.submit(lambda:external_copy(source,folder,rendering), done,
                    lambda:self.send_button.setEnabled(True))

    def _extensions_page(self):
        page = self.page('声明式扩展')
        page.addWidget(label('SDK 1  /  仅授权下方数值参数。扩展不会执行代码，安装后默认停用。启用后需手动应用，可在 Studio 撤销。'))
        self.plugins = QListWidget()
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.plugins.currentItemChanged.connect(self.show_plugin)
        row(page,self.plugins,self.details)
        self.enable_button = self.button('启用',self.toggle_plugin)
        self.apply_button = self.button('应用到当前照片',self.apply_plugin)
        self.remove_button = self.button('移除',self.remove_plugin)
        row(page,self.enable_button,self.apply_button,self.remove_button,
            self.button('全部停用',self.disable_all))
        row(page,self.button('安装 JSON…',self.install_plugin),self.button('导出样例…',self.export_plugin),
            self.button('刷新',self.refresh_plugins),self.button('SDK 说明',self.sdk))
        self.refresh_plugins()

    def refresh_plugins(self, focus=None):
        self.store.refresh()
        self.plugins.clear()
        for key, obj in self.store.entries.items():
            prefix = '已启用' if self.store.active(key) else '已停用'
            item = QListWidgetItem(f'{prefix}    {obj["name"]}   {obj["version"]}')
            item.setData(Qt.UserRole,key)
            self.plugins.addItem(item)
            if key == focus:
                self.plugins.setCurrentItem(item)
        if self.plugins.currentRow() == -1:
            self.plugins.setCurrentRow(0)
        self.show_plugin(self.plugins.currentItem())
        for err in self.store.errors[:5]:
            self.note('未加载 · '+err)

    def show_plugin(self,item):
        key = item.data(Qt.UserRole) if item else None
        active = bool(key and self.store.active(key))
        self.enable_button.setEnabled(bool(key))
        self.enable_button.setText('停用' if active else '启用')
        self.apply_button.setEnabled(active)
        self.remove_button.setEnabled(bool(key and (self.store.local/(key+'.json')).is_file()))
        self.details.setPlainText(encoded(self.store.entries[key]).decode() if key else '')

    def toggle_plugin(self):
        key = self.selected(self.plugins)
        if self.store.active(key):
            self.store.disable(key)
        else:
            self.store.enable(key)
        self.refresh_plugins(key)

    def disable_all(self):
        self.store.disable()
        self.refresh_plugins()

    def apply_plugin(self):
        key = self.selected(self.plugins)
        self.store.apply(key, self.host)
        self.note('已提交参数 · '+self.store.entries[key]['name'])

    def install_plugin(self):
        path = QFileDialog.getOpenFileName(self,'选择声明式扩展','','Prism SDK (*.json)')[0]
        if path:
            key = self.store.install(Path(path))
            self.refresh_plugins(key)
            self.note('已安装，查看参数后可启用 · '+key)

    def remove_plugin(self):
        key = self.selected(self.plugins)
        if self.confirm('移除扩展',f'移除本地安装的 {key}？不会删除原始 JSON。'):
            self.store.remove(key)
            self.refresh_plugins()

    def export_plugin(self):
        key = self.selected(self.plugins)
        path = QFileDialog.getSaveFileName(self,'另存为 JSON', key+'.json','Prism SDK (*.json)')[0]
        if path:
            target = Path(path)
            if target.suffix.lower() != '.json' or target.exists():
                raise ValueError('请指定新的 .json 文件名')
            with target.open('xb') as fp:
                fp.write(encoded(self.store.entries[key]))
            self.note('已导出 · '+str(target))

    def sdk(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('SDK 1 · 使用说明')
        dialog.resize(710,500)
        layout = QVBoxLayout(dialog)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText((self.store.bundled/'README.md').read_text(encoding='utf8'))
        layout.addWidget(view)
        dialog.exec()
        dialog.deleteLater()

    def _model_page(self):
        page = self.page('模型库')
        page.addWidget(label('内置 YuNet 用于人脸检测。自检会比对发布摘要，再用空白图测试推理。第三方 ONNX 仅作隔离存档，不解析、不自动载入、不替换内置模型。'))
        self.archives = QListWidget()
        page.addWidget(self.archives,1)
        self.model_note = label('')
        self.model_note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        page.addWidget(self.model_note)
        self.archive_button = self.button('存档 ONNX…',self.add_model)
        self.verify_button = self.button('校验 / 自检',self.check_model)
        self.delete_button = self.button('移除存档',self.remove_model)
        row(page,self.archive_button,self.verify_button,self.delete_button)
        self.archives.currentItemChanged.connect(self.model_details)
        self.refresh_models()

    def refresh_models(self, focus=BUILTIN):
        self.archives.clear()
        for path in [BUILTIN]+sorted(self.models.glob('*.onnx')):
            try:
                size = f'{stamp(path)[0]/MIB:.2f} MiB'
            except (OSError, ValueError):
                size = '不可读取'
            if path == BUILTIN:
                name = '内置  /  YuNet 2023.03 · OpenCV'
            elif re.match(r'^[a-f0-9]{64}-',path.name):
                name = '隔离存档  /  '+path.name[65:]
            else:
                continue
            item = QListWidgetItem(f'{name}     {size}')
            item.setData(Qt.UserRole,path)
            self.archives.addItem(item)
            if path == focus:
                self.archives.setCurrentItem(item)

    def model_details(self,item):
        path = item.data(Qt.UserRole) if item else BUILTIN
        self.delete_button.setEnabled(path != BUILTIN)
        self.model_note.setText('预期 SHA-256 · '+(YUNET_SHA if path == BUILTIN else path.name[:64]))

    def add_model(self):
        path = QFileDialog.getOpenFileName(self,'选择仅作存档的模型','','ONNX (*.onnx)')[0]
        if path:
            self.archive_button.setEnabled(False)
            folder = self.models
            self.submit(lambda:model_archive(Path(path),folder),self.refresh_models,
                        lambda:self.archive_button.setEnabled(True))

    def check_model(self):
        path = self.selected(self.archives)
        self.verify_button.setEnabled(False)
        self.submit(lambda:verify_model(path),self.note,lambda:self.verify_button.setEnabled(True))

    def remove_model(self):
        path = self.selected(self.archives)
        if (path == BUILTIN or path.is_symlink() or path.resolve().parent != self.models.resolve()
                or not re.fullmatch(r'[a-f0-9]{64}-.+\.onnx',path.name)):
            raise ValueError('当前项不能移除')
        if self.confirm('移除存档','仅删除 Prism 中的存档副本？\n'+path.name[65:]):
            path.unlink()
            self.refresh_models()

    def shutdown(self):
        if self.stop.is_set():
            return
        self.stop.set()
        self.cancel.set()
        self.timer.stop()
        self.watch = None
        self.returns.clear()
        self.jobs.clear()
        self.pool.shutdown(wait=True,cancel_futures=True)
        self.close()
