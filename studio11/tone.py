"""Pillow-only photographic corrections for RGB and RGBA frames."""

from functools import lru_cache

from PIL import ImageFilter

if __package__:
    from . import media
else:
    import media


@lru_cache(maxsize=12)
def _correction(temp, tint, highlights, shadows, whites, blacks):
    # Temperature along blue/amber, tint along green/magenta.
    red = 1 + .22 * temp + .10 * tint
    green = 1 - .13 * tint
    blue = 1 - .22 * temp + .10 * tint

    def transform(r, g, b):
        r, g, b = r * red, g * green, b * blue
        y = min(1., .299 * r + .587 * g + .114 * b)
        # Cubic Bernstein weights: no zone boundaries. Even opposite extremes
        # keep adjacent control points ordered (2 * .16 < 1/3).
        z = 1 - y
        shift = .16 * (blacks * z**3 + 3 * shadows * y * z**2
                       + 3 * highlights * z * y**2 + whites * y**3)
        return r + shift, g + shift, b + shift

    return ImageFilter.Color3DLUT.generate(17, transform)


@lru_cache(maxsize=8)
def _vibrance(amount):
    def transform(r, g, b):
        y = .299 * r + .587 * g + .114 * b
        peak = max(r, g, b)
        # Relative saturation also protects dark, highly saturated colours.
        weight = min(r, g, b) / peak if peak else 0
        gain = 1 + amount * weight
        return y + gain * (r - y), y + gain * (g - y), y + gain * (b - y)

    return ImageFilter.Color3DLUT.generate(17, transform)


def develop(im, values, lut):
    """Correct white balance, tonal zones and vibrance before the legacy grade."""
    ev, contrast, sat, _path, strength, *controls = values
    if not all(-100 <= v <= 100 for v in controls):
        raise ValueError('Adjustment outside allowed range')
    temp, tint, highlights, shadows, whites, blacks, vibrance = (v / 100 for v in controls)
    if any(controls[:-1]):
        im = im.filter(_correction(temp, tint, highlights, shadows, whites, blacks))
    if vibrance:
        im = im.filter(_vibrance(vibrance))
    return media.adjust(im, ev, contrast, sat, lut, strength)


def rgb_histogram(im):
    """Return 64 pixel counts per RGB channel, ignoring the alpha band."""
    counts = im.histogram()
    return [[sum(counts[i:i + 4]) for i in range(start, start + 256, 4)]
            for start in (0, 256, 512)]
