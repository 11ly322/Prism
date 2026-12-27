"""Five-knot curves, selective HSL and three-way grading for RGB(A)."""

from bisect import bisect_right
from colorsys import hls_to_rgb, rgb_to_hls
from functools import lru_cache

from PIL import ImageFilter

_KNOTS = (0, 64, 128, 192, 255)
_HUES = (0, 30, 60, 120, 180, 240, 270, 300, 360)  # red repeats at wrap
DEFAULT_GRADE = _KNOTS * 4 + (0,) * 33
_LIMITS = ((0, 255),) * 20 + ((-100, 100),) * 24 + ((0, 360), (0, 100), (-100, 100)) * 3


def valid_grade(values):
    """Accept flat numeric settings, including lists decoded from JSON."""
    return (isinstance(values, (tuple, list)) and len(values) == 53
            and all(type(v) in (int, float) and low <= v <= high
                    for v, (low, high) in zip(values, _LIMITS)))


def curve_table(points):
    """Sample a shape-preserving cubic Hermite curve at all 256 inputs."""
    if len(points) != 5 or not all(0 <= y <= 255 for y in points):
        raise ValueError('Expected five curve outputs in 0..255')
    widths = [b - a for a, b in zip(_KNOTS, _KNOTS[1:])]
    slopes = [(points[i+1] - points[i]) / w for i, w in enumerate(widths)]
    # Harmonic means bound each tangent by twice either adjacent secant.
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:]):
        tangents.append(2 * a * b / (a + b) if a * b > 0 else 0)
    tangents.append(slopes[-1])
    table = []
    for i, width in enumerate(widths):
        for x in range(width):
            t = x / width
            blend = t * t * (3 - 2 * t)
            bend = width * t * (1 - t) * ((1 - t) * tangents[i] - t * tangents[i+1])
            table.append(round(points[i] * (1 - blend) + points[i+1] * blend + bend))
    return table + [round(points[-1])]


def _smooth(t):
    return t * t * (3 - 2 * t)


def _selective(r, g, b, bands):
    chroma = max(r, g, b) - min(r, g, b)
    # Keep the LUT cells crossing the neutral axis untouched, including corners.
    if chroma <= 1 / 24:
        return r, g, b
    h, light, sat = rgb_to_hls(r, g, b)
    angle = h * 360 % 360
    i = bisect_right(_HUES, angle) - 1
    mix = _smooth((angle - _HUES[i]) / (_HUES[i+1] - _HUES[i]))
    weight = _smooth(min(1., (chroma - 1 / 24) * 8))
    dh, ds, dl = (weight * (a + mix * (b - a))
                  for a, b in zip(bands[i], bands[(i+1) % 8]))
    sat = min(1., sat * (1 + ds))
    light += dl * (1 - light if dl > 0 else light)
    return hls_to_rgb((h + dh / 12) % 1, light, sat)


@lru_cache(maxsize=8)
def _color_lut(settings):
    bands = [tuple(v / 100 for v in settings[i:i+3]) for i in range(0, 24, 3)]
    selective = any(settings[:24])
    zones = []
    for i in (24, 27, 30):
        hue, sat, light = settings[i:i+3]
        tint = hls_to_rgb(hue / 360, .5, 1.)
        zones.append(tuple((c - .5) * sat * .005 + light * .0025 for c in tint))

    def transform(r, g, b):
        if selective:
            r, g, b = _selective(r, g, b, bands)
        y = .2126 * r + .7152 * g + .0722 * b
        # Crossfade adjacent zones, centering midtones at 50% luma.
        i = int(y >= .5)
        mix = _smooth(2 * y - i)
        return tuple(c + a + mix * (d - a)
                     for c, a, d in zip((r, g, b), zones[i], zones[i+1]))

    return ImageFilter.Color3DLUT.generate(25, transform)


def apply_grade(im, values):
    """Apply master then channel curves, selective HSL and tonal tints."""
    if im.mode not in ('RGB', 'RGBA') or not valid_grade(values):
        raise ValueError('Expected RGB or RGBA and 53 valid grade settings')
    values = tuple(values)
    if values[:20] != DEFAULT_GRADE[:20]:
        master = curve_table(values[:5])
        table = []
        for i in (5, 10, 15):
            channel = curve_table(values[i:i+5])
            table.extend(channel[x] for x in master)
        if im.mode == 'RGBA':
            table.extend(range(256))
        im = im.point(table)
    if any(values[20:44]) or any(values[45::3]) or any(values[46::3]):
        im = im.filter(_color_lut(values[20:]))
    return im
