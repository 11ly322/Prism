"""Creative 16-bit sRGB looks, not spectral film simulations."""
import numpy as np
from PIL import Image, ImageFilter

DEFAULT_FILM = (0, 100, 20, 15, 0, 0, 0, 0, 0, 50, 0, 0)
FILM_NAMES = ('Portrait 160', 'Portrait 400', 'Portrait 800', 'Golden 200',
              'Cinema 50D', 'Cinema 250D', 'Cinema 500T', 'Vivid 50',
              'Chrome 100', 'Fine 100', 'Classic 400', 'Silver 3200',
              'Meadow 400', 'Everyday 200', 'Neon 800T', 'Dawn 100',
              'Cinema 200T', 'Pastel 100', 'Alpine 100', 'Desert 50',
              'Infra 400', 'Report 125', 'Noir 1600', 'Sepia 100')

# Tone at 0, 12.5, 25, 50, 75, 87.5, 100%; saturation, shadow and
# highlight dye biases (8-bit units), relative grain, mono filter weights.
_LOOKS = (
    ((6, 33, 68, 134, 193, 221, 248), .89, (-2, 1, 3), (4, 1, -3), .68, None),
    ((8, 32, 64, 132, 198, 225, 249), .96, (-3, 2, 4), (6, 1, -4), 1, None),
    ((12, 35, 65, 129, 195, 224, 246), .84, (2, -1, 5), (8, 2, -6), 1.42, None),
    ((5, 29, 63, 137, 204, 231, 251), 1.13, (4, 2, -4), (9, 4, -10), .9, None),
    ((3, 27, 60, 129, 198, 227, 250), 1.02, (-4, 2, 3), (3, 1, -3), .52, None),
    ((9, 32, 63, 130, 196, 223, 246), .91, (-7, 3, 5), (8, 2, -5), .94, None),
    ((7, 28, 58, 124, 193, 222, 247), .94, (-7, 2, 11), (3, -1, 5), 1.24, None),
    ((0, 17, 48, 128, 210, 239, 255), 1.36, (2, -2, 4), (4, 1, -3), .45, None),
    ((1, 23, 55, 127, 202, 233, 254), 1.14, (-3, 0, 5), (1, -1, 2), .61, None),
    ((2, 28, 61, 131, 201, 230, 253), 0, None, None, .65, (.25, .64, .11)),
    ((4, 23, 54, 128, 205, 234, 251), 0, None, None, 1.27, (.36, .55, .09)),
    ((11, 29, 55, 122, 198, 229, 246), 0, None, None, 2.25, (.42, .49, .09)),
    ((9, 35, 69, 135, 200, 227, 247), 1.08, (-5, 5, 1), (2, 4, -6), 1.06, None),
    ((4, 31, 65, 133, 202, 230, 252), 1.04, (1, 0, -2), (5, 2, -4), .83, None),
    ((6, 22, 49, 118, 196, 229, 249), 1.21, (-9, 3, 16), (12, -6, 7), 1.58, None),
    ((11, 39, 73, 141, 204, 229, 250), .93, (5, -3, 7), (11, 5, -9), .58, None),
    # Tungsten cinema: cyan toe, restrained saturation, soft shoulder.
    ((8, 34, 65, 128, 191, 219, 243), .87, (-8, 4, 9), (5, 0, -2), .79, None),
    ((19, 48, 82, 145, 203, 227, 246), .72, (-1, 4, 6), (6, 0, 2), .49, None),
    # Reversal: cool, crisp altitude vs. amber, dense desert sun.
    ((0, 18, 47, 125, 211, 241, 255), 1.24, (-5, 1, 9), (-3, 1, 6), .55, None),
    ((0, 15, 43, 132, 218, 243, 255), 1.29, (7, 0, -6), (9, 3, -13), .39, None),
    ((1, 14, 45, 146, 222, 244, 255), 0, None, None, 1.18, (.74, .25, .01)),
    ((3, 24, 56, 125, 199, 230, 254), 0, None, None, .78, (.28, .52, .20)),
    ((0, 9, 33, 110, 206, 238, 251), 0, None, None, 1.97, (.48, .47, .05)),
    ((12, 40, 73, 136, 194, 219, 243), 0, (17, 1, -15), (22, 3, -27), .72, (.39, .56, .05)),
)


