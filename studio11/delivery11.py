"""Prism Studio • local, non-destructive batch delivery.

Capture edits on the GUI thread. A single worker renders via the normal Studio
pipeline and encodes into a private directory on the destination volume. Only
the GUI thread advances the durable queue or publishes a completed file.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import threading
import uuid

import cv2
import numpy as np
import tifffile
from PIL import Image, ImageOps, TiffImagePlugin
from PySide6.QtCore import QObject, QLockFile, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import (QColor, QColorSpace, QDesktopServices, QFont, QFontMetrics,
                           QImage, QPainter)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
    QFileDialog, QFontComboBox, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog,
    QLabel, QLineEdit, QListWidget, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QSplitter, QTabWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)
from library import identity
from rawengine import is_prism_tiff, is_raw
from settings import ExportOptions

FORMATS = {'JPEG': '.jpg', 'PNG': '.png', 'TIFF 8': '.tif', 'TIFF 16': '.tif', 'WebP': '.webp'}
SPACES = {'sRGB': QColorSpace.SRgb, 'Display P3': QColorSpace.DisplayP3,
          'Adobe RGB': QColorSpace.AdobeRgb, 'ProPhoto RGB': QColorSpace.ProPhotoRgb}
SIZES = ('原始尺寸', '长边', '短边', '宽度', '高度', '适合矩形', '居中裁满', '印刷适合 (mm)', '印刷裁满 (mm)')
SHARPEN = {'关闭': (0, 0), '屏幕 · 低': (.55, .4), '屏幕 · 标准': (.65, .8),
           '屏幕 · 高': (.8, 1.2), '光面纸': (1.1, 1), '哑光纸': (1.5, 1.25)}
POLICY = ('自动编号', '跳过重名', '重名报错')
METADATA = ('拍摄参数与版权', '仅作者和版权', '不复制')
ANCHORS = ('左上', '上中', '右上', '左中', '中心', '右中', '左下', '下中', '右下')
TEMPLATE = re.compile(r'\{(name|folder|date|spec|variant|ext|stars|frame|seq(?::0?[1-9])?)\}')
INVALID = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
DEVICE = re.compile(r'^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)', re.I)


@dataclass(frozen=True)
class Spec:
    label: str = '交付'
    format: str = 'JPEG'
    quality: int = 94
    compression: int = 6
    lossless: bool = False
    progressive: bool = True
    size: str = SIZES[0]
    width: int = 2048
    height: int = 1365
    upscale: bool = False
    dpi: int = 300
    sharpen: str = '关闭'
    space: str = 'sRGB'
    embed: bool = True
    profile: str = ''
    metadata: str = METADATA[0]
    gps: bool = False
    author: str = ''
    copyright: str = ''
    text: str = ''
    font: str = ''
    color: str = '#ffffff'
    shadow: bool = True
    logo: str = ''
    anchor: str = '右下'
    opacity: int = 78
    margin: int = 3
    text_size: int = 4
    logo_size: int = 16

    def validate(self):
        if not self.label.strip():
            raise ValueError('请填写规格名称')
        for key, allowed in [(self.format, FORMATS), (self.size, SIZES), (self.sharpen, SHARPEN),
                             (self.space, (*SPACES, '自定 ICC')), (self.metadata, METADATA),
                             (self.anchor, ANCHORS)]:
            if key not in allowed:
                raise ValueError(f'无法识别的选项：{key}')
        for n, low, high in [(self.quality, 1, 100), (self.compression, 0, 9),
                             (self.width, 1, 65535), (self.height, 1, 65535), (self.dpi, 1, 2400),
                             (self.opacity, 1, 100), (self.margin, 0, 40), (self.text_size, 1, 30),
                             (self.logo_size, 1, 100)]:
            if not low <= n <= high:
                raise ValueError(f'参数 {n} 超出范围 {low}–{high}')
        if self.space == '自定 ICC' and not self.profile:
            raise ValueError('请指定目标 RGB ICC 文件')
        if not QColor(self.color).isValid():
            raise ValueError('水印颜色无效')
        if not (self.author + self.copyright).isascii():
            raise ValueError('标准 EXIF 作者 / 版权仅支持 ASCII；中文可用于可见水印')


def selections(host, mode='选中照片'):
    state = host.s
    active = state.get('asset')
    if not active and 0 <= state.get('index', -1) < len(getattr(host, 'paths', [])):
        active = host.paths[state['index']]
    if mode == '当前照片':
        pairs = [(active, None)] if active else []
    elif mode == '整个文件夹':
        pairs = [(p, None) for p in host.paths]
    else:
        pairs = getattr(host, 'selected_variants', None) or [(p, None) for p in host.selected_paths]
        if not pairs and active:
            pairs = [(active, None)]
    current = Path(active).absolute() if active else None
    result = {}
    for path, variant in pairs:
        src = Path(path).absolute()
        if variant is None:
            variant = (getattr(host, 'key', '') or '').partition('::')[2] if src == current else ''
        result[src, variant] = None
    return list(result)


def filename(template, spec, src, variant, seq, stars, frame, date):
    tokens = dict(name=src.stem, folder=src.parent.name, spec=spec.label, date=date,
                  ext=src.suffix[1:], variant=variant or '原片', stars=stars, frame=frame + 1)
    def sub(m):
        key, _, digits = m[1].partition(':')
        return str(seq).zfill(int(digits or '4')) if key == 'seq' else str(tokens[key])
    literals = TEMPLATE.sub('', template)
    if INVALID.search(literals) or '{' in literals or '}' in literals:
        raise ValueError('命名模板含未知占位符或路径字符')
    name = INVALID.sub('_', TEMPLATE.sub(sub, template)).strip(' .')
    if not name or DEVICE.match(name) or len(name.encode('utf-16-le')) > 470:
        raise ValueError('文件名为空、过长或系统保留：' + name)
    return name + FORMATS[spec.format]


def _snapshot(host, src, variant):
    revision = identity(src)
    key = revision + ('::' + variant if variant else '')
    active = host.s.get('asset')
    same_file = active and Path(active).absolute() == src
    active_key = getattr(host, 'key', None)
    if same_file and getattr(host, 'source_key', None) not in (None, revision):
        raise ValueError('当前原片已改变，请重新打开：' + src.name)
    if key == active_key or (same_file and not active_key and variant == getattr(host, 'variant_id', '')):
        return revision, host.values, host.s.get('frame', 0), host.s.get('rating', 0)
    values, _, _, stars, _ = host.store.read(key)
    return revision, values, 0, stars


def capture(host, pairs, specs, folder, template='{name}-{spec}', policy=POLICY[0], start=1):
    """Snapshot recipes and physical revisions. Never touch the host in the worker."""
    root = Path(folder).expanduser()
    if not root.is_absolute() or (root.exists() and not root.is_dir()):
        raise ValueError('请指定有效的绝对输出目录')
    if not pairs or not specs or policy not in POLICY:
        raise ValueError('请选择照片、交付规格及重名策略')
    for spec in specs:
        spec.validate()
    date = datetime.now().strftime('%Y%m%d')
    jobs = []
    for seq, (src, variant) in enumerate(pairs, start):
        revision, values, frame, stars = _snapshot(host, src, variant)
        for spec in specs:
            name = filename(template, spec, src, variant, seq, stars, frame, date)
            jobs.append(dict(src=str(src), revision=revision, variant=variant, frame=frame,
                             recipe=tuple(values), spec=asdict(spec), dest=str(root / name), policy=policy))
    return jobs


def geometry(w, h, spec):
    mode = SIZES.index(spec.size)
    x, y = spec.width, spec.height
    if mode >= 7:
        x, y = [max(1, round(n * spec.dpi / 25.4)) for n in (x, y)]
    if mode in (6, 8):
        cw, ch = min(w, max(1, round(h*x/y))), min(h, max(1, round(w*y/x)))
        if not spec.upscale and (cw < x or ch < y):
            raise ValueError('裁满目标尺寸需要放大，请启用允许放大或减小目标')
        size = x, y
    else:
        cw, ch = w, h
        factor = {0: 1, 1: x/max(w, h), 2: x/min(w, h), 3: x/w, 4: y/h}.get(mode, min(x/w, y/h))
        if not spec.upscale:
            factor = min(1, factor)
        size = max(1, round(w*factor)), max(1, round(h*factor))
    if max(size) > 65535 or size[0]*size[1] > 150_000_000:
        raise ValueError('目标尺寸过大（最长边 65535，最多 1.5 亿像素）')
    return ((w-cw)//2, (h-ch)//2, cw, ch), size


def resize_and_sharpen(image, spec):
    h, w = image.shape[:2]
    (l, t, cw, ch), size = geometry(w, h, spec)
    image = image[t:t+ch, l:l+cw]
    if size != (cw, ch):
        if image.dtype == np.uint8:
            # Pillow resamples RGBA in premultiplied alpha.
            image = np.array(Image.fromarray(image).resize(size, Image.Resampling.LANCZOS, reducing_gap=2))
        else:
            method = cv2.INTER_AREA if size[0] < cw else cv2.INTER_LANCZOS4
            image = cv2.resize(image, size, interpolation=method)
    sigma, amount = SHARPEN[spec.sharpen]
    if amount:
        if '纸' in spec.sharpen:
            sigma *= min(2, max(.5, spec.dpi/300))
        rgb = image[..., :3]
        blurred = cv2.GaussianBlur(rgb, (0, 0), sigma)
        image[..., :3] = cv2.addWeighted(rgb, 1+amount, blurred, -amount, 0)
    return image


def watermark(image, spec):
    """Draw a combined lockup on a small ROI, retaining 16-bit destination precision."""
    if not (spec.logo or spec.text):
        return
    h, w = image.shape[:2]
    edge = min(w, h)
    pad = round(spec.margin * edge / 100)
    limit = max(1, w - 2*pad), max(1, h - 2*pad)
    logo = None
    lw = lh = tw = th = gap = 0
    if spec.logo:
        with Image.open(spec.logo) as im:
            rgba = ImageOps.exif_transpose(im).convert('RGBA')
            rgba.thumbnail((min(limit[0], max(1, round(w*spec.logo_size/100))),
                            max(1, limit[1]//2) if spec.text else limit[1]), Image.Resampling.LANCZOS)
            lw, lh = rgba.size
            logo = QImage(rgba.tobytes(), lw, lh, 4*lw, QImage.Format_RGBA8888).copy()
    if spec.text:
        if QApplication.instance() is None:
            raise RuntimeError('文字水印需要 QApplication')
        font = QFont(spec.font) if spec.font else QFont()
        font.setPixelSize(max(1, round(edge*spec.text_size/100)))
        for _ in range(3):
            metrics = QFontMetrics(font)
            bounds = metrics.boundingRect(spec.text)
            tw, th = bounds.width()+4, bounds.height()+4
            scale = min(limit[0]/tw, (limit[1]-lh)/th)
            if scale >= 1:
                break
            font.setPixelSize(max(1, int(font.pixelSize()*scale)))
        if th+lh > limit[1] or tw > limit[0]:
            raise ValueError('画幅太小或水印文字过长，请调整文字或边距')
        if logo:
            gap = min(round(th*.25), limit[1]-th-lh)
    bw, bh = max(lw, tw), lh+gap+th
    row, col = divmod(ANCHORS.index(spec.anchor), 3)
    x = (pad, (w-bw)//2, w-bw-pad)[col]
    y = (pad, (h-bh)//2, h-bh-pad)[row]
    roi = image[y:y+bh, x:x+bw]
    buf = cv2.cvtColor(roi, cv2.COLOR_RGB2RGBA) if roi.shape[2] == 3 else roi.copy()
    fmt = QImage.Format_RGBA64 if buf.dtype == np.uint16 else QImage.Format_RGBA8888
    canvas = QImage(buf.data, bw, bh, buf.strides[0], fmt)
    painter = QPainter(canvas)
    try:
        painter.setOpacity(spec.opacity/100)
        if logo:
            painter.drawImage((bw-lw)//2, 0, logo)
        if spec.text:
            painter.setFont(font)
            tx, ty = (bw-tw)//2+1-bounds.left(), lh+gap+1-bounds.top()
            if spec.shadow:
                painter.setPen(QColor(0, 0, 0, 175))
                painter.drawText(tx+1, ty+1, spec.text)
            painter.setPen(QColor(spec.color))
            painter.drawText(tx, ty, spec.text)
    finally:
        painter.end()
    roi[:] = np.frombuffer(canvas.constBits(), buf.dtype).reshape(buf.shape)[..., :roi.shape[2]]


def convert_space(image, source, target):
    if not source.isValid() or not target.isValid() or target.colorModel() != QColorSpace.ColorModel.Rgb:
        raise ValueError('ICC 无效或并非受支持的 RGB 配置文件')
    if source == target:
        return
    # Qt's RGB transforms support RGBA64. Work in slabs to avoid a second
    # full-resolution four-channel image (and never quantize TIFF to 8 bits).
    fmt = QImage.Format_RGBA64 if image.dtype == np.uint16 else QImage.Format_RGBA8888
    for start in range(0, len(image), 256):
        block = image[start:start+256]
        buf = cv2.cvtColor(block, cv2.COLOR_RGB2RGBA) if block.shape[2] == 3 else np.ascontiguousarray(block)
        im = QImage(buf.data, buf.shape[1], len(buf), buf.strides[0], fmt)
        im.setColorSpace(source)
        out = im.convertedToColorSpace(target)
        if out.isNull() or out.format() != fmt:
            raise ValueError('无法完成 RGB ICC 转换')
        block[:] = np.frombuffer(out.constBits(), buf.dtype).reshape(buf.shape)[..., :block.shape[2]]


def metadata(src, spec, size):
    """Rebuild known EXIF fields; never transfer private blobs, thumbnails or orientation."""
    result = Image.Exif()
    notes = []
    if spec.metadata != METADATA[2]:
        try:
            with open(src, 'rb') as f:
                if is_raw(src) and f.read(2) in (b'II', b'MM'):
                    f.seek(0)
                    ex = Image.Exif()
                    ex.load_from_fp(f)
                else:
                    f.seek(0)
                    pic = Image.open(f)
                    ex = pic.getexif()
                for tag in (315, 33432):
                    if tag in ex:
                        result[tag] = ex[tag]
                if spec.metadata == METADATA[0]:
                    for tag in (271, 272, 306):
                        if tag in ex:
                            result[tag] = ex[tag]
                    camera = ex.get_ifd(34665) if 34665 in ex else ex
                    keep = (33434, 33437, 34850, 34855, 36867, 36868, 36880, 36881, 36882,
                            37377, 37378, 37379, 37380, 37381, 37383, 37384, 37385, 37386,
                            37520, 37521, 37522, 41986, 41987, 41988, 41989, 42034, 42035, 42036)
                    fields = {k: camera[k] for k in keep if k in camera}
                    if fields:
                        fields.update({40962: size[0], 40963: size[1], 40961: 1 if spec.space == 'sRGB' else 65535})
                        result[34665] = fields
                    if spec.gps and 34853 in ex:
                        gps = ex.get_ifd(34853)
                        if gps:
                            result[34853] = dict(gps)
                        else:
                            notes.append('GPS 读取失败')
        except (OSError, ValueError, TypeError, KeyError, SyntaxError, IndexError) as exc:
            notes.append('无法完整读取拍摄信息：' + str(exc))
    if spec.author:
        result[315] = spec.author
    if spec.copyright:
        result[33432] = spec.copyright
    result[282] = result[283] = TiffImagePlugin.IFDRational(spec.dpi)
    result[296] = 2
    return result, notes


def save_tiff(path, image, exif, icc, space):
    # Pillow's IFD serializer handles nested GPS/Exif offsets. Write the actual
    # uint16 pixels ourselves because Pillow RGB images have only eight bits.
    h, w, channels = image.shape
    bits = image.itemsize * 8
    ifd = TiffImagePlugin.ImageFileDirectory_v2(prefix=b'II')
    ifd.update(exif)
    ifd.update({256: w, 257: h, 258: (bits,)*channels, 259: 1, 262: 2, 273: (0,),
                277: channels, 278: h, 279: (image.nbytes,), 284: 1})
    if channels == 4:
        ifd[338] = (2,)
    if icc:
        ifd[34675] = icc
    if bits == 16 and channels == 3 and space == 'sRGB':
        ifd[305] = 'Prism 11 Studio'
    with open(path, 'wb') as f:
        ifd.save(f)
        for start in range(0, h, 256):
            f.write(image[start:start+256].astype(image.dtype.newbyteorder('<'), copy=False).tobytes())


def encode(src, intermediate, path, spec, checkpoint):
    srgb = QColorSpace(QColorSpace.SRgb)
    source = srgb
    if intermediate.suffix == '.tif':
        image = tifffile.imread(intermediate)
        if image.dtype != np.uint16 or image.ndim != 3 or image.shape[-1] != 3:
            raise ValueError('显影结果并非 RGB 16 位 TIFF')
    else:
        with Image.open(intermediate) as im:
            image = np.array(im.convert('RGBA' if im.has_transparency_data else 'RGB'))
            if im.info.get('icc_profile'):
                source = QColorSpace.fromIccProfile(im.info['icc_profile'])
    if spec.space == '自定 ICC':
        target = QColorSpace.fromIccProfile(Path(spec.profile).read_bytes())
    else:
        target = QColorSpace(SPACES[spec.space])
    convert_space(image, source, srgb)
    image = resize_and_sharpen(image, spec)
    h, w = image.shape[:2]
    checkpoint('水印与色彩管理')
    watermark(image, spec)
    if spec.format == 'JPEG' and image.shape[-1] == 4:
        rgba = Image.fromarray(image)
        mat = Image.new('RGB', rgba.size, 'white')
        mat.paste(rgba, mask=rgba.getchannel('A'))
        image = np.array(mat)
    convert_space(image, srgb, target)
    icc = bytes(target.iccProfile()) if spec.embed else None
    exif, notes = metadata(src, spec, (w, h))
    checkpoint('编码文件')
    if spec.format.startswith('TIFF'):
        if spec.format == 'TIFF 16' and image.dtype == np.uint8:
            image = image.astype(np.uint16)*257
            notes.append('8 位显影结果扩展为 16 位容器')
        save_tiff(path, image, exif, icc, spec.space)
    else:
        options = dict(dpi=(spec.dpi, spec.dpi), exif=exif.tobytes())
        if icc:
            options['icc_profile'] = icc
        if spec.format == 'JPEG':
            options.update(quality=spec.quality, subsampling=0, progressive=spec.progressive)
        elif spec.format == 'PNG':
            options.update(compress_level=spec.compression)
        elif spec.format == 'WebP':
            options.update(quality=spec.quality, lossless=spec.lossless, exact=True)
        Image.fromarray(image).save(path, **options)
    return ' · '.join([f'{w} × {h}', f'{path.stat().st_size / 1024:,.0f} KB', *notes])


class Interrupted(Exception):
    pass


def render_source(*args):
    # In the packaged app the entry point already owns the Studio module.
    renderer = getattr(sys.modules.get('__main__'), 'export_snapshot', None)
    if renderer is None:
        from main import export_snapshot as renderer
    renderer(*args)


def _folder(job):
    return Path(job['dest']).parent / ('.prism11-' + uuid.UUID(job['token']).hex)


def _output(job):
    return _folder(job) / ('ready' + Path(job['dest']).suffix)


def _clean(job):
    # Only our token-specific staging directory; never follow junctions.
    folder = _folder(job)
    if folder.is_dir() and not folder.is_symlink() and not folder.is_junction():
        shutil.rmtree(folder)


def _render(job, renderer, checkpoint):
    src = Path(job['src'])
    spec = Spec(**job['spec'])
    spec.validate()
    if identity(src) != job['revision']:
        raise ValueError('原片已改变，请重新加入队列')
    folder = _folder(job)
    folder.mkdir(parents=True)
    deep = spec.format == 'TIFF 16' and (is_raw(src) or is_prism_tiff(src))
    temp = folder / ('develop.tif' if deep else 'develop.png')
    checkpoint('全尺寸显影')
    renderer(str(src), job['frame'], tuple(job['recipe']), str(temp), job['revision'],
             ExportOptions(compression=1))
    checkpoint('尺寸与输出锐化')
    detail = encode(src, temp, _output(job), spec, checkpoint)
    if identity(src) != job['revision']:
        raise ValueError('显影期间原片已改变，请重新加入队列')
    checkpoint('等待写入')
    return detail


def _publish(temp, destination):
    """Atomic create, never replace an original or a concurrently created file."""
    if os.name == 'nt':
        os.rename(temp, destination)  # Windows refuses to replace existing targets.
    else:
        os.link(temp, destination)


def _fingerprint(path):
    stat = path.stat()
    return f'{stat.st_dev}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}'


class DeliveryQueue(QObject):
    changed = Signal()
    row_changed = Signal(int)
    error = Signal(str)
    stage = Signal(str, str)

    def __init__(self, directory, renderer=render_source, parent=None):
        super().__init__(parent)
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self.lock = QLockFile(str(directory/'delivery11.lock'))
        if not self.lock.tryLock(0):
            raise RuntimeError('交付队列被占用或数据目录不可写')
        self.db = sqlite3.connect(directory/'delivery11.sqlite', timeout=1)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS jobs (
              id INTEGER PRIMARY KEY, token TEXT UNIQUE, payload TEXT, state TEXT,
              detail TEXT DEFAULT '', output TEXT DEFAULT '', stamp TEXT DEFAULT '');
            CREATE INDEX IF NOT EXISTS queue_order ON jobs(state, id);
            CREATE TABLE IF NOT EXISTS presets (name TEXT PRIMARY KEY, value TEXT);
        ''')
        self.renderer = renderer
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='PrismDelivery')
        self.active = self.future = None
        self.aborted = threading.Event()
        self.gate = threading.Event()
        self.paused = False
        self.closed = False
        self.timer = QTimer(self, interval=75)
        self.timer.timeout.connect(self._tick)
        # Unfinished work is visible on launch. Do not silently write to a
        # removable or network volume until the user confirms with Continue.
        for job in self.rows():
            if job['state'] in ('running', 'publishing', 'canceling'):
                state = 'canceled' if job['state'] == 'canceling' else 'pending'
                detail = '上次中断，等待继续'
                if job['state'] == 'publishing':
                    path = Path(job['output'])
                    if path.is_file() and _fingerprint(path) == job['stamp']:
                        state, detail = 'done', job['detail']
                    elif not _output(job).is_file():
                        state, detail = 'failed', '写入中断，请先检查目标文件再重试'
                try:
                    _clean(job)
                except OSError as exc:
                    detail += f' · 清理失败：{exc}'
                self._set(job, state, detail, job['output'] if state == 'done' else '')
            else:
                state = job['state']
            self.paused |= state == 'pending'
        if not self.paused:
            self.gate.set()

    def rows(self, job_id=None):
        cursor = (self.db.execute('SELECT * FROM jobs ORDER BY id') if job_id is None else
                  self.db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)))
        return [dict(**json.loads(r['payload']), **{k: r[k] for k in r.keys() if k != 'payload'})
                for r in cursor]

    def counts(self):
        return dict(self.db.execute('SELECT state, COUNT(*) FROM jobs GROUP BY state'))

    def save_preset(self, name, data):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO presets VALUES (?,?)',
                            (name, json.dumps(data, ensure_ascii=False)))

    def delete_preset(self, name):
        with self.db:
            self.db.execute('DELETE FROM presets WHERE name=?', (name,))

    def presets(self):
        return {name: json.loads(data) for name, data in self.db.execute('SELECT * FROM presets ORDER BY name')}

    def _set(self, job, state, detail='', output='', stamp=''):
        with self.db:
            self.db.execute('UPDATE jobs SET state=?,detail=?,output=?,stamp=? WHERE id=?',
                            (state, detail, str(output), stamp, job['id']))

    def enqueue(self, jobs):
        with self.db:
            self.db.executemany("INSERT INTO jobs(token,payload,state) VALUES(?,?,'pending')",
                                ((uuid.uuid4().hex, json.dumps(job, ensure_ascii=False, allow_nan=False)) for job in jobs))
        if not self.paused:
            self.timer.start()
        self.changed.emit()

    def pause(self):
        self.paused = True
        self.gate.clear()
        self.changed.emit()

    def resume(self):
        self.paused = False
        self.gate.set()
        self.timer.start()
        self.changed.emit()

    def cancel(self, ids=None):
        with self.db:
            for job in self.rows():
                if ids is not None and job['id'] not in ids:
                    continue
                if job['state'] == 'pending':
                    self.db.execute("UPDATE jobs SET state='canceled' WHERE id=?", (job['id'],))
                elif job['state'] == 'running':
                    self.db.execute("UPDATE jobs SET state='canceling' WHERE id=?", (job['id'],))
                    self.aborted.set()
                    self.gate.set()
        self.changed.emit()

    def retry(self, ids=None):
        with self.db:
            for job in self.rows():
                if job['state'] in ('failed', 'canceled', 'skipped') and (ids is None or job['id'] in ids):
                    self.db.execute("UPDATE jobs SET state='pending',token=?,detail='',output='',stamp='' WHERE id=?",
                                    (uuid.uuid4().hex, job['id']))
        if not self.paused:
            self.timer.start()
        self.changed.emit()

    def clear_finished(self):
        with self.db:
            self.db.execute("DELETE FROM jobs WHERE state IN ('done','skipped','canceled')")
        self.changed.emit()

    def _checkpoint(self, message):
        self.gate.wait()
        if self.aborted.is_set():
            raise Interrupted()
        self.stage.emit(self.active['token'], message)

    def _commit(self, job, detail):
        temp = _output(job)
        stamp = _fingerprint(temp)
        base = Path(job['dest'])
        for n in range(100000):
            path = base if not n else base.with_name(f'{base.stem} ({n}){base.suffix}')
            if not os.path.lexists(path):
                self._set(job, 'publishing', detail, path, stamp)
                try:
                    _publish(temp, path)
                except FileExistsError:
                    pass  # Handle a concurrent writer exactly like a pre-existing target.
                else:
                    self._set(job, 'done', detail, path)
                    return
            if job['policy'] == POLICY[1]:
                self._set(job, 'skipped', '文件已存在')
                return
            if job['policy'] != POLICY[0]:
                raise FileExistsError(f'文件已存在：{path}')
        raise FileExistsError('同名文件过多')

    def _finish(self):
        job = self.active
        try:
            if self.aborted.is_set():
                self._set(job, 'canceled' if not self.closed or self.cancel_on_exit else 'pending')
            else:
                self._commit(job, self.future.result())
        except sqlite3.Error:
            raise
        except Exception as exc:
            self._set(job, 'failed', str(exc) or type(exc).__name__)
        finally:
            self.active = self.future = None
            try:
                _clean(job)
            except OSError as exc:
                self.error.emit(f'临时目录未清理：{exc}')
        if not self.closed:
            self.row_changed.emit(job['id'])

    def _tick(self):
        try:
            if self.future is not None:
                if not self.future.done() or (self.paused and not self.aborted.is_set()):
                    return
                self._finish()
            if self.paused:
                self.timer.stop()
                return
            row = self.db.execute("SELECT id,token,payload FROM jobs WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
            if not row:
                self.timer.stop()
                return
            job = dict(id=row['id'], token=row['token'], **json.loads(row['payload']))
            path = Path(job['dest'])
            if os.path.lexists(path) and job['policy'] != POLICY[0]:
                self._set(job, 'skipped' if job['policy'] == POLICY[1] else 'failed', '文件已存在')
            else:
                self._set(job, 'running')
                self.active = job
                self.aborted.clear()
                self.gate.set()
                self.future = self.pool.submit(_render, job, self.renderer, self._checkpoint)
            self.row_changed.emit(job['id'])
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.timer.stop()
            self.paused = True
            self.error.emit(f'队列暂停，检查数据目录后重启：{exc}')

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.cancel_on_exit = self.aborted.is_set()
        self.aborted.set()
        self.gate.set()
        self.pool.shutdown(wait=True)
        try:
            if self.active:
                self._finish()
        finally:
            self.db.close()
            self.lock.unlock()


BUILTINS = {
    '原尺寸  /  精细 JPEG': [Spec()],
    '网络  /  轻量分享': [Spec(label='Web', quality=84, size='长边', width=2048,
                             dpi=96, sharpen='屏幕 · 标准', metadata='不复制')],
    '印刷  /  A4 横幅': [Spec(label='A4', format='TIFF 16', size='印刷适合 (mm)', width=297,
                            height=210, sharpen='光面纸', space='Adobe RGB')],
    '双份  /  母版与预览': [Spec(label='Master', format='TIFF 16'),
                           Spec(label='Proof', size='长边', width=1600, quality=85,
                                sharpen='屏幕 · 低', metadata='仅作者和版权')],
}
STATES = dict(pending='等待', running='处理中', publishing='写入中', canceling='取消中',
              done='已完成', failed='失败', skipped='已跳过', canceled='已取消')


def _button(label, func, tip=''):
    button = QPushButton(label)
    button.setAutoDefault(False)
    button.clicked.connect(lambda checked=False: func())
    if tip:
        button.setToolTip(tip)
    return button


def _line(*widgets):
    box = QHBoxLayout()
    box.setSpacing(6)
    for item in widgets:
        if item is None:
            box.addStretch()
        else:
            box.addWidget(QLabel(item) if isinstance(item, str) else item)
    return box


def _choices(items):
    widget = QComboBox()
    widget.addItems(list(items))
    return widget


def _number(lo, hi, value=1):
    widget = QSpinBox()
    widget.setRange(lo, hi)
    widget.setValue(value)
    return widget


def _label(text=''):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setMinimumWidth(1)
    return label


class Panel(QDialog):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.queue = DeliveryQueue(host.data_dir, parent=self)
        self.setWindowTitle('批量交付   /   Prism 11')
        self.resize(1170, 680)
        self.fields = {}
        self.specs = []
        self.index = -1
        self.loading = False
        self.items = {}
        self.pairs = []
        self.output_paths = {}
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        layout.addWidget(split, 1)
        left = QScrollArea()
        left.setWidgetResizable(True)
        left.setMinimumWidth(310)
        panel = QWidget()
        left.setWidget(panel)
        split.addWidget(left)
        self._editor(QVBoxLayout(panel))
        right = QWidget()
        split.addWidget(right)
        self._delivery(QVBoxLayout(right))
        split.setSizes([408, 740])
        self.note = _label('队列在关闭面板后继续处理。退出程序后，下次在这里点「继续」恢复。')
        layout.addLayout(_line(self.note, _button('隐藏面板', self.hide)))
        self.queue.changed.connect(self._update_queue)
        self.queue.row_changed.connect(self._update_queue)
        self.queue.error.connect(self.note.setText)
        self.queue.stage.connect(self._stage, Qt.QueuedConnection)
        self._preset_names()
        self._load_preset()
        self.refresh()
        self._update_queue()
        if self.queue.paused:
            self.note.setText('已恢复上次未完成的任务。确认原片与输出盘在线，点「继续」重新显影。')

    def _editor(self, layout):
        self.preset = QComboBox()
        self.preset.setMinimumContentsLength(10)
        self.preset.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.preset.activated.connect(self._load_preset)
        layout.addLayout(_line('预设', self.preset, _button('另存为', self._save_as),
                               _button('删除', self._delete_preset)))
        self.variants = QComboBox()
        self.variants.setMinimumContentsLength(10)
        self.variants.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.variants.currentIndexChanged.connect(self._switch)
        layout.addLayout(_line('规格', self.variants, _button('＋ 复制', self._add_spec),
                               _button('移除', self._remove_spec)))
        self.fields['label'] = QLineEdit()
        self.fields['label'].setMaxLength(60)
        self.fields['label'].textChanged.connect(self._label_changed)
        layout.addLayout(_line('规格名', self.fields['label']))
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)

        def tab(title):
            page = QWidget()
            tabs.addTab(page, title)
            form = QFormLayout(page)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            form.setVerticalSpacing(8)
            return form

        def field(name, title, widget, action=None):
            self.fields[name] = widget
            if isinstance(widget, QLineEdit):
                widget.setMaxLength(1024)
            if action:
                form.addRow(title, _line(widget, _button('选择', action)))
            else:
                form.addRow(title, widget)

        form = tab('文件')
        field('format', '文件格式', _choices(FORMATS))
        field('quality', '品质', _number(1, 100))
        field('progressive', '', QCheckBox('渐进式 JPEG  ·  4:4:4'))
        field('compression', 'PNG 压缩', _number(0, 9))
        field('lossless', '', QCheckBox('WebP 无损编码'))
        field('space', '目标色域', _choices((*SPACES, '自定 ICC')))
        field('profile', 'RGB ICC', QLineEdit(), lambda: self._file('profile', 'RGB ICC (*.icc *.icm)'))
        field('embed', '', QCheckBox('嵌入目标 ICC'))
        form.addRow(_label('RAW / Prism 16 位 TIFF 可输出真 16 位母版。普通照片沿用 8 位显影精度。JPEG 将透明区合成到白底。'))
        form.addRow(_label('显影结果不含配置时按 sRGB 处理。未嵌入 ICC 的广色域文件可能在其他软件中偏色。'))
        form = tab('尺寸')
        field('size', '适配方式', _choices(SIZES))
        field('width', '宽 / 边长', _number(1, 65535))
        field('height', '高度', _number(1, 65535))
        field('upscale', '', QCheckBox('允许放大'))
        field('dpi', '打印 DPI', _number(1, 2400))
        field('sharpen', '输出锐化', _choices(SHARPEN))
        self.paper = _label()
        form.addRow(self.paper)
        form.addRow(_label('适合：保留比例，尺寸不超过边界。裁满：居中裁切，像素精确匹配。未勾选放大时，无法裁满的照片将报错。'))
        form = tab('元数据')
        field('metadata', '原片 EXIF', _choices(METADATA))
        field('gps', '', QCheckBox('保留 GPS 位置（公开请关闭）'))
        field('author', '作者', QLineEdit())
        field('copyright', '版权', QLineEdit())
        form.addRow(_label('新作者 / 版权仅用 ASCII，留空不改写。仅复制可读的标准拍摄信息；不复制厂商私有数据、序列号、缩略图、XMP 或 IPTC。部分 RAW 可能无可读 EXIF。'))
        form = tab('水印')
        field('text', '文字', QLineEdit())
        self.fields['text'].setPlaceholderText('留空关闭文字水印')
        field('font', '字体', QFontComboBox())
        self.fields['font'].setMaximumWidth(230)
        field('text_size', '字号', _number(1, 30))
        self.fields['text_size'].setSuffix(' % 短边')
        field('color', '文字颜色', QLineEdit(), self._color)
        field('shadow', '', QCheckBox('柔和阴影'))
        field('logo', 'Logo', QLineEdit(), lambda: self._file('logo', '图像 (*.png *.jpg *.webp *.tif *.bmp)'))
        self.fields['logo'].setClearButtonEnabled(True)
        self.fields['logo'].setPlaceholderText('可叠加透明 PNG')
        field('logo_size', '标志限宽', _number(1, 100))
        self.fields['logo_size'].setSuffix(' % 图宽')
        field('anchor', '锚点', _choices(ANCHORS))
        field('margin', '边距', _number(0, 40))
        self.fields['margin'].setSuffix(' % 短边')
        field('opacity', '不透明度', _number(1, 100))
        self.fields['opacity'].setSuffix(' %')
        for key in ('format', 'size', 'space', 'metadata'):
            self.fields[key].currentIndexChanged.connect(self._controls)
        for key in ('width', 'height', 'dpi'):
            self.fields[key].valueChanged.connect(self._controls)

    def _delivery(self, layout):
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(8)
        self.source = _choices(('选中照片', '当前照片', '整个文件夹'))
        self.source.currentIndexChanged.connect(self.refresh)
        self.count = QLabel()
        layout.addLayout(_line('来源', self.source, self.count, None,
                               _button('刷新', self.refresh), _button('图库选片', lambda: self.host.openTool('catalog'))))
        self.folder = QLineEdit()
        self.folder.setPlaceholderText('选择交付文件夹')
        self.folder.textChanged.connect(self._preview)
        layout.addLayout(_line('目录', self.folder, _button('浏览…', self._browse),
                               _button('打开', self._open_folder)))
        self.template = QLineEdit('{name}-{spec}')
        self.template.textChanged.connect(self._preview)
        self.start = _number(1, 99999999)
        self.start.valueChanged.connect(self._preview)
        self.policy = _choices(POLICY)
        layout.addLayout(_line('命名', self.template, '起号', self.start, self.policy))
        self.tokens = _choices(('插入变量…', '{name}', '{seq:04}', '{spec}', '{date}', '{variant}',
                                '{folder}', '{stars}', '{frame}', '{ext}'))
        self.tokens.activated.connect(self._insert)
        self.tokens.setToolTip('date 为交付日期；seq 为照片序号，同一照片的不同规格共用序号；ext 为原始扩展名。')
        self.example = _label()
        self.enqueue_button = _button('加入队列', self.enqueue)
        self.enqueue_button.setProperty('primary', True)
        layout.addLayout(_line(self.tokens, self.example, self.enqueue_button))
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setUniformRowHeights(True)
        self.table.setHeaderLabels(['原片', '规格', '状态', '目标文件', '结果 / 原因'])
        self.table.header().setSectionResizeMode(QHeaderView.Interactive)
        for i, width in enumerate((120, 85, 81, 165, 175)):
            self.table.setColumnWidth(i, width)
        self.table.itemDoubleClicked.connect(self._reveal)
        self.table.setToolTip('双击打开目标目录；按住 Ctrl 或 Shift 多选任务')
        layout.addWidget(self.table, 1)
        self.summary = _label()
        self.progress = QProgressBar()
        self.progress.setMinimumWidth(100)
        layout.addLayout(_line(self.summary, self.progress))
        self.pause_button = _button('暂停', self._toggle, '在当前渲染或编码阶段结束后暂停')
        layout.addLayout(_line(self.pause_button, _button('取消选中', self._cancel_selected),
                               _button('全部取消', self._cancel_all),
                               _button('重试选中', self._retry_selected),
                               _button('重试失败', self._retry_failed), None,
                               _button('清理记录', self.queue.clear_finished, '只清除完成、取消和跳过的记录；保留失败项和文件')))

    def _controls(self):
        if self.loading:
            return
        f = self.fields
        fmt = f['format'].currentText()
        f['quality'].setEnabled(fmt in ('JPEG', 'WebP'))
        f['progressive'].setEnabled(fmt == 'JPEG')
        f['lossless'].setEnabled(fmt == 'WebP')
        f['compression'].setEnabled(fmt == 'PNG')
        f['profile'].setEnabled(f['space'].currentText() == '自定 ICC')
        f['gps'].setEnabled(f['metadata'].currentText() == METADATA[0])
        mode = f['size'].currentIndex()
        f['width'].setEnabled(mode not in (0, 4))
        f['height'].setEnabled(mode >= 4)
        f['upscale'].setEnabled(mode != 0)
        for key in ('width', 'height'):
            f[key].setSuffix(' mm' if mode >= 7 else ' px')
        if mode >= 7:
            w, h = [max(1, round(f[k].value()*f['dpi'].value()/25.4)) for k in ('width', 'height')]
            self.paper.setText(f'印刷边界  ·  {w:,} × {h:,} 像素')
        else:
            self.paper.setText('像素模式下，DPI 仅改变打印密度标记，不重采样。')
        self._preview()

    def _file(self, key, types):
        path, _ = QFileDialog.getOpenFileName(self, '选择文件', self.fields[key].text(), types)
        if path:
            self.fields[key].setText(path)
            if key == 'profile':
                self.fields['space'].setCurrentText('自定 ICC')

    def _color(self):
        color = QColorDialog.getColor(QColor(self.fields['color'].text()), self)
        if color.isValid():
            self.fields['color'].setText(color.name())

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, '交付目录', self.folder.text())
        if path:
            self.folder.setText(path)

    def _open_folder(self, folder=None):
        folder = folder or self.folder.text().strip()
        if not folder or not Path(folder).is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self.note.setText('无法打开目录；尚不存在的目录将在首次交付时创建。')

    def _reveal(self, item, column):
        self._open_folder(self.output_paths[item.data(0, Qt.UserRole)].parent)

    def _insert(self, index):
        if index:
            self.template.insert(self.tokens.itemText(index))
            self.tokens.setCurrentIndex(0)
            self.template.setFocus()

    def _spec(self):
        values = {}
        for key, field in self.fields.items():
            if isinstance(field, QFontComboBox):
                values[key] = field.currentFont().family()
            elif isinstance(field, QComboBox):
                values[key] = field.currentText()
            elif isinstance(field, QSpinBox):
                values[key] = field.value()
            elif isinstance(field, QCheckBox):
                values[key] = field.isChecked()
            else:
                values[key] = field.text().strip()
        return Spec(**values)

    def _switch(self, index):
        if self.loading or index < 0:
            return
        if self.index >= 0:
            self.specs[self.index] = self._spec()
        self.loading = True
        self.index = index
        for key, value in asdict(self.specs[index]).items():
            field = self.fields[key]
            if isinstance(field, QFontComboBox):
                field.setCurrentFont(QFont(value) if value else QApplication.font())
            elif isinstance(field, QComboBox):
                field.setCurrentText(value)
            elif isinstance(field, QSpinBox):
                field.setValue(value)
            elif isinstance(field, QCheckBox):
                field.setChecked(value)
            else:
                field.setText(value)
        self.loading = False
        self._controls()

    def _set_specs(self, specs, index=0):
        self.loading = True
        self.index = -1
        self.specs = list(specs)
        self.variants.clear()
        self.variants.addItems([s.label for s in specs])
        self.variants.setCurrentIndex(index)
        self.loading = False
        self._switch(index)

    def _label_changed(self, value):
        if not self.loading and self.index >= 0:
            self.variants.setItemText(self.index, value)
            self._preview()

    def _add_spec(self):
        self.specs[self.index] = self._spec()
        extra = replace(self.specs[self.index], label=f'规格 {len(self.specs)+1}')
        self._set_specs([*self.specs, extra], len(self.specs))

    def _remove_spec(self):
        if len(self.specs) == 1:
            self.note.setText('请至少保留一项交付规格。')
            return
        del self.specs[self.index]
        self._set_specs(self.specs, min(self.index, len(self.specs)-1))

    def _preset_names(self, selected=None):
        self.saved = self.queue.presets()
        self.preset.clear()
        self.preset.addItems([*BUILTINS, *self.saved])
        if selected:
            self.preset.setCurrentText(selected)

    def _load_preset(self):
        name = self.preset.currentText()
        if name in BUILTINS:
            self._set_specs(BUILTINS[name])
            self.template.setText('{name}-{spec}')
            self.policy.setCurrentIndex(0)
            self.start.setValue(1)
        else:
            data = self.saved[name]
            self._set_specs([Spec(**s) for s in data['specs']])
            self.template.setText(data['template'])
            self.folder.setText(data['folder'])
            self.policy.setCurrentText(data['policy'])
            self.start.setValue(data['start'])
        self.note.setText('已载入预设：' + name)

    def save_preset(self, name):
        name = name.strip()
        if not name or name in BUILTINS:
            raise ValueError('请填写非内置的预设名')
        self.specs[self.index] = self._spec()
        for s in self.specs:
            s.validate()
            filename(self.template.text(), s, Path('sample.png'), '', self.start.value(), 0, 0, '20260101')
        self.queue.save_preset(name, dict(specs=[asdict(s) for s in self.specs], template=self.template.text(),
                                          folder=self.folder.text(), policy=self.policy.currentText(), start=self.start.value()))
        self._preset_names(name)
        self.note.setText('已保存交付预设：' + name)

    def _save_as(self):
        name, ok = QInputDialog.getText(self, '保存整组规格和目录', '预设名称')
        if not ok:
            return
        if name.strip() in self.saved and QMessageBox.question(self, '覆盖预设', '替换同名交付预设？') != QMessageBox.Yes:
            return
        try:
            self.save_preset(name)
        except (ValueError, sqlite3.Error) as exc:
            self.note.setText(str(exc))

    def _delete_preset(self):
        name = self.preset.currentText()
        if name in BUILTINS:
            self.note.setText('内置预设不能删除。')
        elif QMessageBox.question(self, '删除预设', f'删除「{name}」？已排队任务不变。') == QMessageBox.Yes:
            self.queue.delete_preset(name)
            self._preset_names()
            self._load_preset()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        self.pairs = selections(self.host, self.source.currentText())
        if self.pairs and not self.folder.text():
            self.folder.setText(str(self.pairs[0][0].parent/'Prism-Delivery'))
        self._preview()

    def _preview(self):
        if self.loading or self.index < 0:
            return
        count = len(self.pairs)*len(self.specs)
        self.count.setText(f'{len(self.pairs)} 张 × {len(self.specs)} 规格')
        self.enqueue_button.setText(f'加入队列  ·  {count}')
        self.enqueue_button.setEnabled(bool(count))
        if not count:
            self.example.setText('在图库选片或打开照片')
            return
        src, variant = self.pairs[0]
        try:
            template = self.template.text()
            stars = frame = 0
            if '{stars}' in template or '{frame}' in template:
                _, _, frame, stars = _snapshot(self.host, src, variant)
            name = filename(template, self._spec(), src, variant, self.start.value(),
                            stars, frame, datetime.now().strftime('%Y%m%d'))
            self.example.setToolTip(name)
            self.example.setText('示例  ' + (name if len(name) <= 32 else name[:15]+'…'+name[-14:]))
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.example.setText(str(exc))
            self.enqueue_button.setEnabled(False)

    def enqueue(self):
        try:
            if selections(self.host, self.source.currentText()) != self.pairs:
                self.refresh()
                self.note.setText('选片已变化，已刷新。请核对来源后再次加入队列。')
                return
            self.specs[self.index] = self._spec()
            jobs = capture(self.host, self.pairs, self.specs, self.folder.text().strip(),
                           self.template.text(), self.policy.currentText(), self.start.value())
            self.queue.enqueue(jobs)
            self.note.setText(f'已加入 {len(jobs)} 个任务；配方已冻结。' +
                              ('当前暂停，请点「继续」。' if self.queue.paused else '双击记录打开目标目录。'))
        except (ValueError, OSError, TypeError, sqlite3.Error) as exc:
            self.note.setText('未加入队列：' + str(exc))

    def _selected(self):
        ids = {item.data(0, Qt.UserRole) for item in self.table.selectedItems()}
        if not ids:
            self.note.setText('请在队列中选择任务。')
        return ids

    def _toggle(self):
        if self.queue.paused:
            self.queue.resume()
        else:
            self.queue.pause()
            self.note.setText('已暂停。当前显影或编码阶段结束后等待，不写入最终文件。')

    def _cancel_selected(self):
        if ids := self._selected():
            self.queue.cancel(ids)

    def _cancel_all(self):
        if QMessageBox.question(self, '取消队列', '取消全部未完成任务？已写出的文件将保留。') == QMessageBox.Yes:
            self.queue.cancel()

    def _retry_selected(self):
        if ids := self._selected():
            self.queue.retry(ids)

    def _retry_failed(self):
        self.queue.retry({r['id'] for r in self.queue.rows() if r['state'] == 'failed'})

    def _stage(self, token, message):
        job = self.queue.active
        if job and token == job['token'] and job['id'] in self.items:
            self.items[job['id']].setText(4, message)

    def _update_queue(self, job_id=None):
        # On each transition decode just that job, not every mask and recipe.
        rows = self.queue.rows(job_id)
        if job_id is None:
            existing = {r['id'] for r in rows}
            for key in self.items.keys() - existing:
                self.table.takeTopLevelItem(self.table.indexOfTopLevelItem(self.items.pop(key)))
                self.output_paths.pop(key, None)
        for r in rows:
            key, state = r['id'], r['state']
            item = self.items.get(key)
            if item is None:
                item = self.items[key] = QTreeWidgetItem(self.table)
                item.setData(0, Qt.UserRole, key)
                item.setText(0, Path(r['src']).name + ('  ◇' if r['variant'] else ''))
                item.setToolTip(0, r['src'] + ('  ·  '+r['variant'] if r['variant'] else ''))
                item.setText(1, r['spec']['label'])
                item.setToolTip(1, ' · '.join(r['spec'][k] for k in ('format', 'size', 'space')))
            path = self.output_paths[key] = Path(r['output'] or r['dest'])
            item.setText(2, '暂停' if self.queue.paused and state in ('pending', 'running') else STATES[state])
            item.setText(3, path.name)
            item.setToolTip(3, str(path))
            if state != 'running':
                item.setText(4, r['detail'])
                item.setToolTip(4, r['detail'])
        counts = self.queue.counts()
        total = sum(counts.values())
        done = counts.get('done', 0)
        failed = counts.get('failed', 0)
        finished = done + failed + counts.get('skipped', 0) + counts.get('canceled', 0)
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(finished)
        self.summary.setText(f'已处理 {finished} / {total}    交付 {done}    失败 {failed}')
        self.pause_button.setText('继续' if self.queue.paused else '暂停')

    def shutdown(self):
        self.queue.shutdown()
