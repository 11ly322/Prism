"""Non-destructive local edits in cropped sRGB space.

Recipes contain ordered layers. Each layer has a list of additive, subtractive
or intersecting parts and either a grade or a repair method. Point positions
are fractions of width/height; brush radius is a fraction of the short side.
YuNet landmarks and GrabCut outlines are frozen at selection time, so export
never depends on re-detection, face ordering or a random GrabCut seed.
"""
from __future__ import annotations

import math
import numpy as np
import cv2 as cv
from PIL import Image
import portrait


def _num(value, low=0., high=1.):
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('Expected a finite number')
    return min(high, max(low, float(value)))


def _points(points, w, h):
    p = np.asarray(points, np.float32).reshape(-1, 2)
    if not len(p) or not np.isfinite(p).all():
        raise ValueError('Empty or invalid coordinates')
    return np.clip(p, 0, 1) * np.float32([max(0, w-1), max(0, h-1)])


def _small(rgb, limit=768):
    h, w = rgb.shape[:2]
    if max(h, w) > limit:
        scale = limit / max(h, w)
        rgb = cv.resize(rgb, (max(1, round(w*scale)), max(1, round(h*scale))), interpolation=cv.INTER_AREA)
    return cv.convertScaleAbs(rgb, alpha=1/257) if rgb.dtype == np.uint16 else rgb


def faces(rgb):
    """Return serializable normalized boxes and landmarks, left to right."""
    h, w = rgb.shape[:2]
    result = [(f[:14].reshape(7, 2) / [w, h]).ravel().tolist() for f in portrait._faces(rgb)]
    return sorted(result, key=lambda f: f[0])


def _face(part, w, h):
    f = np.asarray(part['face'], np.float32).reshape(7, 2)
    if not np.isfinite(f).all() or np.max(np.abs(f)) > 2 or np.min(f[1]) <= 0:
        raise ValueError('Invalid face')
    return (f * np.float32([w, h])).ravel()


