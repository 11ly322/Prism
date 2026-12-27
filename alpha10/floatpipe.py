"""Develop LibRaw linear sRGB into display-referred 16-bit sRGB."""
from functools import lru_cache
from operator import index

import numpy as np
from PIL import Image, ImageFilter

import grade
import library

_BLOCK_PIXELS = 131072


def resize_linear(linear, limit):
    """Downsample linear uint16 RGB, returning the input if no resize is needed."""
    if (not isinstance(linear, np.ndarray) or linear.dtype != np.uint16
            or linear.ndim != 3 or linear.shape[2] != 3 or not linear.size):
        raise ValueError('Expected nonempty H x W x 3 uint16 linear RGB')
    limit = index(limit)
    if limit < 0:
        raise ValueError('Negative image limit')
    h, w = linear.shape[:2]
    if not limit or max(h, w) <= limit:
        return linear
    scale = limit / max(h, w)
    w, h = max(1, round(w * scale)), max(1, round(h * scale))
    out = np.empty((h, w, 3), np.uint16)
    # Pillow RGB is 8-bit. Filter one float plane at a time in linear light.
    for c in range(3):
        plane = Image.fromarray(linear[..., c].astype(np.float32))
        small = plane.resize((w, h), Image.Resampling.BILINEAR)
        out[..., c] = np.rint(np.asarray(small))
    return out


@lru_cache(maxsize=32)
def _curve(points):
    """grade.curve_table's Hermite interpolant without 8-bit rounding."""
    if points == grade.DEFAULT_GRADE[:5]:
        return None
    widths = np.diff(grade.DEFAULT_GRADE[:5]).astype(np.float32)
    y = np.asarray(points, np.float32) / 255
    slopes = np.diff(y) / widths
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:]):
        tangents.append(2 * a * b / (a + b) if a * b > 0 else 0)
    tangents.append(slopes[-1])
    samples = []
    for i, width in enumerate(widths):
        t = np.arange(int(width) * 16, dtype=np.float32) / (width * 16)
        blend = t * t * (3 - 2 * t)
        bend = width * t * (1 - t) * ((1 - t) * tangents[i] - t * tangents[i+1])
        samples.append(y[i] + (y[i+1] - y[i]) * blend + bend)
    return np.concatenate([*samples, y[-1:]])


def _lookup(x, table):
    pos = x * (len(table) - 1)
    i = np.minimum(pos.astype(np.int32), len(table) - 2)
    return table[i] + (table[i+1] - table[i]) * (pos - i.astype(np.float32))


def _prepare(lut):
    if not isinstance(lut, ImageFilter.Color3DLUT):
        raise ValueError('Expected a Pillow Color3DLUT')
    table = np.asarray(lut.table, np.float32).reshape(-1, lut.channels)[:, :3]
    curve = getattr(lut, 'input_curve', None)  # media.load_cube DOMAIN_MIN/MAX
    if curve is not None:
        curve = np.asarray(curve, np.float32).reshape(3, 256) / 255
    if not np.isfinite(table).all() or (curve is not None and not np.isfinite(curve).all()):
        raise ValueError('Non-finite LUT')
    return lut.size, table, curve


def _sample(rgb, cube):
    """Trilinear interpolation in Pillow's red-fastest table order."""
    size, table, curve = cube
    if curve is not None:
        rgb = np.stack([_lookup(rgb[..., c], curve[c]) for c in range(3)], axis=-1)
        np.clip(rgb, 0, 1, out=rgb)
    pos = rgb * (np.asarray(size, np.float32) - 1)
    lo = np.minimum(pos.astype(np.int32), np.asarray(size, np.int32) - 2)
    pos -= lo
    r, g, b = np.moveaxis(lo, -1, 0)
    base = r + size[0] * (g + size[1] * b)
    dr, dg, db = np.split(pos, 3, axis=-1)

    def row(i):
        left = table[i]
        return left + dr * (table[i+1] - left)

    def plane(i):
        top = row(i)
        return top + dg * (row(i + size[0]) - top)

    front = plane(base)
    result = front + db * (plane(base + size[0] * size[1]) - front)
    return np.clip(result, 0, 1, out=result)


def _luma(rgb):
    return .299 * rgb[..., 0] + .587 * rgb[..., 1] + .114 * rgb[..., 2]


def _tone(block, values):
    ev, contrast, sat = values[:3]
    temp, tint, hi, sh, white, black, vib = (v / 100 for v in values[5:12])
    gains = np.array([1 + .22 * temp + .10 * tint, 1 - .13 * tint,
                      1 - .22 * temp + .10 * tint], np.float32)
    linear = block.astype(np.float32) * (gains * (2 ** ev / 65535))
    # Anchor at 1 so saturated primaries hit the exact last LUT node in float32.
    rgb = np.where(linear <= .0031308, 12.92 * linear,
                   1 + 1.055 * (linear ** (1 / 2.4) - 1))
    if hi or sh or white or black:
        y = np.minimum(_luma(rgb), 1)
        z = 1 - y
        shift = .16 * (black * z**3 + 3 * sh * y * z**2 + 3 * hi * z * y**2 + white * y**3)
        rgb += shift[..., None]
    if contrast:
        rgb = .5 + (rgb - .5) * (1 + contrast / 100)
    np.clip(rgb, 0, 1, out=rgb)
    if vib or sat:
        y = _luma(rgb)[..., None]
        gain = 1 + sat / 100
        if vib:
            peak = rgb.max(axis=-1, keepdims=True)
            weight = rgb.min(axis=-1, keepdims=True)
            np.divide(weight, peak, out=weight, where=peak > 0)
            gain = gain * (1 + vib * weight)
        rgb = y + (rgb - y) * gain
        np.clip(rgb, 0, 1, out=rgb)
    return rgb


def render16(linear, values, lut=None, limit=0):
    """Apply the develop portion of a validated recipe without changing its input."""
    values = tuple(values)
    if not library.valid(values):
        raise ValueError('Invalid develop recipe')
    linear = resize_linear(linear, limit)
    master, *channels = [_curve(values[i:i+5]) for i in range(12, 32, 5)]
    colors = values[32:65]
    grading = None
    if any(colors[:24]) or any(colors[25::3]) or any(colors[26::3]):
        grading = _prepare(grade._color_lut(colors))
    mix = values[4] / 100
    custom = _prepare(lut) if lut is not None and mix else None
    out = np.empty(linear.shape, np.uint16)
    rows = max(1, _BLOCK_PIXELS // linear.shape[1])
    for start in range(0, len(linear), rows):
        region = slice(start, start + rows)
        rgb = _tone(linear[region], values)
        if master is not None:
            rgb = _lookup(rgb, master)
        for c, curve in enumerate(channels):
            if curve is not None:
                rgb[..., c] = _lookup(rgb[..., c], curve)
        np.clip(rgb, 0, 1, out=rgb)
        if grading is not None:
            rgb = _sample(rgb, grading)
        if custom is not None:
            graded = _sample(rgb, custom)
            rgb = graded if mix == 1 else rgb + mix * (graded - rgb)
        out[region] = np.rint(rgb * 65535)
    return out
