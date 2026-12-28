"""Prism RAW II. The host owns history and scheduling; no Studio import here."""
from copy import deepcopy
from functools import lru_cache
import math

import cv2
import numpy as np
from PIL import Image
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, QSignalBlocker, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

import optics11 as optics
from floatpipe import balance, develop_linear, number

_Y = np.array([.2126, .7152, .0722], np.float32)
_TILE_PIXELS = 1000000


def _linear(x):
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055)**2.4)


def _encoded(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, 12.92*x, 1.055*x**(1/2.4) - .055)


def white_sample(rgb):
    """A robust neutral patch in the ungraded preview, not a second WB on top."""
    pixels = np.asarray(rgb, np.float32).reshape(-1, 3)
    good = pixels[(pixels.min(1) > 5) & (pixels.max(1) < 250)]
    if not len(good):
        return None
    values = np.median(_linear(good / 255), axis=0)
    return np.clip((values @ _Y) / values, .01, 16).tolist()


def _points(items):
    points = {0.: 0., 1.: 1.}
    if isinstance(items, (list, tuple)):
        for point in items[:64]:
            if (isinstance(point, (list, tuple)) and len(point) == 2 and
                    all(isinstance(n, (int, float)) and 0 <= n <= 1 for n in point)):
                points[round(point[0], 6)] = point[1]
    return tuple(sorted(points.items()))


@lru_cache(maxsize=24)
def _spline(points):
    """Nonuniform shape-preserving Hermite interpolation; no overshoot at extrema."""
    x, y = np.array(points).T
    h = np.diff(x)
    slope = np.diff(y) / h
    m = np.zeros_like(x)
    m[0], m[-1] = slope[0], slope[-1]
    for i in range(1, len(x)-1):
        a, b = slope[i-1:i+1]
        if a*b > 0:
            left, right = 2*h[i]+h[i-1], h[i]+2*h[i-1]
            m[i] = (left+right) / (left/a + right/b)
    grid = np.linspace(0, 1, 65536)
    j = np.searchsorted(x[1:-1], grid)
    t = (grid-x[j])/h[j]
    result = (y[j] + (y[j+1]-y[j])*t*t*(3-2*t)
              + h[j]*t*(1-t)*((1-t)*m[j]-t*m[j+1]))
    return np.clip(result, 0, 1).astype(np.float32)


_M1 = np.array([[.41222147, .53633254, .05144599], [.21190350, .68069955, .10739696],
                [.08830246, .28171884, .62997870]], np.float32)
_M2 = np.array([[.21045426, .79361779, -.00407205], [1.9779985, -2.4285922, .4505937],
                [.02590404, .78277177, -.80867577]], np.float32)
_I1, _I2 = np.linalg.inv(_M1), np.linalg.inv(_M2)


def _oklab(rgb):
    return np.cbrt(_linear(rgb) @ _M1.T) @ _M2.T


def _spot(rgb, opts):
    """A feathered 3-D colour key in OKLab, followed by an OKLCh rotation."""
    sample = opts.get('point')
    if not (isinstance(sample, list) and len(sample) == 3 and all(
            isinstance(c, (int, float)) and 0 <= c <= 255 for c in sample)):
        return rgb
    target = _oklab(np.array(sample, np.float32) / 255)
    lab = _oklab(rgb)
    delta = (lab - target) * np.array([.42, 1., 1.], np.float32)
    radius = .018 + .003*number(opts, 'range', 1, 100, 35)
    f = np.maximum(0, 1 - np.sum(delta*delta, axis=-1)/(radius*radius))
    f = f*f*(3 - 2*f)
    angle = np.deg2rad(float(number(opts, 'hue', -180, 180))).astype(np.float32)*f
    gain = 1 + number(opts, 'chroma')/100*f
    c, s = np.cos(angle)*gain, np.sin(angle)*gain
    a, b = lab[..., 1], lab[..., 2]
    lab[..., 1], lab[..., 2] = c*a - s*b, s*a + c*b
    lab[..., 0] += .003*number(opts, 'lightness')*f
    return _encoded(((lab @ _I2.T)**3) @ _I1.T)


def _guided(guide, plane, radius, eps):
    # Local linear regression (He et al.), O(N) independent of radius.
    kernel = (2*radius+1,)*2
    def mean(p):
        return cv2.blur(p, kernel)
    g = mean(guide)
    p = g if plane is guide else mean(plane)
    var = np.maximum(mean(guide*guide)-g*g, 0)
    cov = var if plane is guide else mean(guide*plane)-g*p
    a = cov / (var + eps)
    return mean(a)*guide + mean(p-a*g)


