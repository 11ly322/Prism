"""Develop LibRaw linear sRGB into display-referred 16-bit sRGB."""
import json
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


def options(values):
    if len(values) <= 88:
        return {}
    recipe = json.loads(values[88]) if values[88] else {}
    opts = recipe.get('develop') if isinstance(recipe, dict) else None
    return opts if isinstance(opts, dict) else {}


def number(opts, name, lo=-100, hi=100, default=0):
    value = opts.get(name)
    if not isinstance(value, (float, int)) or not lo <= value <= hi:
        return default
    return value


# Bradford chromatic adaptation from a Planckian / daylight illuminant to D65.
# RGB images have already been balanced; in this case Kelvin is relative to D65.
_XYZ = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .072175],
                 [.0193339, .119192, .9503041]])
_BRADFORD = np.array([[.8951, .2664, -.1614], [-.7502, 1.7135, .0367],
                      [.0389, -.0685, 1.0296]])
_TO_CONE = _BRADFORD @ _XYZ
_D65 = _XYZ.sum(axis=1)
# LibRaw output RGB primaries, all D65. Do not clip to sRGB before exposure.
_GAMUT = {
    'p3': np.array([[1.22494, -.22494, 0], [-.042057, 1.042057, 0],
                    [-.019638, -.078636, 1.098274]], np.float32),
    '2020': np.array([[1.660491, -.587641, -.072850], [-.124550, 1.132900, -.00835],
                      [-.018151, -.100579, 1.11873]], np.float32),
}


def _white(k):
    if k == 6500:
        return _D65
    t = 1000. / k
    if k < 4000:
        x = -.2661239*t**3 - .234358*t**2 + .8776956*t + .17991
        y = (-1.1063814*x**3 - 1.3481102*x**2 + 2.18555832*x - .20219683 if k < 2222
             else -.9549476*x**3 - 1.37418593*x**2 + 2.09137015*x - .16748867)
        # Avoid a discontinuity where the daylight and black-body loci meet.
        if k > 3500:
            f = (k - 3500) / 500
            x += f * (.3823436 - .3805283)
            y += f * (.3837663 - .3767336)
    else:
        x = (-4.607*t**3 + 2.9678*t**2 + .09911*t + .244063 if k <= 7000
             else -2.0064*t**3 + 1.9018*t**2 + .24748*t + .23704)
        y = -3*x*x + 2.87*x - .275
    return np.array([x / y, 1., (1 - x - y) / y])


def balance(opts, daylight=False):
    k = number(opts, 'kelvin', 1800, 25000, 6500)
    matrix = np.eye(3)
    if k != 6500:
        chroma = (_BRADFORD @ _D65) / (_BRADFORD @ _white(k))
        matrix = np.linalg.solve(_TO_CONE, chroma[:, None] * _TO_CONE)
    if not daylight:
        sample = opts.get('wb')
        if isinstance(sample, list) and len(sample) == 3 and all(
                isinstance(c, (int, float)) and .01 <= c <= 16 for c in sample):
            matrix = np.diag(sample) @ matrix
    tint = number(opts, 'wbTint') / 100
    if tint:
        matrix = np.diag([2**(.25*tint), 2**(-.35*tint), 2**(.25*tint)]) @ matrix
    return matrix.astype(np.float32)


def develop_linear(linear, matrix, recovery):
    """Preserve hue in the shoulder, then reduce out-of-gamut chroma toward Y."""
    rgb = linear @ matrix.T
    if recovery:
        peak = rgb.max(axis=-1, keepdims=True)
        width = .72 * recovery / 100
        delta = np.maximum(peak - (1 - width), 0)
        rgb *= 1 - (delta / (width + delta)) * (delta / np.maximum(peak, 1.e-6))
    # The furthest out-of-range channel determines the common chroma scale.
    floor = rgb.min(axis=-1, keepdims=True)
    y = np.clip(rgb @ np.array([.2126, .7152, .0722], np.float32), 0, 1)[..., None]
    scale = y / np.maximum(y - floor, 1.e-7)
    excess = rgb.max(axis=-1, keepdims=True) - y
    scale = np.minimum(scale, (1 - y) / np.maximum(excess, 1.e-7))
    return np.clip(y + (rgb - y) * np.minimum(scale, 1), 0, 1)


def _tone(block, values, matrix=None, recovery=0, headroom=1):
    ev, contrast, sat = values[:3]
    temp, tint, hi, sh, white, black, vib = (v / 100 for v in values[5:12])
    gains = np.array([1 + .22 * temp + .10 * tint, 1 - .13 * tint,
                      1 - .22 * temp + .10 * tint], np.float32)
    if matrix is None:
        linear = block.astype(np.float32) * (gains * (2 ** ev / 65535))
    else:
        linear = develop_linear(block.astype(np.float32) * (headroom * 2**ev / 65535),
                                gains[:, None] * matrix, recovery)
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


def render16(linear, values, lut=None, limit=0, *, gamut='srgb', headroom=1):
    """Apply the develop portion of a validated recipe without changing its input."""
    values = tuple(values)
    if not library.valid(values):
        raise ValueError('Invalid develop recipe')
    opts = options(values)
    recovery = number(opts, 'recovery', 0)
    matrix = None
    if gamut in _GAMUT or recovery or headroom != 1 or any(
            opts.get(key) for key in ('kelvin', 'wb', 'wbTint')):
        matrix = balance(opts)
        if gamut in _GAMUT:
            matrix = matrix @ _GAMUT[gamut]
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
        rgb = _tone(linear[region], values, matrix, recovery, headroom)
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