def _curves(look, paper, push, contrast):
    knots, _, shadows, lights, _, mono = look
    x = np.arange(65536, dtype=np.float32) / 65535
    tone = np.interp(x, (0, .125, .25, .5, .75, .875, 1), knots).astype(np.float32) / 255
    if push:
        # Development raises midtones and steepens the toe on a push.
        tone += push * tone * (1 - tone) * (.14 + .52 * (tone - .5))
    if paper == 3:
        tone += .62 * tone * (1 - tone) * (tone - .5)
    if contrast:
        tone += contrast * .017 * tone * (1 - tone) * (tone - .5)
    tint = ((0, 0, 0), (8, 2, -9), (-7, 0, 9), (0, 0, 0))[paper]
    result = []
    for i in range(3):
        y = tone + tint[i] / 255 * tone * (1.6 - tone)
        if shadows is not None:
            bias = (shadows[i] * (1 - x) + lights[i] * x) / 255
            # Sepia tones a monochrome print, strongest in the midtones.
            y += bias * (4 * tone * (1 - tone)) if mono else bias
        result.append(y)
    return result


def _luma(block, weights=(.2126, .7152, .0722)):
    y = block[..., 0].astype(np.float32)
    y *= weights[0]
    for i in (1, 2):
        y += block[..., i].astype(np.float32) * weights[i]
    y *= 1 / 65535
    return y