def _airlight(rgb, maximum):
    step = max(1, max(rgb.shape[:2])//900)
    x = rgb[::step, ::step, :3].astype(np.float32) / maximum
    dark = cv2.erode(x.min(axis=2), np.ones((11, 11), np.uint8))
    patch = x[dark >= np.percentile(dark, 99.7)]
    return np.maximum(np.percentile(patch, 75, axis=0), .35).astype(np.float32)


def _detail(rgb, opts, air, scale):
    haze = number(opts, 'dehaze') / 100
    if haze:
        if haze > 0:
            # Dark channel prior; refine transmission against scene edges to
            # prevent bright haloes at sky/land boundaries. Limit noise gain.
            radius = max(3, round(7*scale))
            dark = cv2.erode((rgb/air).min(2), np.ones((2*radius+1,)*2, np.uint8))
            veil = _guided(rgb @ _Y, dark, 2*radius, .003)
            t = np.clip(1 - .85*haze*veil, .32, 1)
            rgb = np.clip(air + (rgb-air)/t[..., None], 0, 1)
        else:
            rgb += (-.35*haze)*(air-rgb)
    y = rgb @ _Y
    nr = number(opts, 'noise', 0)/100
    color = number(opts, 'colorNoise', 0)/100
    if color:
        # Filter two opponent coordinates rather than blurring RGB edge detail.
        r, b = rgb[..., 0]-y, rgb[..., 2]-y
        for plane in (r, b):
            smooth = _guided(y, plane, 3, .0001 + .002*color)
            # Preserve boundaries visible only in chroma.
            residual = plane - smooth
            plane -= color*residual/(1+(residual/(.035+.11*color))**2)
        rgb[..., 0], rgb[..., 2] = y+r, y+b
        rgb[..., 1] = y - (_Y[0]*r + _Y[2]*b)/_Y[1]
    lum = y
    if nr:
        # Two scales of local Wiener-like shrinkage. Strong edges have high
        # variance, and therefore high gain even at large noise settings.
        smooth = _guided(lum, lum, 2, (.065*nr)**2)
        lum = smooth + (lum-smooth)*(1-nr)
        lum = lum + .65*nr*(_guided(lum, lum, 5, (.032*nr)**2)-lum)
    texture, clarity = number(opts, 'texture')/100, number(opts, 'clarity')/100
    if texture:
        fine = cv2.GaussianBlur(lum, (0, 0), .75)
        medium = _guided(fine, fine, max(3, round(4*scale)), .003)
        lum = lum + 1.4*texture*(fine-medium)
    if clarity:
        coarse = _guided(lum, lum, max(8, round(22*scale)), .024)
        lum = lum + 1.6*clarity*(lum-coarse)*np.clip(4*lum*(1-lum), 0, 1)
    sharp = number(opts, 'sharpen', 0, 150)/100
    if sharp:
        sigma = number(opts, 'radius', 3, 40, 10)/10
        high = lum - cv2.GaussianBlur(lum, (0, 0), sigma)
        mask = number(opts, 'mask', 0)/100
        if mask:
            strength = cv2.GaussianBlur(np.abs(high), (0, 0), 1.)
            high *= strength**2/(strength**2 + (.045*mask)**2)
        # A smooth halo limiter rather than a hard edge threshold.
        lum = lum + sharp*.1*np.tanh(high*14)
    return np.clip(rgb+(lum-y)[..., None], 0, 1)


def _geometry(src, opts, maximum):
    """Compose lens, keystone, scale and rotation in one inverse resampling."""
    h, w = src.shape[:2]
    cx, cy = (w-1)/2, (h-1)/2
    diag2 = max(1., cx*cx+cy*cy)
    angle = math.radians(number(opts, 'rotate', -1800, 1800)/10)
    c, s = math.cos(angle), math.sin(angle)
    px, py = number(opts, 'horizontal')*.0028, number(opts, 'vertical')*.0028
    k = number(opts, 'distortion')*.0025
    zoom = number(opts, 'zoom', 100, 300, 100)/100
    vignette = number(opts, 'vignette')/100
    warp = bool(angle or px or py or k or zoom != 1)

    def coords(x, y, factor):
        z = factor*(1 + px*x/max(1, cx) + py*y/max(1, cy))
        u, v = (c*x+s*y)/z, (c*y-s*x)/z
        radial = 1+k*np.minimum((u*u+v*v)/diag2, 1.25)
        return u*radial, v*radial

    if warp and opts.get('fill', True) and cx and cy:
        # Solve the smallest safe common zoom on the entire perimeter.
        edge = np.linspace(-1., 1., 129)
        x = np.r_[edge, edge, edge*0-1, edge*0+1]*cx
        y = np.r_[edge*0-1, edge*0+1, edge, edge]*cy
        lo, hi = 1., 6*max(w, h)/min(w, h)
        for _ in range(18):
            z = (lo+hi)*.5
            u, v = coords(x, y, z)
            if np.abs(u).max() > cx or np.abs(v).max() > cy:
                lo = z
            else:
                hi = z
        zoom *= hi
    out = np.empty_like(src)
    rows = max(1, _TILE_PIXELS//w)
    x = np.arange(w, dtype=np.float32)[None, :]-cx
    alpha = src.shape[2] == 4 and warp
    if alpha:
        src = src.copy()
        src[..., :3] = np.rint(src[..., :3].astype(np.float32)*(src[..., 3:]/maximum))
    for i in range(0, h, rows):
        y = np.arange(i, min(h, i+rows), dtype=np.float32)[:, None]-cy
        if warp:
            u, v = coords(x, y, zoom)
            pixels = cv2.remap(src, u+cx, v+cy, cv2.INTER_LANCZOS4,
                               borderMode=cv2.BORDER_REFLECT_101 if opts.get('fill', True)
                               else cv2.BORDER_CONSTANT)
        else:
            u, v, pixels = x, y, src[i:i+rows]
        if vignette or alpha:
            pixels = pixels.astype(np.float32)
            if alpha:
                pixels[..., :3] *= maximum/np.maximum(pixels[..., 3:], 1)
            if vignette:
                radius = np.minimum((u*u+v*v)/diag2, 1)
                gain = np.exp2(2*vignette*radius**1.5)
                linear = _linear(np.clip(pixels[..., :3]/maximum, 0, 1))
                pixels[..., :3] = _encoded(linear*gain[..., None])*maximum
            pixels = np.rint(np.clip(pixels, 0, maximum))
        out[i:i+rows] = pixels
    return out


def apply(data, opts, raw=False):
    """sRGB in/out. raw=True means WB and shoulder already ran in floatpipe."""
    if not isinstance(opts, dict) or not opts:
        return data
    pil = isinstance(data, Image.Image)
    src = np.asarray(data)
    if not ((pil and data.mode in ('RGB', 'RGBA')) or (not pil and src.ndim == 3
            and src.shape[2] in (3, 4) and src.dtype == np.uint16)):
        raise ValueError('Expected RGB/RGBA uint16 array or PIL RGB/RGBA')
    h, w = src.shape[:2]
    maximum = 255 if pil else 65535
    original = src
    red, blue = number(opts, 'caRed'), number(opts, 'caBlue')
    if red or blue:
        src = optics.lateral(src, red, blue, max(64, _TILE_PIXELS//w))
    fringe = number(opts, 'defringe', 0)/100
    wb = not raw and any(opts.get(k) for k in ('kelvin', 'wbTint', 'wb', 'recovery'))
    detail = any(opts.get(k) for k in ('sharpen', 'noise', 'colorNoise', 'texture', 'clarity', 'dehaze'))
    spot = opts.get('point') and any(opts.get(k) for k in ('hue', 'chroma', 'lightness'))
    curves = opts.get('curves')
    tables = []
    if isinstance(curves, dict):
        for i, key in enumerate(('RGB', 'R', 'G', 'B')):
            points = _points(curves.get(key))
            if any(x != y for x, y in points):
                tables.append((slice(None) if not i else i-1, _spline(points)))
    out = src
    if wb or detail or spot or tables or fringe:
        out = np.empty_like(src)
        if src.shape[2] == 4:
            out[..., 3] = src[..., 3]
        scale = min(3., max(.5, max(w, h)/2400))
        air = _airlight(src, maximum) if opts.get('dehaze') else None
        rows = max(64, _TILE_PIXELS//w)
        # Overlap includes the full support of the chained spatial filters.
        pad = (48 + math.ceil(scale*92) if detail else 0) + (6 if fringe else 0)
        matrix = balance(opts) if wb else None
        for i in range(0, h, rows):
            top, bottom = max(0, i-pad), min(h, i+rows+pad)
            rgb = src[top:bottom, :, :3].astype(np.float32)/maximum
            if fringe:
                alpha = src[top:bottom, :, 3] if src.shape[2] == 4 else None
                rgb = optics.defringe(rgb, fringe, alpha)
            if wb:
                linear = develop_linear(_linear(rgb), matrix, number(opts, 'recovery', 0))
                rgb = _encoded(linear)
            if spot:
                rgb = _spot(rgb, opts)
            if detail:
                rgb = _detail(rgb, opts, air, scale)
            rgb = rgb[i-top:i-top+rows]
            for channel, table in tables:
                rgb[..., channel] = table[np.rint(rgb[..., channel]*65535).astype(np.uint16)]
            out[i:i+rows, :, :3] = np.rint(np.clip(rgb, 0, 1)*maximum)
    if any(opts.get(k) for k in ('rotate', 'distortion', 'horizontal', 'vertical', 'vignette')) or opts.get('zoom', 100) != 100:
        out = _geometry(out, opts, maximum)
    if out is original:
        return data
    if pil:
        result = Image.fromarray(out)
        result.info.update(data.info)
        return result
    return out


# ---- Preview-only instrumentation. None of these overlays reach the recipe. ----

def _pixels(image):
    buf = image.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(buf.constBits(), np.uint8).reshape(buf.height(), buf.width(), 4).copy()


def _image(rgb):
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    return QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format_RGB888).copy()


def _overlay(image, mode):
    if not mode:
        return image
    rgb = _pixels(image)[..., :3]
    if mode == 1:
        y, x = np.ogrid[:len(rgb), :rgb.shape[1]]
        stripe = ((y+x)//4)%2 == 0
        highs = rgb.max(2) >= 254
        lows = rgb.max(2) <= 3
        rgb[lows & stripe] = (35, 115, 255)
        rgb[highs & stripe] = (255, 40, 25)
    elif mode == 2:
        y = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        response = np.abs(y - cv2.GaussianBlur(y, (0, 0), 1.2))
        rgb[:] = np.clip(y[..., None]*.7, 0, 255)
        rgb[response > max(9, np.percentile(response, 94))] = (245, 60, 37)
    return _image(rgb)


class _Preview(QWidget):
    sampled = Signal(object)
    reading = Signal(str)

    def __init__(self):
        super().__init__()
        self.image = self.display = QImage()
        self.setMouseTracking(True)
        self.setMinimumSize(220, 125)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def update_image(self, image, mode):
        self.image = image
        self.display = _overlay(image, mode) if not image.isNull() else image
        self.update()

    def area(self):
        if self.image.isNull():
            return QRectF()
        size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
        return QRectF((self.width()-size.width())/2, (self.height()-size.height())/2,
                      size.width(), size.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#101112'))
        if not self.display.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(self.area(), self.display)
        p.end()

    def sample(self, pos):
        rect = self.area()
        if rect.isEmpty() or not rect.contains(pos):
            return None
        x = min(self.image.width()-1, int((pos.x()-rect.left())*self.image.width()/rect.width()))
        y = min(self.image.height()-1, int((pos.y()-rect.top())*self.image.height()/rect.height()))
        box = self.image.rect().adjusted(x-2, y-2, x+3-self.image.width(), y+3-self.image.height())
        rgba = _pixels(self.image.copy(box.intersected(self.image.rect())))
        return rgba[rgba[..., 3] > 127, :3]

    def mouseMoveEvent(self, event):
        patch = self.sample(event.position())
        if patch is not None and len(patch):
            r, g, b = np.rint(patch.mean(0)).astype(int)
            self.reading.emit(f'R {r:03d}   G {g:03d}   B {b:03d}    ·    Y′ {round(_Y @ [r,g,b]/2.55)}%')

    def mousePressEvent(self, event):
        patch = self.sample(event.position())
        if event.button() == Qt.LeftButton and patch is not None and len(patch):
            self.sampled.emit(patch)


_SCOPE_COLORS = ('#f26756', '#76d393', '#64a5ff')


def _scope(rgb, mode):
    """Three live density displays, independent of widget/device resolution."""
    w, h = 510, 256
    chart = np.zeros((h, w, 3), np.float32)
    y = rgb @ _Y
    xx = np.arange(rgb.shape[1])*w//rgb.shape[1]

    def density(x, v):
        pos = np.clip(np.rint(v), 0, 255).astype(int)*w+np.clip(x, 0, w-1)
        hist = np.bincount(pos.ravel(), minlength=w*h).reshape(h, w)
        return np.minimum(np.log1p(hist)*67, 245)

    if mode == 1:
        chart[:] = density(xx, 255-y)[..., None]
    elif mode == 2:
        for i in range(3):
            chart[..., i] = density(xx//3+i*(w//3), 255-rgb[..., i])
    else:
        # BT.709 full-range CbCr. The display widget fits this square to avoid
        # changing angles when the window is resized.
        cb = (rgb[..., 2]-y)/1.8556
        cr = (rgb[..., 0]-y)/1.5748
        plot = density(np.rint(128+cb).astype(int), 128-cr)[:, :256]
        chart = plot[..., None]*np.array([.7, 1., .82])
    return _image(chart)


class _Scopes(QWidget):
    def __init__(self):
        super().__init__()
        self.graph = QImage()
        self.mode = 0
        self.hist = None
        self.setMinimumHeight(112)

    def set_data(self, image, mode):
        self.mode = mode
        self.graph, self.hist = QImage(), None
        self.update()
        if image.isNull():
            return '等待预览'
        small = image.scaled(768, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation) if max(
            image.width(), image.height()) > 768 else image
        rgb = _pixels(small)[..., :3]
        if mode == 0:
            self.hist = np.array([np.bincount(plane.ravel(), minlength=256)
                                  for plane in np.moveaxis(rgb, -1, 0)])**.42
            self.hist /= max(1., self.hist.max())
        else:
            self.graph = _scope(rgb, mode)
        peak = rgb.max(2)
        return f'近黑 {np.mean(peak <= 3):.1%}    ·    通道近白 {np.mean(peak >= 254):.1%}'

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#101112'))
        area = QRectF(self.rect()).adjusted(30, 6, -12, -6)
        if self.mode == 3:
            r = min(area.width(), area.height())/2
            x, y = area.center().x(), area.center().y()
            area = QRectF(x-r, y-r, r*2, r*2)
        if not self.graph.isNull():
            p.drawImage(area, self.graph)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor('#55585a'))
        if self.mode == 3:
            p.drawEllipse(area)
            p.drawLine(QPointF(x-r, y), QPointF(x+r, y))
            p.drawLine(QPointF(x, y-r), QPointF(x, y+r))
            for name, rgb in zip('RGBCMY', np.vstack([np.eye(3), 1-np.eye(3)])):
                lum = _Y @ rgb
                p.setPen(QColor.fromRgbF(*rgb))
                p.drawText(QPointF(x+(rgb[2]-lum)*r*.98-4, y-(rgb[0]-lum)*r*1.12+4), name)
        else:
            for i in range(5):
                y = area.bottom()-area.height()*i/4
                p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
                p.drawText(QPointF(2, y+4), str(i*25))
            for i in range(1, 3 if self.mode == 2 else 4):
                x = area.left()+area.width()*i/(3 if self.mode == 2 else 4)
                p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        if self.hist is not None:
            for hist, color in zip(self.hist, _SCOPE_COLORS):
                path = QPainterPath(area.bottomLeft())
                for i, value in enumerate(hist):
                    path.lineTo(area.left()+i*area.width()/255, area.bottom()-area.height()*value)
                path.lineTo(area.bottomRight())
                brush = QColor(color)
                brush.setAlpha(48)
                p.fillPath(path, brush)
                p.setPen(QColor(color))
                p.drawPath(path)
        p.end()


class _Curve(QWidget):
    edited = Signal(object)
    coord = Signal(str)

    def __init__(self):
        super().__init__()
        self.points = list(_points([]))
        self.color = '#dddede'
        self.drag = None
        self.setMinimumSize(230, 205)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def to_pos(self, point):
        x, y = point
        return QPointF(9+x*(self.width()-18), 9+(1-y)*(self.height()-18))

    def to_point(self, pos):
        return (min(1., max(0., (pos.x()-9)/(self.width()-18))),
                min(1., max(0., 1-(pos.y()-9)/(self.height()-18))))

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#151618'))
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor('#404144'))
        for v in (0, .25, .5, .75, 1):
            p.drawLine(self.to_pos((v, 0)), self.to_pos((v, 1)))
            p.drawLine(self.to_pos((0, v)), self.to_pos((1, v)))
        p.drawLine(self.to_pos((0, 0)), self.to_pos((1, 1)))
        table = _spline(tuple(self.points))
        path = QPainterPath(self.to_pos(self.points[0]))
        for i in range(1, 257):
            path.lineTo(self.to_pos((i/256, table[round(i*65535/256)])))
        p.setPen(QPen(QColor(self.color), 2))
        p.drawPath(path)
        p.setBrush(QColor('#191919'))
        for point in self.points:
            p.drawEllipse(self.to_pos(point), 4, 4)
        p.end()

    def mousePressEvent(self, event):
        pos = event.position()
        x, y = self.to_point(pos)
        i = min(range(len(self.points)), key=lambda j: abs(self.points[j][0]-x))
        near = abs(self.points[i][0]-x)*(self.width()-18) < 7
        if event.button() == Qt.RightButton:
            if near and 0 < i < len(self.points)-1:
                del self.points[i]
                self.edited.emit(self.points)
                self.update()
        elif event.button() == Qt.LeftButton:
            if not near and len(self.points) < 64:
                self.points.append((x, y))
                self.points.sort()
                i = self.points.index((x, y))
            self.drag = i
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        x, y = self.to_point(event.position())
        if self.drag is not None:
            i = self.drag
            if i in (0, len(self.points)-1):
                x = self.points[i][0]
            else:
                x = max(self.points[i-1][0]+.001, min(x, self.points[i+1][0]-.001))
            self.points[i] = (x, y)
            self.update()
        self.coord.emit(f'输入 {round(x*255):03d}   →   输出 {round(y*255):03d}')

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.drag = None
            self.edited.emit(self.points)


def _button(title, action):
    button = QPushButton(title)
    button.setAutoDefault(False)
    button.clicked.connect(action)
    return button


def _choice(names):
    combo = QComboBox()
    combo.addItems(names)
    return combo


def _line(*widgets):
    row = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            row.addStretch()
        else:
            row.addWidget(widget)
    return row


class Panel(QDialog):
    """Live Studio workspace. The host remains the single source of truth."""
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWindowTitle('专业显影   /   RAW II')
        self.setModal(False)
        self.resize(1060, 690)
        self.opts = {}
        self.controls = {}
        self.picking = None
        self.last_frame = None
        self.poll = QTimer(self, interval=180)
        self.poll.timeout.connect(self.refresh)
        self.pending = QTimer(self, singleShot=True, interval=110)
        self.pending.timeout.connect(self._commit)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        left = QVBoxLayout()
        self.overlay = _choice(['正常显示', '警示条纹  ·  红高光 / 蓝阴影', '焦点峰值'])
        self.compare = _button('原片', self._redraw)
        self.compare.setCheckable(True)
        self.reading = QLabel('在预览上移动以测量 RGB')
        left.addLayout(_line(self.overlay, self.compare, None))
        self.preview = _Preview()
        self.preview.sampled.connect(self._pick)
        self.preview.reading.connect(self.reading.setText)
        left.addWidget(self.preview, 3)
        left.addWidget(self.reading)
        self.monitor = _choice(['RGB 直方图', '亮度波形', 'RGB 分量波形', '矢量示波器'])
        self.clipping = QLabel()
        self.clipping.setToolTip('来自缩放预览。近黑：三个通道均 ≤ 3；近白：任一通道 ≥ 254。')
        left.addLayout(_line(self.monitor, None, self.clipping))
        self.scopes = _Scopes()
        left.addWidget(self.scopes, 1)
        outer.addLayout(left, 3)
        right = QVBoxLayout()
        right.addLayout(_line(QLabel('RAW II    /    专业显影'), None, _button('全部复位', self._reset)))
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(372)
        right.addWidget(self.tabs, 1)
        outer.addLayout(right, 2)

        page = self._page('显影')
        self.gamut = _choice(['sRGB', 'Display P3  ·  D65', 'Rec. 2020'])
        self.demosaic = _choice(['LibRaw 默认', 'DCB 增强  ·  Bayer'])
        if getattr(host, 'paths', None) and 'index' in getattr(host, 's', {}):
            from rawengine import is_raw
            can_decode = is_raw(host.paths[host.s['index']])
            self.gamut.setEnabled(can_decode)
            self.demosaic.setEnabled(can_decode)
        form = QFormLayout()
        form.addRow('RAW 线性色域', self.gamut)
        form.addRow('去马赛克', self.demosaic)
        page.addLayout(form)
        self._note(page, '仅 RAW 可重新解码。宽色域在线性光下显影，压缩越界色后回到 sRGB；不改变文件输出配置。')
        self._sliders(page, [('recovery', '高光恢复', 0, 100)])
        self._note(page, '非零时重建 RAW 高光并压缩亮部；已显影图像仅压缩亮部，不能找回全白区域。')
        self._sliders(page, [('kelvin', '色温 K', 1799, 25000, 1799), ('wbTint', '绿 / 洋红', -100, 100)])
        self.wb_button = _button('白平衡吸管', lambda: self._start_pick('wb'))
        self.wb_button.setCheckable(True)
        page.addLayout(_line(self.wb_button, _button('恢复原白平衡', self._clear_wb)))
        self.wb_info = self._note(page, '')
        self._note(page, '手动 K 值以 RAW 日光白平衡或已显影图像的 D65 为基准。吸管在未调色原片上取 5 × 5 中性灰，并替换手动色温。')
        page.addStretch()

        page = self._page('细节')
        self._sliders(page, [('sharpen', '锐化', 0, 150), ('radius', '半径 px', 3, 40, 10),
                             ('mask', '边缘蒙版', 0, 100), ('noise', '明度降噪', 0, 100),
                             ('colorNoise', '色彩降噪', 0, 100), ('texture', '纹理', -100, 100),
                             ('clarity', '清晰度', -100, 100), ('dehaze', '去雾', -100, 100)])
        self._note(page, '半径与边缘蒙版作用于锐化。正向去雾估计大气光与局部透射率，负值增加薄雾。缩放预览与原尺寸的像素半径不同。')
        page.addStretch()

        page = self._page('光学')
        paths = getattr(host, 'paths', ())
        index = getattr(host, 's', {}).get('index', -1)
        self.capture = optics.metadata(paths[index] if paths and 0 <= index < len(paths) else None)
        self.camera_info = self._note(page, '')
        self.camera_info.setTextFormat(Qt.PlainText)
        self.camera_info.setText(optics.describe(self.capture))
        self.lens_list = QComboBox()
        self.lens_list.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        page.addWidget(self.lens_list)
        self.match_lens = _button('匹配镜头', self._match_lens)
        self.match_lens.setCheckable(True)
        self.load_lens = _button('载入', self._load_lens)
        self.save_lens = _button('保存自制', self._save_lens)
        self.remove_lens = _button('删除', self._remove_lens)
        page.addLayout(_line(self.match_lens, self.load_lens, self.save_lens, self.remove_lens))
        self.lens_status = self._note(page, '')
        self.lens_status.setTextFormat(Qt.PlainText)
        self.lens_list.currentIndexChanged.connect(self._lens_selection)
        self._populate_lenses()
        self._sliders(page, [('distortion', '径向畸变', -100, 100), ('vignette', '暗角补偿', -100, 100),
                             ('caRed', '红 / 青色差', -100, 100), ('caBlue', '蓝 / 黄色差', -100, 100),
                             ('defringe', '抑制紫边', 0, 100)])
        self._note(page, '仅保存以上五项自制校正。以绿色为基准，每格调整红或蓝通道的径向采样比例 0.01%。紫边抑制针对高反差细边。')
        self.straighten = _button('自动估算地平线并拉直', self._straighten)
        page.addWidget(self.straighten)
        self.horizon_status = self._note(page, '根据原片 ±15° 内的长直线估算，替换旋转角度。请核对结果。')
        self._sliders(page, [('horizontal', '水平透视', -100, 100), ('vertical', '垂直透视', -100, 100),
                             ('rotate', '旋转 °', -1800, 1800), ('zoom', '缩放 %', 100, 300, 100)])
        self.fill = QCheckBox('自动放大以消除空边')
        self.fill.toggled.connect(lambda enabled: self._set('fill', enabled, True))
        page.addWidget(self.fill)
        self._note(page, '畸变、透视和旋转合并为一次采样，保持输出尺寸。关闭填充时空边为黑色或透明。')
        page.addStretch()

        page = self._page('点颜色')
        self.point_button = _button('吸取颜色', lambda: self._start_pick('point'))
        self.point_button.setCheckable(True)
        page.addLayout(_line(self.point_button, _button('清除颜色', self._clear_point)))
        self.point_info = QLabel()
        page.addWidget(self.point_info)
        self._sliders(page, [('range', '范围', 1, 100, 35), ('hue', '色相 °', -180, 180),
                             ('chroma', '饱和度', -100, 100), ('lightness', '明度', -100, 100)])
        self._note(page, '取样来自当前预览。按 OKLab 颜色距离柔和选取，在 OKLCh 中旋转色相。若已应用胶片或局部工具，预览颜色可能与显影输入不同。')
        page.addStretch()

        page = self._page('曲线')
        self.channel = _choice(['RGB', 'R', 'G', 'B'])
        page.addLayout(_line(self.channel, None, _button('重置通道', lambda: self._save_curve([]))))
        self.curve = _Curve()
        self.coordinates = QLabel('输入 000   →   输出 000')
        self.curve.coord.connect(self.coordinates.setText)
        self.curve.edited.connect(self._save_curve)
        page.addWidget(self.curve, 1)
        page.addWidget(self.coordinates)
        self._note(page, '单击添加控制点，拖动调整；右键移除。每通道最多 64 点，端点可上下移动。')
        right.addLayout(_line(QLabel('更改自动记录到历史'), None, _button('完成', self.close)))
        self.channel.currentIndexChanged.connect(self._load_curve)
        self.gamut.currentIndexChanged.connect(lambda i: self._set('gamut', ('srgb', 'p3', '2020')[i], 'srgb'))
        self.demosaic.currentIndexChanged.connect(lambda i: self._set('demosaic', 'dcb' if i else '', ''))
        self.overlay.currentIndexChanged.connect(self._redraw)
        self.monitor.currentIndexChanged.connect(self._redraw)
        self.tabs.currentChanged.connect(self._cancel_pick)
        self._load()

    def _populate_lenses(self, matching=False, select=''):
        config = getattr(self.host, 'config', None)
        self.lens_list.clear()
        self.lens_list.addItem('自制校正   ·   选择后载入')
        self.save_lens.setEnabled(config is not None)
        try:
            entries = optics.profiles(config)
        except ValueError as exc:
            self.lens_status.setText(str(exc))
            self.save_lens.setEnabled(False)
            return
        for entry in entries:
            exact = optics.matches(self.capture, entry['source'])
            if matching and not exact:
                continue
            self.lens_list.addItem(('匹配   ·   ' if exact else '手动   ·   ') + entry['name'], entry)
            if entry['name'] == select:
                self.lens_list.setCurrentIndex(self.lens_list.count()-1)
        if matching and self.lens_list.count() == 2:
            self.lens_list.setCurrentIndex(1)
        elif matching and self.lens_list.count() == 1:
            self.lens_status.setText('没有机身、镜头、焦距及光圈一致的配置。')
        elif not select:
            self.lens_status.setText('仅列出匹配项，请选择后载入。' if matching else
                                     '仅使用本机自制配置。匹配只筛选，不自动应用。')

    def _lens_selection(self):
        entry = self.lens_list.currentData()
        self.load_lens.setEnabled(bool(entry))
        self.remove_lens.setEnabled(bool(entry))
        if entry:
            self.lens_status.setText('来源：' + optics.describe(entry['source']))
        else:
            self.lens_status.clear()

    def _match_lens(self):
        if self.match_lens.isChecked() and not optics.known_lens(self.capture):
            self.match_lens.setChecked(False)
            self.lens_status.setText('缺少可识别的镜头型号，仅可手动选择并确认。')
            return
        self._populate_lenses(self.match_lens.isChecked())

    def _save_lens(self):
        name, ok = QInputDialog.getText(self, '保存自制校正', '配置名称（最多 60 字）')
        if not ok:
            return
        try:
            entry = optics.make_profile(name, self.capture, self.opts)
            entries = optics.profiles(self.host.config)
            if any(p['name'].casefold() == entry['name'].casefold() for p in entries):
                raise ValueError('同名配置已存在，请另取名称或先删除原配置。')
            optics.store_profiles(self.host.config, entries + [entry])
        except ValueError as exc:
            self.lens_status.setText(str(exc))
            return
        self.match_lens.setChecked(False)
        self._populate_lenses(select=entry['name'])

    def _remove_lens(self):
        entry = self.lens_list.currentData()
        if not entry or QMessageBox.question(self, '删除自制校正', '删除所选配置？已应用的照片不受影响。',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            entries = optics.profiles(self.host.config)
            optics.store_profiles(self.host.config, [p for p in entries if p != entry])
            self._populate_lenses(self.match_lens.isChecked())
        except ValueError as exc:
            self.lens_status.setText(str(exc))

    def _load_lens(self):
        entry = self.lens_list.currentData()
        if not entry:
            return
        if not optics.matches(self.capture, entry['source']):
            if QMessageBox.question(self, '手动载入自制校正',
                    '拍摄参数不匹配或镜头未知。仍要用所选配置替换五项光学校正吗？',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        for key in optics.LIMITS:
            self.opts.pop(key, None)
        self.opts.update(entry['corrections'])
        self._commit()

    def _straighten(self):
        image = self.host.provider.original
        angle = None if image.isNull() else optics.horizon(_pixels(
            image.scaled(1280, 1280, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if max(image.width(), image.height()) > 1280 else image))
        if angle is None:
            self.horizon_status.setText('未找到方向一致的长直线，保留当前角度。')
            return
        value = round(angle*10)
        self._set('rotate', value, 0)
        self.horizon_status.setText(f'原片估算：{value/10:+.1f}°。请核对水平线，必要时手动微调。')

    def _page(self, title):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(13)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, title)
        return layout

    @staticmethod
    def _note(layout, text):
        note = QLabel(text)
        note.setWordWrap(True)
        layout.addWidget(note)
        return note

    def _sliders(self, page, controls):
        for key, label, low, high, *default in controls:
            scale = 10 if key in ('rotate', 'radius') else 1
            slider = QSlider(Qt.Horizontal)
            slider.setRange(low, high)
            slider.setObjectName(key)
            value = QDoubleSpinBox() if scale == 10 else QSpinBox()
            if scale == 10:
                value.setDecimals(1)
                value.setRange(low/scale, high/scale)
                value.setSingleStep(.1)
            else:
                value.setRange(low, high)
            if key == 'kelvin':
                value.setSpecialValueText('原片')
                value.setSingleStep(50)
            value.setKeyboardTracking(False)
            value.setFixedWidth(84)
            name = QLabel(label)
            name.setFixedWidth(72)
            page.addLayout(_line(name, slider, value))
            self.controls[key] = (slider, value, scale, default[0] if default else 0)
            slider.valueChanged.connect(lambda n, k=key: self._sync_slider(k, n))
            slider.sliderReleased.connect(self._commit)
            value.valueChanged.connect(lambda n, s=slider, z=scale: s.setValue(round(n*z)))

    def _sync_slider(self, key, n):
        slider, value, scale, default = self.controls[key]
        with QSignalBlocker(value):
            value.setValue(n/scale if scale > 1 else n)
        if key == 'kelvin':
            self.opts.pop('wb', None)
        self._set(key, n, default, slider.isSliderDown())

    def _set(self, key, value, default, delay=False):
        if value == default:
            self.opts.pop(key, None)
        else:
            self.opts[key] = value
        if delay:
            self.pending.start()
        else:
            self._commit()

    def _commit(self):
        self.pending.stop()
        if self.opts != self.host.proSettings('develop'):
            self.host.setPro('develop', deepcopy(self.opts))
        self._load()

    def _reset(self):
        self.opts = {}
        self._commit()
        self._cancel_pick()

    def _load(self):
        self.opts = self.host.proSettings('develop')
        for key, (slider, value, scale, default) in self.controls.items():
            v = round(number(self.opts, key, slider.minimum(), slider.maximum(), default))
            with QSignalBlocker(slider), QSignalBlocker(value):
                slider.setValue(v)
                value.setValue(v/scale if scale > 1 else v)
        with QSignalBlocker(self.gamut), QSignalBlocker(self.demosaic), QSignalBlocker(self.fill):
            self.gamut.setCurrentIndex({'p3': 1, '2020': 2}.get(str(self.opts.get('gamut')), 0))
            self.demosaic.setCurrentIndex(int(self.opts.get('demosaic') == 'dcb'))
            self.fill.setChecked(bool(self.opts.get('fill', True)))
        self.wb_info.setText('已应用中性灰取样' if self.opts.get('wb') else '手动色温' if self.opts.get('kelvin') else '原片白平衡')
        point = self.opts.get('point')
        self.point_info.setText('目标 RGB   ' + str(point) if point else '请从左侧预览吸取颜色')
        for key in ('range', 'hue', 'chroma', 'lightness'):
            for widget in self.controls[key][:2]:
                widget.setEnabled(bool(point))
        self._load_curve()

    def _load_curve(self):
        curves = self.opts.get('curves', {})
        data = curves.get(self.channel.currentText()) if isinstance(curves, dict) else []
        self.curve.points = list(_points(data))
        self.curve.color = ('#eeeeee', *_SCOPE_COLORS)[self.channel.currentIndex()]
        self.curve.update()

    def _save_curve(self, points):
        curves = self.opts.get('curves')
        if not isinstance(curves, dict):
            curves = {}
        key = self.channel.currentText()
        if points:
            curves[key] = [list(point) for point in points]
        else:
            curves.pop(key, None)
        self._set('curves', curves, {})

    def _clear_wb(self):
        for key in ('kelvin', 'wbTint', 'wb'):
            self.opts.pop(key, None)
        self._commit()
        self._cancel_pick()

    def _clear_point(self):
        for key in ('point', 'range', 'hue', 'chroma', 'lightness'):
            self.opts.pop(key, None)
        self._commit()
        self._cancel_pick()

    def _start_pick(self, kind):
        if self.picking == kind:
            return self._cancel_pick()
        self.picking = kind
        self.compare.setEnabled(False)
        self.compare.setChecked(False)
        self.preview.setCursor(Qt.CrossCursor)
        self._redraw()
        self.reading.setText('单击原片上的中性灰区域' if kind == 'wb' else '单击预览选取目标色')

    def _cancel_pick(self):
        self.wb_button.setChecked(False)
        self.point_button.setChecked(False)
        self.compare.setEnabled(True)
        self.picking = None
        self.preview.unsetCursor()
        self._redraw()

    def _pick(self, patch):
        if self.picking == 'wb':
            gains = white_sample(patch)
            if gains is None:
                self.reading.setText('该区域太暗或已剪切，请重新取样')
                return
            self.opts.pop('kelvin', None)
            self.opts.pop('wbTint', None)
            self.opts['wb'] = gains
        elif self.picking == 'point':
            self.opts['point'] = np.rint(np.median(patch, axis=0)).astype(int).tolist()
        else:
            return
        self._commit()
        self._cancel_pick()

    def _redraw(self):
        self.last_frame = None
        self.refresh()

    def refresh(self):
        if not self.pending.isActive() and self.opts != self.host.proSettings('develop'):
            self._load()
        original = self.picking == 'wb' or self.compare.isChecked()
        image = self.host.provider.original if original else self.host.provider.image
        key = image.cacheKey(), original
        if key == self.last_frame:
            return
        self.last_frame = key
        self.preview.update_image(image, 0 if self.picking else self.overlay.currentIndex())
        self.clipping.setText(self.scopes.set_data(image, self.monitor.currentIndex()))

    def showEvent(self, event):
        super().showEvent(event)
        self._redraw()
        self.poll.start()

    def hideEvent(self, event):
        self.poll.stop()
        if self.pending.isActive():
            self._commit()
        super().hideEvent(event)

    def shutdown(self):
        self.pending.stop()
        self.poll.stop()
        self.preview.update_image(QImage(), 0)
        self.last_frame = None
        self.close()