def _outlines(binary, min_area=6):
    h, w = binary.shape
    contours, _ = cv.findContours(binary, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
    rings = []
    for c in sorted(contours, key=cv.contourArea, reverse=True):
        if cv.contourArea(c) < min_area:
            break
        poly = cv.approxPolyDP(c, .85, True).reshape(-1, 2)
        if len(poly) >= 3:
            rings.append(np.round(poly / [max(w-1, 1), max(h-1, 1)], 6).tolist())
    return rings


def select(rgb, kind='subject', rect=((.04, .04), (.96, .96))):
    """Classical region selection. Return editable outlines, never an inferred label."""
    small = _small(rgb, 600)
    h, w = small.shape[:2]
    if min(w, h) < 12:
        return []
    if kind == 'sky':
        hue, sat, val = cv.split(cv.cvtColor(small, cv.COLOR_RGB2HSV))
        likely = (((hue >= 86) & (hue <= 125) & (val > 85)) | ((sat < 46) & (val > 155)))
        _, labels = cv.connectedComponents(cv.morphologyEx(likely.astype('B'), cv.MORPH_OPEN, np.ones((3, 3), 'B')))
        foreground = np.isin(labels, np.unique(labels[0])) & (labels != 0)
    else:
        (x, y), (right, bottom) = np.rint(np.sort(_points(rect, w, h), axis=0)).astype(int).tolist()
        if min(right-x, bottom-y) < 4 or small.std(axis=(0, 1)).max() < 1:
            return []
        labels = np.zeros((h, w), 'B')
        cv.grabCut(small, labels, (x, y, right-x, bottom-y), None, None, 4, cv.GC_INIT_WITH_RECT)
        foreground = (labels & 1) != 0
    return _outlines(foreground.astype('B'), max(6, w*h*.0001))


def spots(rgb, sensitivity=50, wires=False):
    """Find small contrasting blobs, or long thin ridges; return candidates, not edits."""
    gray = cv.cvtColor(_small(rgb, 1400), cv.COLOR_RGB2GRAY)
    h, w = gray.shape
    size = min(h, w)
    if size < 12:
        return []
    r = max(3, round(size*(.006 if wires else .014)))
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (2*r+1, 2*r+1))
    diff = cv.max(cv.morphologyEx(gray, cv.MORPH_BLACKHAT, kernel),
                  cv.morphologyEx(gray, cv.MORPH_TOPHAT, kernel))
    threshold = 55 - _num(sensitivity, 0, 100)*.48
    binary = (diff > threshold).astype('B')
    if wires:
        length = max(18, round(size*.19))
        lines = cv.HoughLinesP(binary, 1, np.pi/360, max(15, length//2),
                               minLineLength=length, maxLineGap=max(3, r))
        if lines is None:
            return []
        mask = np.zeros_like(binary)
        # Keep only actual ridge pixels near straight runs, not intervening gaps.
        for line in lines[:128, 0]:
            cv.line(mask, line[:2], line[2:], 1, max(2, r))
        return _outlines(cv.dilate(mask & binary, np.ones((3, 3), 'B')), 10)
    count, labels, stats, _ = cv.connectedComponentsWithStats(binary)
    candidates = []
    for i in range(1, count):
        x, y, a, b, area = stats[i].tolist()
        if 3 <= area <= np.pi*r*r and area >= a*b*.42 and max(a, b) <= 2.2*min(a, b):
            roi = np.s_[max(0, y-b):y+2*b, max(0, x-a):x+2*a]
            if np.count_nonzero(binary[roi]) > 1.45*area:
                continue
            candidates.append((float(diff[y:y+b, x:x+a].max()) * math.sqrt(area), i))
    chosen = [i for _, i in sorted(candidates, reverse=True)[:80]]
    return _outlines(cv.dilate(np.isin(labels, chosen).astype('B'), np.ones((3, 3), 'B')), 2)


def _ramp(x):
    x = np.clip(x, 0, 1)
    return x*x*(3-2*x)


def _person(part, x, y, w, h, feather):
    f = _face(part, w, h)
    left, top, fw, fh = f[:4]
    eyes = f[4:8].reshape(2, 2)
    mouth = f[10:14].reshape(2, 2)
    dx, dy = eyes[1]-eyes[0]
    angle = math.atan2(dy, dx)
    c, s = math.cos(angle), math.sin(angle)

    def oval(center, rx, ry):
        a, b = x-center[0], y-center[1]
        d = np.sqrt(((a*c+b*s)/max(1, rx))**2 + ((b*c-a*s)/max(1, ry))**2)
        return _ramp((1-d)/max(.05, feather))

    zone = part.get('zone', 'face')
    eye = np.maximum(*(oval(p, .18*fw, .092*fh) for p in eyes))
    lip = oval(mouth.mean(axis=0), max(.18*fw, .65*np.linalg.norm(mouth[1]-mouth[0])), .095*fh)
    if zone == 'eyes':
        return eye
    if zone == 'lips':
        return lip
    if zone == 'brows':
        return np.maximum(*(oval(p+[s*.105*fh, -c*.105*fh], .21*fw, .062*fh) for p in eyes))
    if zone == 'nose':
        return oval(f[8:10], .15*fw, .14*fh)
    face = oval((left+fw*.5, top+fh*.49), .53*fw, .54*fh)
    return face*(1-eye)*(1-lip) if zone == 'skin' else face


def _brush(points, radius, feather, w, y0, y1):
    # Distance to a continuous polyline supports single clicks and soft, even strokes.
    pad = math.ceil(radius)+2
    xlo, ylo = np.floor(points.min(axis=0)).astype(int)-pad
    xhi, yhi = np.ceil(points.max(axis=0)).astype(int)+pad+1
    a, b = max(0, xlo), min(w, xhi)
    c, d = max(y0-pad, ylo), min(y1+pad, yhi)
    mask = np.zeros((y1-y0, w), np.float32)
    if d <= y0 or c >= y1:
        return mask
    path = np.ones((d-c, b-a), 'B')
    pts = np.rint(points-[a, c]).astype('i')
    if len(pts) == 1:
        cv.circle(path, pts[0], 0, 0, -1)
    else:
        cv.polylines(path, [pts], False, 0, 1)
    dist = cv.distanceTransform(path, cv.DIST_L2, 5)
    start, stop = max(c, y0), min(d, y1)
    mask[start-y0:stop-y0, a:b] = _ramp((radius+.5-dist[start-c:stop-c])/max(1., radius*feather))
    return mask


def _part(rgb, p, y0, y1):
    h, w = rgb.shape[:2]
    y = np.arange(y0, y1, dtype='f')[:, None]
    x = np.arange(w, dtype='f')[None, :]
    feather = _num(p.get('feather', .35))
    kind = p['type']
    if kind in ('brush', 'outline') and (y0 or y1 != h):
        # Clipping a polyline before rasterizing shifts its Bresenham phase.
        return _part(rgb, p, 0, h)[y0:y1]
    if kind == 'person':
        return _person(p, x, y, w, h, feather)
    if kind == 'outline':
        sigma = min(32, feather*min(w, h)*.012)
        pad = math.ceil(4*sigma)
        mask = np.zeros((y1-y0+2*pad, w), 'f')
        contours = [np.rint(_points(r, w, h)-[0, y0-pad]).astype('i') for r in p['rings'] if len(r) >= 3]
        if contours:
            cv.fillPoly(mask, contours, 1.)
        if pad:
            mask = cv.GaussianBlur(mask, (0, 0), sigma)
        return mask[pad:pad+y1-y0]
    if kind in ('color', 'luma'):
        unit = rgb[y0:y1].astype('f')/np.iinfo(rgb.dtype).max
        width = _num(p.get('tolerance', .16), .001, 1.)
        if kind == 'luma':
            lum = cv.transform(unit, np.float32([[.2126, .7152, .0722]]))
            if 'bounds' in p:
                lo, hi = sorted(_num(v) for v in p['bounds'])
                return _ramp((np.minimum(lum-lo, hi-lum)+.001)/max(.001, (hi-lo)*feather*.5))
            dist = np.abs(lum-_num(p['sample']))
        else:
            sample = np.float32([_num(v) for v in p['sample']]).reshape(1, 1, 3)
            lab = cv.cvtColor(unit, cv.COLOR_RGB2Lab)-cv.cvtColor(sample, cv.COLOR_RGB2Lab)
            dist = np.sqrt(np.sum(lab*lab, axis=2)) / 125
        return _ramp((width-dist)/max(.001, width*feather))
    pts = _points(p['points'], w, h)
    if kind == 'brush':
        return _brush(pts, max(.75, _num(p['radius'], 0, .5)*min(w, h)), feather, w, y0, y1)
    dx, dy = pts[-1] - pts[0]
    a, b = x-pts[0, 0], y-pts[0, 1]
    if kind == 'linear':
        t = (a*dx+b*dy)/max(1., dx*dx+dy*dy)
        return 1-_ramp((t-.5)/max(.01, feather)+.5)
    if kind == 'radial':
        angle = math.radians(_num(p.get('angle', 0), -180, 180))
        c, s = math.cos(angle), math.sin(angle)
        d = np.sqrt(((a*c+b*s)/max(1., abs(dx)))**2 + ((b*c-a*s)/max(1., abs(dy)))**2)
        return _ramp((1-d)/max(.001, feather))
    raise ValueError('Unknown mask type')


def mask_for(rgb, layer, y0=0, y1=None):
    """Compose normalized parts against the unmodified base, optionally in strips."""
    h, w = rgb.shape[:2]
    if y1 is None:
        y1 = h
    result = np.zeros((y1-y0, w), 'f')
    if not layer.get('parts'):
        return result
    for p in layer['parts']:
        rows = h if p['type'] in ('brush', 'outline') else max(32, 524288//w)
        for start in range(y0, y1, rows):
            stop = min(y1, start+rows)
            a = _part(rgb, p, start, stop)
            if p.get('invert'):
                a = 1-a
            a *= _num(p.get('density', 1))
            op = p.get('op', 'add')
            dst = result[start-y0:stop-y0]
            if op == 'subtract':
                dst *= 1-a
            elif op == 'intersect':
                dst *= a
            else:
                np.maximum(dst, a, out=dst)
    if layer.get('invert'):
        np.subtract(1., result, out=result)
    result *= _num(layer.get('opacity', 1))
    return result


_ADJUST = {'ev': '曝光 EV', 'contrast': '对比度', 'highlights': '高光', 'shadows': '阴影',
           'whites': '白色色阶', 'blacks': '黑色色阶', 'temp': '色温', 'tint': '色调',
           'sat': '饱和度', 'hue': '色相', 'texture': '纹理', 'clarity': '清晰度'}
_DETAILS = ['磨皮', '淡斑', '匀肤', '眼袋', '补光', '保留纹理']


def _grade(src, base, y0, params):
    """Work in float sRGB except exposure, whose stops operate on linear light."""
    top = np.iinfo(src.dtype).max
    rgb = src.astype('f')/top
    ev = _num(params.get('ev', 0), -5, 5)
    if ev:
        linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4) * 2**ev
        rgb = np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055)
    def strength(k):
        return _num(params.get(k, 0), -100, 100)/100
    temp, tint = strength('temp'), strength('tint')
    rgb *= np.float32([1+.2*temp+.09*tint, 1-.14*tint, 1-.2*temp+.09*tint])
    lum = np.clip(cv.cvtColor(rgb, cv.COLOR_RGB2GRAY), 0, 1)
    dark = 1-lum
    delta = .23*(strength('whites')*lum**3 + strength('blacks')*dark**3 +
                 3*lum*dark*(strength('shadows')*dark+strength('highlights')*lum))
    delta += (lum-.45)*strength('contrast')*.85
    # Read unchanged luminance including a halo; no block seams or accumulated halos.
    for key, scale in [('texture', .0014), ('clarity', .012)]:
        if not strength(key):
            continue
        radius = min(64, max(1, round(scale*min(base.shape[:2]))))
        start = max(0, y0-radius)
        light = cv.cvtColor(base[start:y0+len(src)+radius], cv.COLOR_RGB2GRAY).astype('f')/top
        band = light-cv.blur(light, (2*radius+1,)*2)
        delta += strength(key)*band[y0-start:y0-start+len(src)]
    rgb += delta[..., None]
    if strength('sat'):
        gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
        rgb += (rgb-gray[..., None])*strength('sat')
    if params.get('hue'):
        hsv = cv.cvtColor(np.clip(rgb, 0, 1), cv.COLOR_RGB2HSV)
        hsv[..., 0] = (hsv[..., 0] + _num(params['hue'], -180, 180)) % 360
        rgb = cv.cvtColor(hsv, cv.COLOR_HSV2RGB)
    return np.clip(rgb, 0, 1)*top