def _maps(rgb, scale, halo, soft, white):
    # Reduce before blurring; only the low-frequency masks use 8-bit values.
    # Align strips to the reduction grid. No full-resolution floating frame.
    h, w = rgb.shape[:2]
    step = max(1, round(4 * scale), (max(h, w) + 3071) // 3072)
    mw, mh = (w + step - 1) // step, (h + step - 1) // step
    masks = [np.empty((mh, mw), np.uint8) if active else None for active in (halo, soft)]
    rows = max(1, 262144 // (w * step))
    for j in range(0, mh, rows):
        y = _luma(rgb[j * step:(j + rows) * step])
        size = (mw, min(rows, mh - j))
        for i, mask in enumerate(masks):
            if mask is None:
                continue
            threshold = .68 if i == 0 else (0 if white else .38)
            values = np.maximum(y - threshold, 0) * (255 / (1 - threshold))
            reduced = Image.fromarray(values).resize(size, Image.Resampling.BOX)
            mask[j:j + rows] = np.clip(np.asarray(reduced) + .5, 0, 255)
    for i, mask in enumerate(masks):
        if mask is not None:
            radius = (12 if i == 0 else 24) * scale / step
            masks[i] = Image.fromarray(mask).filter(ImageFilter.GaussianBlur(radius)).convert('F')
    return masks


def _strip(mask, start, stop, w, h):
    box = (0, start * mask.height / h, mask.width, stop * mask.height / h)
    return np.asarray(mask.resize((w, stop - start), Image.Resampling.BILINEAR, box=box)) / 255


def _grain_strip(rng, shape, spread, history, channel):
    # Separable three-tap smoothing, normalized for constant noise variance.
    # Carry two rows per noise layer so strip boundaries are invisible.
    if not spread:
        return rng.standard_normal(shape, dtype=np.float32)
    h, w = shape
    if channel not in history:
        history[channel] = rng.standard_normal((2, w + 2), dtype=np.float32)
    field = np.empty((h + 2, w + 2), dtype=np.float32)
    field[:2] = history[channel]
    rng.standard_normal((h, w + 2), dtype=np.float32, out=field[2:])
    history[channel][:] = field[-2:]
    rows = field[1:-1] + spread * (field[:-2] + field[2:])
    return (rows[:, 1:-1] + spread * (rows[:, :-2] + rows[:, 2:])) / (1 + 2 * spread**2)


def apply_film(rgb, settings, full_size=None, seed=0):
    """Apply (stock, strength, grain, halo, soft, white_soft, paper,
    format [135/120/4x5], push [-2..2], size, color_grain, contrast).
    Legacy seven-value settings use the original 135 grain and tone response.

    Input and output are HWC uint16 sRGB. Bypass returns the input unchanged.
    full_size is the original (width, height) before preview downsampling.
    """
    if rgb.dtype != np.uint16 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError('expected HWC uint16 RGB')
    if len(settings) == 7:
        settings = tuple(settings) + DEFAULT_FILM[7:]
    stock, strength, grain, halo, soft, white, paper, fmt, push, size, color, contrast = settings
    for value, low, high in ((fmt, 0, 2), (push, -2, 2), (size, 0, 100),
                             (color, 0, 100), (contrast, -100, 100)):
        if not isinstance(value, (int, np.integer)) or not low <= value <= high:
            raise ValueError('invalid film development setting')
    fmt, push, size, color, contrast = map(int, settings[7:])
    h, w = rgb.shape[:2]
    if not stock or not strength or not w or not h:
        return rgb
    if not 1 <= stock <= len(_LOOKS) or not 0 <= paper <= 3:
        raise ValueError('invalid stock or paper')
    scale = 1.0 if full_size is None else min(w / full_size[0], h / full_size[1])
    look = _LOOKS[stock - 1]
    _, sat, _, _, roughness, mono = look
    curves = _curves(look, paper, push, contrast)
    enlargement = (1, .65, .34)[fmt]
    roughness *= enlargement * (1 + .18 * push) * (.5 + size / 100)
    # Below native pixel size, emphasize fine detail via a mild high-pass.
    spread = (size - 50) * (.014 if size >= 50 else .003) * min(scale, 1) * enlargement
    chroma = 0 if mono else color / 100
    history = {}
    glow, mist = _maps(rgb, scale * enlargement, halo, soft, white) if halo or soft else (None, None)
    rng = np.random.default_rng(seed)
    amount = strength / 100
    out = np.empty(rgb.shape, np.uint16)
    rows = max(1, 262144 // w)
    for start in range(0, h, rows):
        stop = min(start + rows, h)
        src = rgb[start:stop]
        y = _luma(src, mono or (.2126, .7152, .0722))
        if mono:
            index = np.rint(y * 65535).astype(np.uint16)
        if glow is not None:
            edge = _strip(glow, start, stop, w, h)
            edge -= np.maximum(y - .68, 0) / .32
            np.maximum(edge, 0, out=edge)
            edge *= halo * .006
        if mist is not None:
            bloom = _strip(mist, start, stop, w, h)
            bloom *= soft * (.004 if white else .005)
        if grain:
            noise = _grain_strip(rng, y.shape, spread, history, -1)
            envelope = (.15 + 3.4 * y * (1 - y)) * (grain * .00055 * roughness * min(scale, 1))
            noise *= envelope
            if chroma:
                noise *= (1 - chroma**2)**.5
        for i, curve in enumerate(curves):
            raw = src[..., i]
            value = curve[index if mono else raw]
            if not mono:
                value += (raw.astype(np.float32) / 65535 - y) * (sat - 1)
            if mist is not None:
                if white:
                    value *= 1 - soft * .003
                value += bloom * (1 - value) if not white else bloom
            if glow is not None:
                value += edge * (.43 if mono else (1, .31, .055)[i]) * (1 - value)
            if grain:
                value += noise
                if chroma:
                    value += _grain_strip(rng, y.shape, spread, history, i) * envelope * chroma
            np.clip(value, 0, 1, out=value)
            value *= 65535 * amount
            if amount != 1:
                value += raw.astype(np.float32) * (1 - amount)
            out[start:stop, :, i] = np.rint(value)
    return out
