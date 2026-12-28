"""Negative lab: sRGB scan -> relative optical density -> creative print.

apply() takes RGB uint16 arrays or RGB(A) Pillow images. The empty recipe is
identity. Scan presets are starting points, not scanner or emulsion profiles.
A sampled base is an 8-bit sRGB triplet shared by the roll; auto meters each
frame separately. Densities are relative to that base, not spectral readings.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, Signal, Slot, QRectF, QPointF, QTimer, QSaveFile, QIODevice
from PySide6.QtGui import QImage, QColor, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QSpinBox, QSlider, QTabWidget, QScrollArea, QFileDialog,
    QSizePolicy, QCheckBox)


_MODES = {'positive': '正片 · 仅印放', 'color': '彩色负片', 'bw': '黑白负片'}
_BASES = {'auto': '逐帧估算片基', 'sample': '固定片基 RGB', 'clear': '透明片基 · 不去罩'}
_FRAMES = {'none': '无边框', 'black': '暗房黑边', 'paper': '暖白相纸', 'strip': '35 mm 齿孔'}
_PAPERS = {'linear': '线性', 'soft': '柔调哑光', 'normal': '标准相纸', 'hard': '高反差亮面'}
_SOURCES = {'srgb': '标准 sRGB', 'gamma': '自定扫描伽马', 'linear': '线性扫描值'}
_MONO = {'mix': '全色混合', 'red': '红通道', 'green': '绿通道', 'blue': '蓝通道'}
# Label, minimum, maximum, initial value. Densities and stops use fixed-point
# controls, so histories consist of small, round-trippable JSON objects.
_CONTROLS = {
    'gamma': ('伽马 ×100', 100, 320, 220), 'mask': ('去罩 %', 0, 100, 100),
    'range': ('白点 D ×100', 20, 400, 180), 'fog': ('灰雾 D ×100', -50, 80, 0),
    **{f'gain_{k}': (f'{k.upper()} 斜率 %', 30, 240, 100) for k in 'rgb'},
    **{f'offset_{k}': (f'{k.upper()} ΔD ×100', -50, 50, 0) for k in 'rgb'},
    'exposure': ('亮度 EV ×10', -30, 30, 0), 'contrast': ('反差', -80, 100, 0),
    'toe': ('趾部 · 压暗', -100, 100, 0), 'shoulder': ('肩部 · 提亮', -100, 100, 0),
    'saturation': ('饱和度', -100, 100, 0), 'fade': ('褪色', 0, 100, 0),
    'warmth': ('纸色 · 冷暖', -100, 100, 0), 'crosstalk': ('染料串扰', -100, 100, 0),
    'grain': ('颗粒强度', 0, 100, 0), 'coarse': ('粗粒占比 %', 0, 100, 40),
    'size': ('粗粒尺寸 px', 2, 12, 4), 'chroma': ('彩色颗粒', 0, 100, 15),
    'seed': ('颗粒种子', 0, 9999, 11), 'soft': ('柔光', 0, 100, 0),
    'halation': ('高光光晕', 0, 100, 0), 'radius': ('扩散半径', 1, 100, 30),
    'border': ('边宽 ‰', 4, 120, 38),
}
_CHOICES = {'mode': _MODES, 'base': _BASES, 'source': _SOURCES, 'mono': _MONO,
            'paper': _PAPERS, 'frame': _FRAMES}
_DEFAULTS = {**{k: next(iter(v)) for k, v in _CHOICES.items()},
             **{k: v[3] for k, v in _CONTROLS.items()},
             'rgb': [235, 164, 102], 'auto_range': True}
_PRESETS = {
    '中性彩负 · sRGB': dict(mode='color', paper='normal'),
    '翻拍彩负 · 柔调': dict(mode='color', paper='soft', gain_b=108, gain_g=104,
                       shoulder=-20, saturation=-6),
    '线性扫描 · 彩负': dict(mode='color', source='linear', paper='normal'),
    '电影彩负 · 暖光': dict(mode='color', paper='hard', crosstalk=16, warmth=19,
                       grain=23, halation=54, soft=13),
    '银盐黑白 · 细颗粒': dict(mode='bw', paper='normal', grain=19, coarse=15),
    '高感黑白 · 硬调': dict(mode='bw', paper='hard', contrast=17, grain=62, coarse=56),
    '正片 · 褪色相纸': dict(fade=42, warmth=29, grain=20, soft=23, frame='paper'),
    '正片 · 夜景扩散': dict(paper='normal', halation=65, soft=29, grain=14),
}
_LUMA = np.array([.2126, .7152, .0722], np.float32)


def _settings(opts):
    if not isinstance(opts, dict):
        raise ValueError('负片设置必须为字典')
    cfg = {k: opts.get(k, v) for k, v in _DEFAULTS.items()}
    for k, choices in _CHOICES.items():
        if not isinstance(cfg[k], str) or cfg[k] not in choices:
            raise ValueError('未知负片选项：' + k)
    for k, (_, lo, hi, _) in _CONTROLS.items():
        if type(cfg[k]) not in (int, float) or not lo <= cfg[k] <= hi:
            raise ValueError('负片参数超出范围：' + k)
        cfg[k] = round(cfg[k])
    rgb = cfg['rgb']
    if (not isinstance(rgb, (tuple, list)) or len(rgb) != 3 or
            any(type(x) is not int or not 0 <= x <= 255 for x in rgb)):
        raise ValueError('片基应为 0–255 RGB')
    if type(cfg['auto_range']) is not bool:
        raise ValueError('无效的自动白点设置')
    cfg['rgb'] = list(rgb)
    return cfg


def _bypass(cfg):
    return (cfg['mode'] == 'positive' and cfg['paper'] == 'linear' and cfg['frame'] == 'none'
            and not any(cfg[k] for k in ('exposure', 'contrast', 'toe', 'shoulder',
                'saturation', 'fade', 'warmth', 'crosstalk', 'grain', 'soft', 'halation')))


def _decode(x, cfg):
    if cfg['source'] == 'linear':
        return x
    if cfg['source'] == 'gamma':
        return x ** (cfg['gamma'] / 100)
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def _samples(src, peak):
    # Bounded scan for metering. Ignore transparent pixels, unexposed scanner
    # bed / holes and opaque black rebate when enough usable samples remain.
    h, w = src.shape[:2]
    sample = src[::max(1, (h+383)//384), ::max(1, (w+383)//384)]
    a = sample.reshape(-1, src.shape[-1])
    if a.shape[1] == 4 and np.any(a[:, 3]):
        a = a[a[:, 3] > 0]
    x = a[:, :3].astype(np.float32) / peak
    valid = (x.min(axis=1) < .985) & (x.max(axis=1) > .018)
    return x[valid] if valid.sum() >= max(8, len(x)//10) else x


def _meter(src, peak, cfg):
    sample = _samples(src, peak)
    if cfg['base'] == 'auto':
        base = np.percentile(sample, 99.6, axis=0).astype(np.float32)
    elif cfg['base'] == 'sample':
        base = np.array(cfg['rgb'], np.float32) / 255
    else:
        base = np.ones(3, np.float32)
    # log10(Tbase/Tscan) cancels the additive density of the orange mask.
    # A common white point preserves relative channel exposures (no gray world).
    floor = 1 / 65535
    log_base = np.log10(np.maximum(_decode(base, cfg), floor)) * (cfg['mask']/100)
    gain = np.array([cfg['gain_'+k] for k in 'rgb'], np.float32) / 100
    bias = np.array([cfg['offset_'+k] - cfg['fog'] for k in 'rgb'], np.float32) / 100
    weights = {'red': [1, 0, 0], 'green': [0, 1, 0], 'blue': [0, 0, 1]}
    mono = np.asarray(weights.get(cfg['mono'], _LUMA), np.float32)
    white = cfg['range'] / 100
    if cfg['auto_range']:
        densities = log_base - np.log10(np.maximum(_decode(sample, cfg), floor))
        d = densities @ (mono if cfg['mode'] == 'bw' else _LUMA)
        white = float(np.clip(np.percentile(d, 99.5), .35, 3.8))
    return base, log_base, gain, bias, white, mono


def _tone(x, cfg):
    # A smooth print curve with fixed endpoints. Endpoint derivatives stay
    # nonnegative even for extreme toe/shoulder combinations.
    light = 2 ** (cfg['exposure'] / 10)
    y = x * light / (1 + (light-1)*x)
    power = {'linear': 1., 'soft': .84, 'normal': 1.14, 'hard': 1.46}[cfg['paper']]
    power *= 2 ** (cfg['contrast']/100)
    if power != 1:
        a = y ** power
        y = a / (a + np.maximum(1-y, 0) ** power)
    y += y*(1-y) * (y*cfg['shoulder'] - (1-y)*cfg['toe']) * .0095
    return y


def _curves(src, peak, cfg):
    x = np.arange(peak+1, dtype=np.float32) / peak
    if cfg['mode'] == 'positive':
        return [_tone(x, cfg)] * 3, None
    _, log_base, gain, bias, white, mono = _meter(src, peak, cfg)
    d = -np.log10(np.maximum(_decode(x, cfg), 1/65535))
    curves = [((d+b)*g+o)/white for b, g, o in zip(log_base, gain, bias)]
    if cfg['mode'] == 'bw':
        return curves, mono
    return [_tone(np.clip(t, 0, 1), cfg) for t in curves], None


def _print(src, curves, mono, cfg):
    channels = [curve[src[..., i]] for i, curve in enumerate(curves)]
    if mono is not None:
        gray = sum(c*t for c, t in zip(channels, mono))
        channels = [_tone(np.clip(gray, 0, 1), cfg)] * 3
    else:
        if cfg['crosstalk']:
            # Dye overlap with a stronger coupling between adjacent layers.
            r, g, b = channels
            x = cfg['crosstalk'] / 100
            channels = [r + x*(.29*(g-r)+.07*(b-r)), g + x*(.18*(r-g)+.19*(b-g)),
                        b + x*(.27*(g-b)+.11*(r-b))]
        sat = cfg['saturation']*.01 - cfg['fade']*.0038
        if sat:
            y = sum(c*t for c, t in zip(channels, _LUMA))
            channels = [c+(c-y)*sat for c in channels]
    if cfg['fade'] or cfg['warmth']:
        fade, warm = cfg['fade']*.01, cfg['warmth']*.0012
        channels = [c*(1-.27*fade)+.17*fade + k*warm*c*(1.45-c)
                    for c, k in zip(channels, (1, .12, -1))]
    return np.clip(np.stack(channels, axis=-1), 0, 1)


def _diffuse(src, curves, mono, cfg):
    if not (cfg['soft'] or cfg['halation']):
        return None
    h, w = src.shape[:2]
    scale = min(1., 1400 / max(w, h))
    size = (max(1, round(w*scale)), max(1, round(h*scale)))
    proxy = cv2.resize(src, size, interpolation=cv2.INTER_AREA)
    rgb = _print(proxy, curves, mono, cfg)
    if proxy.shape[-1] == 4:
        rgb *= proxy[..., 3:] / 255.
    y = rgb @ _LUMA
    sigma = max(1., min(size) * cfg['radius'] * .00024)
    # Blur colored light, not the original negative or its orange mask.
    mist = halo = None
    if cfg['soft']:
        mist = cv2.GaussianBlur(rgb*rgb, (0, 0), sigma)
    if cfg['halation']:
        highlights = np.maximum(y-.64, 0) / .36
        halo = cv2.GaussianBlur(highlights, (0, 0), sigma*.56)
    return mist, halo


def _strip(field, y, stop, w, h):
    if field.shape[:2] == (h, w):
        return field[y:stop]
    # Resample in absolute image coordinates, so strips have no visible seams.
    box = (0, y*field.shape[0]/h, field.shape[1], stop*field.shape[0]/h)
    if field.ndim == 3:
        return np.stack([_strip(c, y, stop, w, h) for c in field.transpose(2, 0, 1)], axis=-1)
    return np.asarray(Image.fromarray(field).resize((w, stop-y), Image.Resampling.BILINEAR, box))


def _effects(rgb, maps, coarse, rng, cfg, y, stop, w, h):
    if maps is not None:
        mist, halo = maps
        if mist is not None:
            blurred = np.sqrt(_strip(mist, y, stop, w, h))
            rgb += (blurred-rgb*.89) * (cfg['soft']*.005)
        if halo is not None:
            glow = _strip(halo, y, stop, w, h)
            tint = (1, 1, 1) if cfg['mode'] == 'bw' else (1, .38, .13)
            rgb += (1-rgb) * (glow[..., None]*np.array(tint, np.float32)) * (cfg['halation']*.006)
    if cfg['grain']:
        luma = np.clip(rgb @ _LUMA, 0, 1)
        amplitude = (.14 + 3.44*luma*(1-luma)) * (cfg['grain']*.00076)
        mix = cfg['coarse'] / 100
        noise = rng[0].standard_normal(luma.shape, dtype=np.float32) * (1-mix)**.5
        if coarse is not None:
            noise += _strip(coarse, y, stop, w, h) * (1.5*mix**.5)
        chroma = 0 if cfg['mode'] == 'bw' else cfg['chroma']/100
        rgb += (amplitude*noise*(1-chroma**2)**.5)[..., None]
        if chroma:
            rgb += (amplitude*chroma)[..., None]*rng[1].standard_normal(rgb.shape, dtype=np.float32)
    return rgb


def _border(out, peak, cfg):
    style = cfg['frame']
    h, w = out.shape[:2]
    thickness = min(max(1, round(min(h, w)*cfg['border']/1000)), (min(h, w)-1)//2)
    if style == 'none' or thickness < 1:
        return
    color = (246, 242, 232) if style == 'paper' else (14, 13, 13)
    ink = np.array(color, out.dtype)*(peak//255)
    out[:thickness] = out[-thickness:] = ink
    out[:, :thickness] = out[:, -thickness:] = ink
    if style == 'strip':
        strip = out if w >= h else out.transpose(1, 0, 2)
        pitch = max(4, round(thickness*1.95))
        span, pad = max(1, round(thickness*.38)), thickness//4
        for x in range(pitch//2, strip.shape[1]-span, pitch):
            strip[pad:thickness-pad, x-span:x+span] = peak
            strip[len(strip)-thickness+pad:len(strip)-pad, x-span:x+span] = peak


def apply(data, opts):
    """Print a scan; inputs and recipes are never mutated. No-op returns data."""
    if not opts or opts.get('enabled') is False:
        return data
    cfg = _settings(opts)
    if _bypass(cfg):
        return data
    pil = isinstance(data, Image.Image)
    src = np.asarray(data)
    if ((pil and data.mode not in ('RGB', 'RGBA')) or
            (not pil and (src.dtype != np.uint16 or src.ndim != 3 or src.shape[2] != 3))):
        raise ValueError('需要 16 位 RGB 数组或 RGB/RGBA 图像')
    h, w = src.shape[:2]
    if not (h and w):
        return data
    peak = 255 if pil else 65535
    curves, mono = _curves(src, peak, cfg)
    maps = _diffuse(src, curves, mono, cfg)
    rng = [np.random.default_rng((cfg['seed'], i)) for i in range(3)]
    coarse = None
    if cfg['grain'] and cfg['coarse']:
        step = cfg['size']
        coarse = rng[2].standard_normal(((h+step-1)//step, (w+step-1)//step), dtype=np.float32)
    out = np.empty((h, w, 3), dtype=src.dtype)
    rows = max(1, 262144//w)
    for y in range(0, h, rows):
        stop = min(h, y+rows)
        rgb = _print(src[y:stop], curves, mono, cfg)
        _effects(rgb, maps, coarse, rng, cfg, y, stop, w, h)
        out[y:stop] = np.rint(np.clip(rgb, 0, 1)*peak)
    _border(out, peak, cfg)
    if not pil:
        return out
    result = Image.fromarray(out)
    if data.mode == 'RGBA':
        result.putalpha(data.getchannel('A'))
    result.info.update(data.info)
    return result


def _qimage(im):
    buf = im.convert('RGBA').tobytes()
    return QImage(buf, im.width, im.height, im.width*4, QImage.Format_RGBA8888).copy()


def _pillow(image):
    q = image.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes('RGBA', (q.width(), q.height()), bytes(q.constBits()))


def _thumb(path, edge):
    from rawengine import is_raw, thumbnail
    if is_raw(path):
        return thumbnail(path, edge)
    with Image.open(path) as im:
        im.draft('RGB', (edge, edge))
        im.thumbnail((edge, edge), Image.Resampling.LANCZOS, reducing_gap=2)
        return ImageOps.exif_transpose(im).convert('RGBA')


def _proof(paths, opts, columns, start, cancel):
    """Return one page at proof resolution; never edit selected documents."""
    cell, height, gap = 420, 346, 18
    cols = min(columns, len(paths))
    rows = (len(paths)+cols-1)//cols
    sheet = QImage(cols*cell+gap, rows*height+gap, QImage.Format_RGB32)
    sheet.fill(QColor('#151516'))
    painter = QPainter(sheet)
    font = painter.font()
    font.setPixelSize(17)
    painter.setFont(font)
    errors = []
    try:
        for i, path in enumerate(paths):
            if cancel.is_set():
                return None
            x, y = gap + i%cols*cell, gap + i//cols*height
            area = QRectF(x, y, cell-gap, height-gap-34)
            painter.fillRect(area, QColor('#0b0b0b'))
            try:
                image = _qimage(apply(_thumb(path, cell-gap), opts))
                painter.drawImage(_fit(area, image), image)
            except Exception as exc:
                errors.append(f'{Path(path).name}: {exc}')
                painter.setPen(QColor('#ff807c'))
                painter.drawText(area, Qt.AlignCenter, '读取失败')
            caption = f'{start+i+1:03}   {Path(path).name}'
            painter.setPen(QColor('#e5dfd1'))
            painter.drawText(x, y+height-gap-9,
                             painter.fontMetrics().elidedText(caption, Qt.ElideMiddle, cell-gap))
    finally:
        painter.end()
    return sheet, errors


def _fit(rect, image):
    if image.isNull():
        return QRectF()
    factor = min(rect.width()/image.width(), rect.height()/image.height())
    target = QRectF(0, 0, image.width()*factor, image.height()*factor)
    target.moveCenter(rect.center())
    return target


class _Preview(QWidget):
    sample = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.source = self.output = QImage()
        self.split = self.pick = self.before = False
        self.ratio = .5
        self.setMinimumSize(220, 160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def area(self):
        return _fit(QRectF(self.rect()), self.source)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = self.area()
        if self.source.isNull():
            p.setPen(self.palette().text().color())
            p.drawText(self.rect(), Qt.AlignCenter, '等待图像')
        elif self.pick or self.before or self.output.isNull():
            p.drawImage(rect, self.source)
        else:
            p.drawImage(rect, self.output)
            if self.split:
                x = rect.left()+rect.width()*self.ratio
                p.save()
                p.setClipRect(QRectF(rect.left(), rect.top(), x-rect.left(), rect.height()))
                p.drawImage(rect, self.source)
                p.restore()
                p.setPen(QPen(Qt.white, 1))
                p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        p.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        rect = self.area()
        if rect.isEmpty() or not rect.contains(event.position()):
            return
        x = (event.position().x()-rect.left()) / rect.width()
        if self.pick:
            self.sample.emit(x, (event.position().y()-rect.top()) / rect.height())
        elif self.split:
            self.ratio = x
            self.update()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self.split and not self.pick:
            area = self.area()
            if area.width():
                self.ratio = min(1, max(0, (event.position().x()-area.x())/area.width()))
                self.update()


class _Curve(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(103)
        self.points = []
        self.setToolTip('横轴：归一化密度或正片亮度；纵轴：印放输出，不含染料与质感')

    def set_recipe(self, cfg):
        self.points = _tone(np.linspace(0, 1, 129), cfg)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width()-2, self.height()-2
        p.setPen(self.palette().mid().color())
        for i in range(5):
            p.drawLine(1, 1+i*h//4, w, 1+i*h//4)
            p.drawLine(1+i*w//4, 1, 1+i*w//4, h)
        path = QPainterPath()
        for i, y in enumerate(self.points):
            point = QPointF(1+w*i/128, 1+h*(1-y))
            (path.lineTo if i else path.moveTo)(point)
        p.setPen(QPen(self.palette().text().color(), 2))
        p.drawPath(path)
        p.end()


def _button(label, callback, checkable=False):
    button = QPushButton(label)
    button.setAutoDefault(False)
    button.setCheckable(checkable)
    button.clicked.connect(callback)
    return button


def _row(layout, *widgets):
    row = QHBoxLayout()
    for w in widgets:
        if w is None:
            row.addStretch()
        else:
            row.addWidget(w)
    layout.addLayout(row)


def _hint(layout, text):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label


class Panel(QDialog):
    """Non-destructive draft. Only explicit Apply writes the current photo."""
    ready = Signal(int, object)

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWindowTitle('专业胶片与负片实验室')
        self.resize(1150, 760)
        self._pool = self._future = self._source = self._sheet = None
        self._serial = 0
        self._cancel = Event()
        self._loading = True
        self._cfg = _settings({})
        self._controls, self._rows = {}, {}
        self._paths = []
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._submit)
        self.ready.connect(self._done, Qt.QueuedConnection)
        root = QVBoxLayout(self)
        self.preset = QComboBox()
        self.preset.addItem('扫描与印放预设…')
        self.preset.addItems(list(_PRESETS))
        self.preset.activated.connect(self._preset)
        self.mode = self._combo('mode')
        _row(root, QLabel('底片'), self.mode, self.preset, None,
             _button('重置草稿', self._reset), _button('还原已提交', self.refresh))
        body = QHBoxLayout()
        root.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 1)
        self.view = _Preview()
        self.view.sample.connect(self._sample)
        left.addWidget(self.view, 1)
        self.split = QCheckBox('分屏 · 拖动比较')
        self.split.toggled.connect(self._view_mode)
        self.before = _button('按住看原片', lambda: None)
        self.before.pressed.connect(lambda: self._hold(True))
        self.before.released.connect(lambda: self._hold(False))
        self.pick = _button('取样片基', self._view_mode, True)
        self.pick.setToolTip('点击透光、未曝光的片边，取 7 × 7 像素中位数')
        _row(left, self.split, None, self.before, self.pick)
        self.status = _hint(left, '')
        self.status.setMinimumHeight(43)
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(366)
        self.tabs.setMaximumWidth(450)
        body.addWidget(self.tabs)
        self._build_tabs()
        self.tabs.currentChanged.connect(self._tab_changed)
        self.apply_button = _button('应用到当前照片', self._apply)
        self.apply_button.setProperty('primary', True)
        self.delivery = _button('应用并打开批导出', lambda: self._apply(True))
        self.delivery.setToolTip('只提交当前照片。批量设置和导出范围请在交付窗口确认。')
        _row(root, QLabel('相对密度与创意印放 · 非光谱标定'), None, self.delivery,
             _button('取消', self.reject), self.apply_button)
        self._loading = False

    def _page(self, title):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        pane = QWidget()
        area.setWidget(pane)
        self.tabs.addTab(area, title)
        return QVBoxLayout(pane)

    def _combo(self, key):
        combo = QComboBox()
        for v, text in _CHOICES[key].items():
            combo.addItem(text, v)
        combo.currentIndexChanged.connect(lambda: self._change(key, combo.currentData()))
        self._controls[key] = combo
        return combo

    def _control(self, page, key, title=None):
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 1, 0, 1)
        if title:
            row.addWidget(QLabel(title))
            row.addWidget(self._combo(key), 1)
        else:
            label, low, high, _ = _CONTROLS[key]
            slider, spin = QSlider(Qt.Horizontal), QSpinBox()
            name = QLabel(label)
            name.setMinimumWidth(102)
            for field in (slider, spin):
                field.setRange(low, high)
            spin.setKeyboardTracking(False)
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            spin.valueChanged.connect(lambda v: self._change(key, v))
            row.addWidget(name)
            row.addWidget(slider, 1)
            row.addWidget(spin)
            self._controls[key] = spin
        self._rows[key] = widget
        page.addWidget(widget)

    def _build_tabs(self):
        scan = self._page('扫描')
        _hint(scan, '输入曲线指文件中的数值编码。一般用 sRGB；仅对未经编码的线性扫描改用线性。')
        self._control(scan, 'source', '输入曲线')
        self._control(scan, 'gamma')
        self._control(scan, 'base', '片基')
        self.rgb = [QSpinBox() for _ in range(3)]
        for channel, spin in zip('RGB', self.rgb):
            spin.setRange(0, 255)
            spin.setPrefix(channel+' ')
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda: self._change('rgb', [c.value() for c in self.rgb]))
        _row(scan, *self.rgb)
        self.lock_base = _button('锁定当前估算片基', self._lock_base)
        scan.addWidget(self.lock_base)
        self._control(scan, 'mask')
        self._control(scan, 'mono', '黑白读取')
        self.meter = _hint(scan, '')
        _hint(scan, '自动使用亮端分位数估算片基。取样时点选未曝光片边，避开齿孔、灰尘与过曝区域。没有片边时自动估算可能偏色。')
        scan.addStretch()
        density = self._page('密度')
        self.auto_range = QCheckBox('逐帧测定密度白点')
        self.auto_range.toggled.connect(lambda value: self._change('auto_range', value))
        density.addWidget(self.auto_range)
        self._controls['auto_range'] = self.auto_range
        for key in ('range', 'fog', 'gain_r', 'offset_r', 'gain_g', 'offset_g', 'gain_b', 'offset_b'):
            self._control(density, key)
        _hint(density, 'D = log₁₀(片基透射率 / 像素透射率)。先调斜率，再调各通道偏移。固定白点适合同批底片；数值 180 对应 1.80 D。')
        density.addStretch()
        paper = self._page('印放')
        self.curve = _Curve()
        paper.addWidget(self.curve)
        self._control(paper, 'paper', '相纸曲线')
        for key in ('exposure', 'contrast', 'toe', 'shoulder', 'saturation', 'crosstalk', 'fade', 'warmth'):
            self._control(paper, key)
        paper.addStretch()
        texture = self._page('质感')
        for key in ('grain', 'coarse', 'size', 'chroma', 'seed', 'soft', 'halation', 'radius'):
            self._control(texture, key)
        self._control(texture, 'frame', '边框')
        self._control(texture, 'border')
        _hint(texture, '颗粒以输出像素为单位，预览仅供参考。边框覆盖画面内侧，不扩展尺寸。')
        texture.addStretch()
        proof = self._page('接触印相')
        self.proof_tab = self.tabs.count()-1
        self.count = _hint(proof, '')
        self.cols, self.page = QSpinBox(), QSpinBox()
        self.cols.setRange(1, 6)
        self.cols.setValue(4)
        self.page.setRange(1, 1)
        self.cols.valueChanged.connect(self._schedule)
        self.page.valueChanged.connect(self._schedule)
        _row(proof, QLabel('列数'), self.cols, QLabel('页码'), self.page)
        self.save_sheet = _button('另存本页 PNG…', self._save)
        proof.addWidget(self.save_sheet)
        _hint(proof, '每页最多 24 张。以所选文件的整张缩略图套用本页草稿，不包含各照片原有裁切、显影或其他胶片设置。RAW 可能使用相机内嵌缩略图。保存印相表不会改动原片或提交历史。')
        proof.addStretch()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        self._invalidate()
        self._asset = getattr(self.host, 'key', None)
        provider = self.host.provider
        self._source = None
        self._approximate = True
        self._scan = QImage()
        for key in ('negative_base', 'original', 'image'):
            image = getattr(provider, key, None)
            if isinstance(image, QImage) and not image.isNull():
                self._approximate = key != 'negative_base'
                self._scan = QImage(image)
                break
        if not self._scan.isNull():
            proxy = self._scan
            if max(proxy.width(), proxy.height()) > 1200:
                proxy = proxy.scaled(1200, 1200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self._source = _pillow(proxy)
        self._paths = list(getattr(self.host, 'selected_paths', []) or [])
        self._loading = True
        self.tabs.setCurrentIndex(0)
        self.page.setRange(1, max(1, (len(self._paths)+23)//24))
        self.page.setValue(1)
        self.count.setText(f'已选 {len(self._paths)} 张  ·  共 {self.page.maximum()} 页' if self._paths
                           else '尚未选片。请先在图库选择要印相的照片。')
        self.split.setChecked(False)
        self.view.before = False
        self.view.ratio = .5
        self.pick.setChecked(False)
        self.view.source = self._scan
        self.view.output = QImage()
        self._loading = False
        options = self.host.proSettings('negative') or {}
        try:
            self._load({} if options.get('enabled') is False else options)
        except (ValueError, TypeError, AttributeError) as exc:
            self._load({})
            self.meter.setText('旧配方无效，已载入中性草稿：'+str(exc))

    def _load(self, options):
        self._cfg = _settings(options)
        self._loading = True
        for key, w in self._controls.items():
            if isinstance(w, QComboBox):
                w.setCurrentIndex(w.findData(self._cfg[key]))
            elif isinstance(w, QCheckBox):
                w.setChecked(self._cfg[key])
            else:
                w.setValue(self._cfg[key])
        for spin, value in zip(self.rgb, self._cfg['rgb']):
            spin.setValue(value)
        self.preset.setCurrentIndex(0)
        self._loading = False
        self._schedule()

    def _reset(self):
        self._load({})

    def _preset(self, index):
        if index > 0:
            self._load(_PRESETS[self.preset.itemText(index)])
            self.preset.setCurrentIndex(index)

    def _change(self, key, value):
        if self._loading:
            return
        self._cfg[key] = value
        self.preset.setCurrentIndex(0)
        self._schedule()

    def _proofing(self):
        return self.tabs.currentIndex() == self.proof_tab

    def _tab_changed(self):
        if self._loading:
            return
        self.pick.setChecked(False)
        self.view.source = QImage() if self._proofing() else self._scan
        self.view.output = QImage()
        self._schedule()

    def _hold(self, held):
        self.view.before = held
        self.view.update()

    def _view_mode(self):
        self.view.pick = self.pick.isChecked()
        self.view.split = self.split.isChecked() and not self._proofing()
        self.view.setCursor(Qt.CrossCursor if self.view.pick else
                            Qt.SplitHCursor if self.view.split else Qt.ArrowCursor)
        self.view.update()
        if self.view.pick:
            self.status.setText('点选未曝光的透光片边 · 再按取样按钮取消')
        elif not self._loading and not self._proofing():
            self._status()

    def _sample(self, x, y):
        if not self.view.pick or self._scan.isNull():
            return
        w, h = self._scan.width(), self._scan.height()
        col, row = min(w-1, int(x*w)), min(h-1, int(y*h))
        area = self._scan.copy(max(0, col-3), max(0, row-3), min(w, col+4)-max(0, col-3),
                               min(h, row+4)-max(0, row-3))
        rgba = np.asarray(_pillow(area))
        pixels = rgba[rgba[..., 3] > 0, :3]
        if not len(pixels):
            self.status.setText('透明区域无法测量，请另选片边。')
            return
        rgb = np.rint(np.median(pixels, axis=0)).astype(int).tolist()
        if min(rgb) < 2:
            self.status.setText('片基信号不足，请选亮一些的片边。')
            return
        self.pick.setChecked(False)
        self._load(dict(self._cfg, base='sample', rgb=rgb))

    def _lock_base(self):
        if self._source is not None:
            base = _meter(np.asarray(self._source), 255, dict(self._cfg, base='auto'))[0]
            self._load(dict(self._cfg, base='sample', rgb=np.rint(255*base).astype(int).tolist()))

    def _invalidate(self):
        self._timer.stop()
        self._serial += 1
        self._cancel.set()
        if self._future is not None:
            self._future.cancel()
            self._future = None
        self._sheet = None
        self.save_sheet.setEnabled(False)

    def _schedule(self):
        if self._loading:
            return
        self._invalidate()
        cfg = self._cfg
        self.curve.set_recipe(cfg)
        neg, bw = cfg['mode'] != 'positive', cfg['mode'] == 'bw'
        proof = self._proofing()
        valid = self._source is not None
        self.apply_button.setEnabled(valid)
        self.delivery.setEnabled(valid)
        self.pick.setEnabled(neg and valid and not proof)
        if not self.pick.isEnabled():
            self.pick.setChecked(False)
        self.lock_base.setEnabled(neg and valid)
        self.split.setEnabled(not proof and valid)
        self.before.setEnabled(not proof and valid)
        self._view_mode()
        for key in ('base', 'mask', 'source', 'fog', 'gain_r', 'gain_g', 'gain_b',
                    'offset_r', 'offset_g', 'offset_b'):
            self._rows[key].setEnabled(neg)
        self.auto_range.setEnabled(neg)
        self._rows['gamma'].setEnabled(neg and cfg['source'] == 'gamma')
        self._rows['range'].setEnabled(neg and not cfg['auto_range'])
        self._rows['mono'].setEnabled(bw)
        for spin in self.rgb:
            spin.setEnabled(neg and cfg['base'] == 'sample')
        for key in ('chroma', 'saturation', 'crosstalk'):
            self._rows[key].setEnabled(not bw)
        self._rows['border'].setEnabled(cfg['frame'] != 'none')
        if not neg:
            self.meter.setText('正片模式不反转。选择彩色或黑白负片后可测量片基。')
        if (proof and not self._paths) or (not proof and not valid):
            self.status.setText('请先在图库选片。' if proof else '请先打开照片并等待主预览完成。')
            return
        if proof:
            self.view.source = self.view.output = QImage()
            self.view.update()
        self.status.setText('生成接触印相…' if proof else '正在印放…')
        self._timer.start(95)

    def _submit(self):
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='PrismNegative')
        serial = self._serial
        cfg = _settings(self._cfg)
        self._cancel = cancel = Event()
        source = self._source
        start = (self.page.value()-1)*24
        paths = self._paths[start:start+24] if self._proofing() else []
        columns = self.cols.value()

        def render():
            try:
                if paths:
                    result = _proof(paths, cfg, columns, start, cancel)
                else:
                    stats = ''
                    if cfg['mode'] != 'positive':
                        base, _, _, _, white, _ = _meter(np.asarray(source), 255, cfg)
                        levels = ' / '.join(str(round(float(x)*255)) for x in base)
                        stats = f'片基 RGB  {levels}    白点 {white:.2f} D'
                    result = _qimage(apply(source, cfg)), stats
            except Exception as exc:
                result = str(exc)
            if not cancel.is_set():
                try:
                    self.ready.emit(serial, result)
                except RuntimeError:
                    pass  # Host destroyed the C++ widget during a decode.

        self._future = self._pool.submit(render)

    def _status(self):
        if self._source is None:
            self.status.setText('请先打开照片并等待主预览完成。')
        elif self.view.pick:
            self.status.setText('点选未曝光的透光片边 · 再按取样按钮取消')
        else:
            origin = '裁切原图近似预览' if self._approximate else '显影后预览 · 未叠加原胶片'
            self.status.setText(f'{origin}    {self._source.width} × {self._source.height}   /   '
                                + ('旁路' if _bypass(self._cfg) else _MODES[self._cfg['mode']]))

    @Slot(int, object)
    def _done(self, serial, result):
        if serial != self._serial or result is None:
            return
        if isinstance(result, str):
            self.status.setText('预览失败：'+result[:120])
            return
        image, details = result
        if self._proofing():
            self._sheet = self.view.source = image
            self.save_sheet.setEnabled(True)
            self.status.setText(f'第 {self.page.value()} 页 · {image.width()} × {image.height()} px'
                                + (f'    {len(details)} 张读取失败：{details[0][:65]}' if details else ''))
        else:
            if details:
                self.meter.setText(details)
            self._status()
        self.view.output = image
        self.view.update()

    def _save(self):
        image = self._sheet
        if image is None:
            return
        name = QFileDialog.getSaveFileName(self, '保存接触印相', f'Contact-{self.page.value():02}.png',
                                           'PNG (*.png)')[0]
        if not name:
            return
        path = Path(name)
        if not path.suffix:
            path = path.with_suffix('.png')
        try:
            if path.suffix.lower() != '.png':
                raise ValueError('请使用 PNG 扩展名')
            sources = self._paths + [getattr(self.host, 's', {}).get('asset', '')]
            if any(p and path.resolve() == Path(p).resolve() for p in sources):
                raise ValueError('请选择不同的文件名，不能覆盖原片')
            out = QSaveFile(str(path))
            if not out.open(QIODevice.WriteOnly):
                raise OSError(out.errorString())
            if not image.save(out, 'PNG'):
                out.cancelWriting()
                raise OSError('PNG 编码失败')
            if not out.commit():
                raise OSError(out.errorString())
            self.status.setText('已保存接触印相：'+path.name)
        except (ValueError, OSError) as exc:
            self.status.setText('保存失败：'+str(exc))

    def _apply(self, delivery=False):
        if self._source is None or self._asset != getattr(self.host, 'key', None):
            self.status.setText('当前照片已改变，请先还原已提交设置。')
            return
        recipe = {k: v for k, v in self._cfg.items() if v != _DEFAULTS[k]}
        if self.host.setPro('negative', {} if _bypass(self._cfg) else recipe) is False:
            self.status.setText('提交未完成，已保留草稿。请检查当前照片及调整数据。')
            return
        self.accept()
        if delivery:
            self.host.openTool('delivery')

    def hideEvent(self, event):
        self.shutdown()
        super().hideEvent(event)

    def shutdown(self):
        self._invalidate()
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None
        self._source = None
        self._scan = self.view.source = self.view.output = QImage()