def _blend(dst, new, alpha):
    alpha = alpha[..., None]
    dst[:] = np.rint(np.clip(dst + (new.astype('f', copy=False)-dst)*alpha, 0, np.iinfo(dst.dtype).max))


def _repair(out, base, layer):
    h, w = base.shape[:2]
    # Keep repair geometry distinct from opacity so faint strokes still heal the same source.
    mask = mask_for(base, dict(layer, opacity=1))
    area = (mask > .015).astype('B')
    x, y, rw, rh = cv.boundingRect(area)
    if not rw or not rh:
        return
    border = max(12, round(min(w, h)*.02))
    x0, x1 = max(0, x-border), min(w, x+rw+border)
    y0, y1 = max(0, y-border), min(h, y+rh+border)
    roi = np.s_[y0:y1, x0:x1]
    patch = out[roi]
    alpha = mask[roi]*_num(layer.get('opacity', 1))
    if layer['method'] == 'clone':
        anchor = layer['parts'][0]['points'][0]
        offset = _points([layer['source'], anchor], w, h)
        dx, dy = np.rint(offset[0]-offset[1]).astype(int)
        # Sample once before blending; overlapping source and target never feed back.
        sx, sy = np.arange(x0, x1)+dx, np.arange(y0, y1)+dy
        alpha *= ((sy >= 0) & (sy < h))[:, None] & ((sx >= 0) & (sx < w))[None, :]
        new = out[sy.clip(0, h-1)[:, None], sx.clip(0, w-1)[None, :]]
    else:
        hole = area[roi]
        if np.all(hole) or min(hole.shape) < 3:
            return
        # Navier-Stokes on individual float channels avoids 8-bit quantization of RAW.
        # Bound inpainting for broad removals, not for narrow scratches or dust.
        ratio = min(1., 900/math.sqrt(np.count_nonzero(hole)))
        size = tuple(max(3, round(v*ratio)) for v in hole.shape[::-1])
        if ratio < 1:
            hole = (cv.resize(hole.astype('f'), size, interpolation=cv.INTER_AREA) > 0).astype('B')
        radius = min(7, max(2, round(min(h, w)*.003*ratio)))
        new = np.empty_like(patch)
        for i in range(3):
            channel = patch[..., i].astype('f')
            if ratio < 1:
                channel = cv.resize(channel, size, interpolation=cv.INTER_AREA)
            result = cv.inpaint(channel, hole, radius, cv.INPAINT_NS)
            if ratio < 1:
                result = cv.resize(result, patch.shape[1::-1])
            new[..., i] = np.clip(np.rint(result), 0, np.iinfo(out.dtype).max)
    for start in range(0, len(patch), 128):
        sl = slice(start, start+128)
        _blend(patch[sl], new[sl], alpha[sl])


def _render(base, layers):
    out = base.copy(order='C')
    h, w = out.shape[:2]
    rows = max(32, 524288//w)
    for layer in layers:
        if not layer.get('parts') or not layer.get('enabled', True) or not layer.get('opacity', 1):
            continue
        if layer.get('method') in ('heal', 'clone'):
            _repair(out, base, layer)
            continue
        person = next((p for p in layer['parts'] if p['type'] == 'person'), None)
        amount = _num(layer.get('retouch', 0), 0, 100)/100
        params = layer.get('grade', {})
        grade_on = any(params.get(k) for k in _ADJUST)
        corrected = None
        if person and amount:
            corrected = out.copy()
            details = tuple(int(_num(n, 0, 100)) for n in layer.get('details', portrait.DEFAULT_DETAILS))
            portrait._retouch(corrected, _face(person, w, h), amount, details)
        if corrected is None and not grade_on:
            continue
        full = mask_for(base, layer)
        for y0 in range(0, h, rows):
            y1 = min(h, y0+rows)
            alpha = full[y0:y1]
            if not alpha.any():
                continue
            src = (corrected if corrected is not None else out)[y0:y1]
            new = _grade(src, base, y0, params) if grade_on else src
            _blend(out[y0:y1], new, alpha)
    return out


def apply(data, opts):
    """Render into an independent RGB image; preserve PIL alpha and metadata."""
    if not opts or not opts.get('layers'):
        return data
    pil = isinstance(data, Image.Image)
    if pil and data.mode not in ('RGB', 'RGBA'):
        raise ValueError('Expected RGB or RGBA image')
    base = np.asarray(data.convert('RGB') if pil else data)
    if base.ndim != 3 or base.shape[2] != 3 or base.dtype not in (np.uint8, np.uint16) or not base.size:
        raise ValueError('Expected nonempty RGB uint8/uint16')
    out = _render(base, opts['layers'])
    if not pil:
        return out
    image = Image.fromarray(out)
    if data.mode == 'RGBA':
        image.putalpha(data.getchannel('A'))
    image.info.update(data.info)
    return image


# The panel never writes through to Studio until the user accepts the draft.
from copy import deepcopy
import json
from weakref import WeakSet
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, QSize
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (QWidget, QDialog, QHBoxLayout, QVBoxLayout, QFormLayout,
                               QCheckBox, QComboBox, QPushButton, QLabel, QSlider,
                               QScrollArea, QTabWidget, QToolButton)

_PANELS = WeakSet()
_TOOLS = {'brush': '画笔', 'radial': '径向渐变', 'linear': '线性渐变', 'color': '颜色范围',
          'luma': '亮度范围', 'subject': '框选主体 · GrabCut', 'background': '框选背景 · GrabCut',
          'heal': '修复画笔 · 移除杂物', 'clone': '仿制图章'}
_ZONES = {'skin': '面部皮肤', 'face': '整张脸', 'eyes': '双眼', 'brows': '眉毛', 'nose': '鼻部', 'lips': '嘴唇'}
_HINTS = {'radial': '从中心拖到椭圆外接框的一角，设置长、短轴。',
          'linear': '从满强度一端拖向零强度一端。', 'color': '单击取色；调节范围控制 Lab 色差容限。',
          'luma': '单击取样亮度；调节范围控制容差。', 'subject': '框住主体，框外视作背景。可继续用画笔修边。',
          'background': '框住前景，选择其余背景。可继续用画笔修边。',
          'heal': '覆盖污点或杂物，松手后用周边像素修复。',
          'clone': '先单击设置源点，再到目标处涂抹。Alt + 单击重选源点。'}


def shutdown():
    for panel in list(_PANELS):
        try:
            panel.shutdown()
        except RuntimeError:
            pass  # Qt may already have deleted an application-owned widget.


def _image(rgb):
    h, w = rgb.shape[:2]
    return QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888).copy()


def _rgb(image):
    q = image.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(q.constBits(), 'B').reshape(q.height(), q.width(), 4)[:, :, :3].copy()


class _Canvas(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.frame = QImage()
        self.reset()
        self.setMinimumSize(255, 200)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)

    def reset(self):
        self.zoom, self.pan = 1., QPointF()
        self.stroke, self.drag, self.cursor_pos = [], None, None
        self.update()

    def box(self):
        w, h = self.frame.width(), self.frame.height()
        ratio = min(self.width()/max(1, w), self.height()/max(1, h))*self.zoom
        rw, rh = w*ratio, h*ratio
        return QRectF((self.width()-rw)/2+self.pan.x(), (self.height()-rh)/2+self.pan.y(), rw, rh)

    def position(self, xy):
        b = self.box()
        return QPointF(b.x()+xy[0]*b.width(), b.y()+xy[1]*b.height())

    def normalized(self, pos):
        b = self.box()
        return [round(_num((pos.x()-b.x())/max(1, b.width())), 6),
                round(_num((pos.y()-b.y())/max(1, b.height())), 6)]

    def wheelEvent(self, e):
        old = self.zoom
        self.zoom = min(12., max(1., old*1.2**(e.angleDelta().y()/120)))
        point = e.position()-QPointF(self.width()/2, self.height()/2)
        self.pan = point-(point-self.pan)*(self.zoom/old) if self.zoom > 1 else QPointF()
        self.update()

    def mousePressEvent(self, e):
        if not self.box().contains(e.position()) or self.frame.isNull():
            return
        if e.button() == Qt.MiddleButton:
            self.drag = e.position()
            return
        xy = self.normalized(e.position())
        if self.panel.tool.currentData() == 'clone' and (self.panel.source is None or e.modifiers() & Qt.AltModifier):
            self.panel.source = xy
            self.panel.status.setText('已取样。拖动画笔仿制。')
            self.update()
            return
        self.stroke = [xy]
        self.update()

    def mouseMoveEvent(self, e):
        self.cursor_pos = e.position()
        if self.drag is not None:
            self.pan += e.position()-self.drag
            self.drag = e.position()
        elif self.stroke:
            xy = self.normalized(e.position())
            if xy != self.stroke[-1]:
                self.stroke.append(xy)
        self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None
        if self.stroke:
            pts, self.stroke = self.stroke, []
            xy = self.normalized(e.position())
            if pts[-1] != xy:
                pts.append(xy)
            self.panel.draw(pts, e.button() == Qt.RightButton)
            self.update()

    def leaveEvent(self, event):
        self.cursor_pos = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#17181a'))
        if self.frame.isNull():
            painter.end()
            return
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = self.box()
        painter.drawImage(box, self.frame)
        painter.setClipRect(box)
        panel = self.panel
        tool = panel.tool.currentData()
        painter.setPen(QPen(QColor('white'), 1.3, Qt.DashLine))
        if panel.tabs.currentIndex() == 1 and not panel.before.isChecked():
            for i, face in enumerate(panel.detected):
                x, y, w, h = face[:4]
                rect = QRectF(self.position([x, y]), self.position([x+w, y+h]))
                painter.setPen(QPen(QColor('#ff4549') if i == panel.people.currentIndex() else QColor('white'), 2))
                painter.drawRect(rect)
                painter.drawText(rect.topLeft()+QPointF(3, 17), str(i+1))
        if tool == 'clone' and panel.source:
            p = self.position(panel.source)
            painter.drawEllipse(p, 8., 8.)
            painter.drawLine(p-QPointF(12, 0), p+QPointF(12, 0))
        radius = min(box.width(), box.height())*panel.sliders['radius'].value()/1000
        if self.cursor_pos and tool in ('brush', 'heal', 'clone'):
            painter.drawEllipse(self.cursor_pos, radius, radius)
        if self.stroke:
            a, b = self.position(self.stroke[0]), self.position(self.stroke[-1])
            if tool == 'radial':
                painter.translate(a)
                painter.rotate(panel.sliders['angle'].value())
                painter.drawEllipse(QPointF(), abs(a.x()-b.x()), abs(a.y()-b.y()))
            elif tool == 'linear':
                painter.drawLine(a, b)
            elif tool in ('subject', 'background'):
                painter.drawRect(QRectF(a, b).normalized())
            else:
                painter.setPen(QPen(QColor(240, 55, 60, 140), radius*2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.drawPolyline(QPolygonF([self.position(pt) for pt in self.stroke]))
        painter.end()


def _button(label, slot):
    button = QPushButton(label)
    button.setAutoDefault(False)
    button.clicked.connect(lambda: slot())
    return button


def _combo(items):
    combo = QComboBox()
    for key, text in items.items():
        combo.addItem(text, key)
    return combo


def _row(*items):
    row = QHBoxLayout()
    for item in items:
        row.addWidget(item)
    return row


class Panel(QDialog):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWindowTitle('局部编辑  /  蒙版 · 人像 · 修复')
        self.resize(1130, 760)
        self.base = None
        self.source = None
        self.detected = []
        self.layers = []
        self.history, self.future = [], []
        self.loading = True
        self.sliders, self.labels = {}, {}
        self.timer = QTimer(self, singleShot=True, interval=75)
        self.timer.timeout.connect(self.refresh)
        layout = QVBoxLayout(self)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 1)
        self.before = QCheckBox('调整前')
        self.overlay = QCheckBox('红色蒙版  O')
        self.overlay.setChecked(True)
        self.canvas = _Canvas(self)
        left.addLayout(_row(self.before, self.overlay, _button('适合窗口', self.canvas.reset)))
        left.addWidget(self.canvas, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        left.addWidget(self.status)
        left.addWidget(QLabel('滚轮缩放  ·  中键平移  ·  右键擦除  ·  Ctrl+Z 撤销'))
        side = QWidget()
        side.setFixedWidth(348)
        right = QVBoxLayout(side)
        right.setContentsMargins(3, 0, 3, 0)
        body.addWidget(side)
        self.stack = QComboBox()
        right.addWidget(self.stack)
        right.addLayout(_row(_button('＋ 新蒙版', self.new), _button('复制', self.duplicate), _button('删除', self.delete)))
        self.enabled = QCheckBox('启用')
        self.inverse = QCheckBox('反转')
        right.addLayout(_row(self.enabled, self.inverse, _button('退一笔', self.pop_part)))
        self.tool = _combo(_TOOLS)
        self.op = _combo({'add': '添加', 'subtract': '减去', 'intersect': '相交'})
        right.addLayout(_row(self.tool, self.op))
        common = QFormLayout()
        right.addLayout(common)
        self._slider(common, 'opacity', '图层强度', 0, 100, 100)
        self.tabs = QTabWidget()
        right.addWidget(self.tabs, 1)
        tools = self._tab('选区')
        self._slider(tools, 'radius', '半径 ‰', 1, 250, 32)
        self._slider(tools, 'feather', '羽化', 0, 100, 45)
        self._slider(tools, 'density', '密度', 1, 100, 100)
        self._slider(tools, 'angle', '旋转 °', -180, 180, 0)
        self._slider(tools, 'tolerance', '范围', 1, 100, 16)
        tools.addRow(QLabel('选区参数可修改最后一笔'))
        tools.addRow(_row(_button('AI 人物',lambda:self.segment(False)),_button('AI 背景',lambda:self.segment(True))))
        tools.addRow(_button('选择天空 · 顶部连通色', self.sky))
        tools.addRow(_button('自动框选主体 · GrabCut', lambda: self.grab([[.04, .04], [.96, .96]])))
        person = self._tab('人像')
        self.people, self.zone = QComboBox(), _combo(_ZONES)
        person.addRow(_button('检测人脸 · YuNet', self.detect))
        person.addRow('人物', self.people)
        person.addRow('分区', self.zone)
        person.addRow(_button('新建人物蒙版', self.make_face))
        self._slider(person, 'retouch', '精修强度', 0, 100, 0)
        for i, label in enumerate(_DETAILS):
            self._slider(person, 'detail'+str(i), label, 0, 100, 50)
        person.addRow(QLabel('精修适用于面部皮肤；眼唇请用调色。'))
        grade = self._tab('调色')
        for key, label in _ADJUST.items():
            limit = 500 if key == 'ev' else 180 if key == 'hue' else 100
            self._slider(grade, key, label, -limit, limit, 0)
        grade.addRow(_button('重置局部调色', self.neutral))
        heal = self._tab('修复')
        heal.addRow(_button('修复画笔 · 涂抹移除', lambda: self.choose('heal')))
        heal.addRow(_button('仿制图章 · 重新取样', lambda: self.choose('clone')))
        heal.addRow(QLabel('画笔大小与羽化在「选区」中调节'))
        self._slider(heal, 'sensitivity', '检测灵敏度', 0, 100, 55)
        heal.addRow(_button('检测污点', lambda: self.find(False)))
        heal.addRow(_button('检测细线 / 电线', lambda: self.find(True)))
        tip = QLabel('检测会建立独立修复层。先核对红色选区，用右键擦掉误检或删除该层；关闭叠加可查看修复效果。')
        tip.setWordWrap(True)
        heal.addRow(tip)
        self.commit = _button('应用', self.save)
        layout.addLayout(_row(_button('撤销', self.undo), _button('重做', self.redo),
                              _button('清空', self.clear), _button('取消', self.reject), self.commit))
        for key, fn in [('Ctrl+Z', self.undo), ('Ctrl+Y', self.redo), ('O', self.overlay.toggle)]:
            QShortcut(key, self, activated=fn)
        self.before.toggled.connect(self.schedule)
        self.overlay.toggled.connect(self.schedule)
        self.stack.currentIndexChanged.connect(self.sync)
        self.tool.currentIndexChanged.connect(self.hint)
        self.enabled.clicked.connect(self.flags)
        self.inverse.clicked.connect(self.flags)
        self.people.currentIndexChanged.connect(self.canvas.update)
        self.tabs.currentChanged.connect(self.canvas.update)
        _PANELS.add(self)

    def _tab(self, title):
        content = QWidget()
        form = QFormLayout(content)
        view = QScrollArea()
        view.setWidgetResizable(True)
        view.setWidget(content)
        self.tabs.addTab(view, title)
        return form

    def _slider(self, form, key, label, low, high, value):
        slider = QSlider(Qt.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        number = QLabel(str(value))
        number.setMinimumWidth(43)
        self.sliders[key], self.labels[key] = slider, number
        slider.valueChanged.connect(lambda v: self.change(key, v))
        form.addRow(label, _row(slider, number))

    def showEvent(self, event):
        super().showEvent(event)
        self.loading = True
        self.timer.stop()
        self.canvas.reset()
        self.canvas.frame = QImage()
        self.base = None
        self.source = None
        self.detected = []
        self.people.clear()
        self.before.setChecked(False)
        self.overlay.setChecked(True)
        self.history.clear()
        self.future.clear()
        self.last_key = None
        self.layers = deepcopy((self.host.proSettings('local') or {}).get('layers', []))
        for key in ('beforeLocal', 'original', 'image'):
            q = getattr(self.host.provider, key, None)
            if isinstance(q, QImage) and not q.isNull():
                if max(q.width(), q.height()) > 1152:
                    q = q.scaled(1152, 1152, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.base = _rgb(q)
                break
        self.rebuild()
        self.hint()
        self.refresh()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def shutdown(self):
        self.timer.stop()
        self.reject()
        self.base = None
        self.canvas.frame = QImage()

    def schedule(self):
        if not self.loading and self.base is not None:
            self.timer.start()

    def refresh(self):
        self.timer.stop()
        if self.base is None:
            self.status.setText('请等待照片预览加载完成后重新打开。')
            self.commit.setEnabled(False)
            return
        try:
            rgb = self.base if self.before.isChecked() else _render(self.base, self.layers)
            if self.overlay.isChecked() and not self.before.isChecked() and self.current():
                mask = mask_for(self.base, self.current())
                _blend(rgb, np.array([255, 36, 54], 'B'), .52*mask)
            self.canvas.frame = _image(rgb)
            self.canvas.update()
            self.commit.setEnabled(True)
        except (ValueError, TypeError, KeyError, IndexError, cv.error) as error:
            self.status.setText(f'无法预览，请撤销：{error}')
            self.commit.setEnabled(False)

    def save(self):
        self.before.setChecked(False)
        self.refresh()
        if not self.commit.isEnabled():
            return
        layers = [layer for layer in self.layers if layer.get('parts')]
        opts = {'layers': layers} if layers else {}
        json.dumps(opts, allow_nan=False)
        if self.host.setPro('local', deepcopy(opts)) is False:
            self.status.setText('未能提交。请确认照片已就绪或简化选区，草稿仍然保留。')
            return
        self.accept()

    def current(self):
        idx = self.stack.currentIndex()
        return self.layers[idx] if 0 <= idx < len(self.layers) else None

    def rebuild(self, index=-1):
        self.stack.blockSignals(True)
        self.stack.clear()
        for i, layer in enumerate(self.layers):
            self.stack.addItem(f"{i+1:02}    {layer.get('name', '蒙版')}  ·  {len(layer['parts'])} 笔")
        self.stack.setCurrentIndex(index if index >= 0 else len(self.layers)-1)
        self.stack.blockSignals(False)
        self.sync()

    def sync(self):
        self.loading = True
        self.last_key = None
        layer = self.current() or {}
        self.enabled.setChecked(layer.get('enabled', True))
        self.inverse.setChecked(layer.get('invert', False))
        self.inverse.setEnabled(not layer.get('method'))
        self.sliders['opacity'].setValue(round(layer.get('opacity', 1)*100))
        for key in _ADJUST:
            self.sliders[key].setValue(round(layer.get('grade', {}).get(key, 0)*(100 if key == 'ev' else 1)))
            self.sliders[key].setEnabled(not layer.get('method'))
        skin = any(p['type'] == 'person' and p['zone'] in ('skin', 'face') for p in layer.get('parts', []))
        self.sliders['retouch'].setValue(layer.get('retouch', 0))
        self.sliders['retouch'].setEnabled(skin)
        for i, value in enumerate(layer.get('details', portrait.DEFAULT_DETAILS)):
            control = self.sliders['detail'+str(i)]
            control.setValue(value)
            control.setEnabled(skin)
        if layer.get('parts'):
            p = layer['parts'][-1]
            for key, scale in [('radius', 1000), ('angle', 1), ('feather', 100), ('density', 100), ('tolerance', 100)]:
                if key in p:
                    self.sliders[key].setValue(round(p[key]*scale))
        self.loading = False
        self.schedule()

    def mark(self, key=None):
        if not key or key != self.last_key:
            self.history.append((deepcopy(self.layers), self.stack.currentIndex()))
            self.history = self.history[-30:]
        self.future.clear()
        self.last_key = key
        self.before.setChecked(False)

    def restore(self, src, dest):
        if src:
            dest.append((self.layers, self.stack.currentIndex()))
            self.layers, index = src.pop()
            self.rebuild(index)

    def undo(self):
        self.restore(self.history, self.future)

    def redo(self):
        self.restore(self.future, self.history)

    def clear(self):
        self.mark()
        self.layers = []
        self.rebuild()

    def new(self):
        self.mark()
        self.layers.append({'name': '蒙版', 'parts': []})
        self.op.setCurrentIndex(0)
        self.choose('brush')
        self.rebuild()

    def delete(self):
        if self.current():
            self.mark()
            idx = self.stack.currentIndex()
            self.layers.pop(idx)
            self.rebuild(min(idx, len(self.layers)-1))

    def duplicate(self):
        if self.current():
            self.mark()
            self.layers.append(deepcopy(self.current()))
            self.rebuild()

    def pop_part(self):
        layer = self.current()
        if layer and layer['parts']:
            self.mark()
            layer['parts'].pop()
            if not layer['parts']:
                self.layers.pop(self.stack.currentIndex())
            self.rebuild(min(len(self.layers)-1, self.stack.currentIndex()))

    def flags(self):
        if self.current():
            self.mark()
            self.current().update(enabled=self.enabled.isChecked(), invert=self.inverse.isChecked())
            self.schedule()

    def neutral(self):
        if self.current():
            self.mark()
            self.current()['grade'] = {}
            self.sync()

    def change(self, key, v):
        self.labels[key].setText(f'{v/100:+.2f}' if key == 'ev' else str(v))
        layer = self.current()
        if self.loading or not layer or key == 'sensitivity':
            return
        if key in _ADJUST:
            self.mark(key)
            layer.setdefault('grade', {})[key] = v/100 if key == 'ev' else v
            self.overlay.setChecked(False)
        elif key in ('opacity', 'retouch'):
            self.mark(key)
            layer[key] = v/100 if key == 'opacity' else v
            self.overlay.setChecked(False)
        elif key.startswith('detail'):
            self.mark(key)
            layer.setdefault('details', list(portrait.DEFAULT_DETAILS))[int(key[-1])] = v
            self.overlay.setChecked(False)
        elif layer['parts'] and key in layer['parts'][-1]:
            self.mark(key)
            layer['parts'][-1][key] = v/(1000 if key == 'radius' else 1 if key == 'angle' else 100)
        self.schedule()

    def hint(self):
        self.source = None
        self.status.setText(_HINTS.get(self.tool.currentData(), '拖动画笔添加选区；调色时自动隐藏红色叠加。'))
        self.canvas.update()

    def choose(self, key):
        self.tool.setCurrentIndex(self.tool.findData(key))
        self.hint()

    def add(self, part, name, *, force=False, method=None, erase=False, **values):
        self.mark()
        layer = self.current()
        if force or not layer or (layer.get('method') and not erase and self.op.currentData() == 'add'):
            layer = {'parts': [], 'name': name}
            self.layers.append(layer)
            idx = len(self.layers)-1
        else:
            idx = self.stack.currentIndex()
        if method:
            layer['method'] = method
        layer.update(values)
        if not layer['parts']:
            layer['name'] = name
        op = 'subtract' if erase else self.op.currentData()
        part['op'] = op if layer['parts'] else 'add'
        part.setdefault('feather', self.sliders['feather'].value()/100)
        part.setdefault('density', self.sliders['density'].value()/100)
        layer['parts'].append(part)
        self.overlay.setChecked(not method or part['type'] == 'outline')
        self.rebuild(idx)

    def draw(self, points, erase=False):
        if self.base is None:
            return
        tool = self.tool.currentData()
        if erase:
            if not self.current() or not self.current()['parts']:
                return
            tool = 'brush'
        name = _TOOLS[tool]
        if tool in ('subject', 'background', 'radial', 'linear'):
            points = [points[0], points[-1]]
            if math.dist(*points) < .003:
                self.status.setText('请拖动鼠标建立选区。')
                return
        if tool in ('subject', 'background'):
            self.grab(points, tool == 'background')
        elif tool in ('color', 'luma'):
            h, w = self.base.shape[:2]
            x, y = np.rint(_points(points[:1], w, h)[0]).astype(int)
            color = self.base[y, x]/255
            sample = float(color @ [.2126, .7152, .0722]) if tool == 'luma' else color.tolist()
            self.add(dict(type=tool, sample=sample, tolerance=self.sliders['tolerance'].value()/100), name)
        elif tool in ('radial', 'linear'):
            part = dict(type=tool, points=points)
            if tool == 'radial':
                part['angle'] = self.sliders['angle'].value()
            self.add(part, name)
        else:
            part = dict(type='brush', radius=self.sliders['radius'].value()/1000, points=points)
            if tool == 'clone':
                if self.source is not None:
                    self.add(part, name, force=True, method='clone', source=list(self.source))
            elif tool == 'heal':
                self.add(part, name, force=True, method='heal')
            else:
                self.add(part, name, erase=erase)

    def grab(self, points, background=False):
        if self.base is None:
            return
        try:
            rings = select(self.base, rect=points)
        except cv.error:
            rings = []
        if not rings:
            self.status.setText('未分离出主体。请缩小框选范围或用画笔。')
            return
        self.add(dict(type='outline', rings=rings, invert=background), '背景' if background else '主体')

    def segment(self,background):
        if self.base is None:return
        try:
            from segment11 import mask
            probability=mask(_small(self.base))
            rings=_outlines((probability>=.5).astype('B'),max(12,probability.size*.0002))
            if not rings:
                self.status.setText('未找到人物，请改用框选或画笔。');return
            self.add(dict(type='outline', rings=rings, invert=background, feather=.06),
                     'AI 背景' if background else 'AI 人物',force=True)
            self.choose('brush');self.overlay.setChecked(True)
            self.status.setText('模型分割可能漏选或误选，使用画笔修边，右键擦除。')
        except (RuntimeError,ValueError) as exc:self.status.setText(str(exc))

    def sky(self):
        if self.base is not None:
            rings = select(self.base, 'sky')
            if rings:
                self.add(dict(type='outline', rings=rings), '天空')
            else:
                self.status.setText('未找到与顶部相连的蓝天或浅色区域。')

    def detect(self):
        if self.base is None:
            return
        try:
            self.detected = faces(self.base)
        except (OSError, cv.error) as error:
            self.status.setText(f'人脸检测不可用：{error}')
            return
        self.people.clear()
        self.people.addItems([f'人物 {i+1} · 从左至右' for i in range(len(self.detected))])
        self.status.setText(f'找到 {len(self.detected)} 张脸。分区按五点定位估算，可用画笔修边。')
        self.canvas.update()

    def make_face(self):
        if not self.detected:
            self.detect()
        if self.detected:
            i = self.people.currentIndex()
            zone = self.zone.currentData()
            self.add(dict(type='person', face=self.detected[i], zone=zone, feather=.28),
                     f'人物 {i+1} · {self.zone.currentText()}', force=True,
                     retouch=55 if zone in ('skin', 'face') else 0)
            self.choose('brush')
            if zone not in ('skin', 'face'):
                self.tabs.setCurrentIndex(2)

    def find(self, wires):
        if self.base is None:
            return
        rings = spots(self.base, self.sliders['sensitivity'].value(), wires)
        if not rings:
            self.status.setText('没有检测到候选。可提高灵敏度或直接涂抹修复。')
            return
        self.add(dict(type='outline', rings=rings, feather=.08), '电线候选' if wires else '污点候选',
                 force=True, method='heal')
        self.choose('brush')
        self.status.setText(f'候选轮廓 {len(rings)} 个。请核对；右键涂抹排除误检，O 查看修复结果。')
