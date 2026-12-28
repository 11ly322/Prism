"""Local EXIF, user-measured lens corrections and optical analysis for RAW II."""
import json
import re

import cv2
import numpy as np
from PIL import Image


PROFILE_KEY = 'develop/optics/userProfilesV1'
# Only lens-dependent parameters. In particular, never load a previous photo's
# horizon, perspective, crop, exposure, white balance or other develop tools.
LIMITS = {'distortion': (-100, 100), 'vignette': (-100, 100),
          'caRed': (-100, 100), 'caBlue': (-100, 100), 'defringe': (0, 100)}
_FIELDS = ('make', 'body', 'lensMake', 'lens')


def _text(value):
    if isinstance(value, bytes):
        value = value.decode('utf-8', 'replace')
    if not isinstance(value, str):
        return ''
    value = ' '.join(value.replace('\0', ' ').split())
    return value if len(value) <= 200 and '\ufffd' not in value else ''


def _positive(value):
    try:
        if isinstance(value, tuple) and len(value) == 2:
            value = value[0] / value[1]
        n = float(value)
        return n if 0 < n < 100000 else None
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None


def metadata(path):
    """Read headers only; no inference from the filename or focal length."""
    tags = {}
    if path:
        try:
            with Image.open(path) as image:
                exif = image.getexif()
                for tag in (271, 272, 50708, 42035, 42036, 37386, 33437):
                    tags[tag] = exif.get(tag)
                if 34665 in exif:
                    tags.update(exif.get_ifd(34665))
        except (OSError, TypeError, ValueError, SyntaxError, IndexError, KeyError,
                AttributeError, OverflowError, Image.DecompressionBombError):
            pass
    return dict(make=_text(tags.get(271)), body=_text(tags.get(272)) or _text(tags.get(50708)),
                lensMake=_text(tags.get(42035)), lens=_text(tags.get(42036)),
                focal=_positive(tags.get(37386)), aperture=_positive(tags.get(33437)))


def describe(meta):
    camera = ' · '.join(meta[k] for k in ('make', 'body') if meta[k]) or '机身未知'
    lens = ' · '.join(meta[k] for k in ('lensMake', 'lens') if meta[k]) if meta['lens'] else '镜头未知'
    if meta['focal']:
        lens += f"   {meta['focal']:g} mm"
    if meta['aperture']:
        lens += f"   f/{meta['aperture']:g}"
    return camera + '\n' + lens


def known_lens(meta):
    lens = _text(meta.get('lens')).casefold()
    # A bare specification, MakerNote numeric ID or placeholder is not a model.
    if not lens or re.search(r'unknown|undefined|unidentified|manual lens|no lens|未知|不明', lens):
        return False
    if lens in ('n/a', 'none', 'null', 'lens', 'other', 'manual', 'not available'):
        return False
    remaining = re.sub(r'mm\b|f(?=\s*/?\s*\d)', '', lens)
    return bool(re.search(r'[^\W\d_]', remaining))


def matches(meta, saved):
    """Conservative suggestions only: exact model, body, focal and aperture."""
    return (known_lens(meta) and known_lens(saved) and
            all(_text(meta.get(k)).casefold() == _text(saved.get(k)).casefold() for k in _FIELDS)
            and all(meta.get(k) == saved.get(k) for k in ('focal', 'aperture')))


def make_profile(name, meta, opts):
    name = _text(name)
    if not name or len(name) > 60:
        raise ValueError('名称须为 1–60 个字符')
    if not isinstance(meta, dict) or not isinstance(opts, dict):
        raise ValueError('配置格式无效')
    source = {k: _text(meta.get(k)) for k in _FIELDS}
    for key in ('focal', 'aperture'):
        n = meta.get(key)
        if n is not None and (type(n) not in (int, float) or not _positive(n)):
            raise ValueError('拍摄参数无效')
        source[key] = n
    corrections = {}
    for key, (low, high) in LIMITS.items():
        value = opts.get(key, 0)
        if type(value) is not int or not low <= value <= high:
            raise ValueError('校正参数无效')
        if value:
            corrections[key] = value
    return dict(name=name, source=source, corrections=corrections)


def profiles(config):
    if config is None:
        return []
    try:
        data = json.loads(config.value(PROFILE_KEY, '[]'))
        if type(data) is not list or len(data) > 256:
            raise ValueError
        for entry in data:
            if not isinstance(entry, dict) or entry != make_profile(
                    entry['name'], entry['source'], entry['corrections']):
                raise ValueError
        if len({p['name'].casefold() for p in data}) != len(data):
            raise ValueError
        return data
    except (TypeError, KeyError, ValueError, RecursionError) as exc:
        raise ValueError('自制配置库格式异常，未载入或覆盖') from exc


def store_profiles(config, entries):
    if len(entries) > 256:
        raise ValueError('最多保存 256 个自制配置')
    config.setValue(PROFILE_KEY, json.dumps(entries, ensure_ascii=False, allow_nan=False))
    config.sync()
    if config.status() != config.Status.NoError:
        raise ValueError('配置写入失败，请检查设置目录')


def horizon(rgb):
    """Return clockwise correction in degrees, or None for weak/conflicting lines."""
    h, w = rgb.shape[:2]
    if min(h, w) < 32:
        return None
    if max(h, w) > 1280:
        scale = 1280 / max(h, w)
        rgb = cv2.resize(rgb, (max(1, round(w*scale)), max(1, round(h*scale))),
                         interpolation=cv2.INTER_AREA)
        h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if gray.dtype == np.uint16:
        gray = cv2.convertScaleAbs(gray, alpha=1/257)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 1), 32, 96)
    if rgb.shape[2] == 4:
        opaque = (rgb[..., 3] > np.iinfo(rgb.dtype).max*.8).astype(np.uint8)
        edges *= cv2.erode(opaque, np.ones((9, 9), np.uint8))
    lines = cv2.HoughLinesP(edges, 1, np.pi/1800, threshold=max(16, w//10),
                            minLineLength=max(20, w*.19), maxLineGap=max(3, w*.025))
    if lines is None:
        return None
    x, y, x2, y2 = lines[:, 0].T
    angle = (np.degrees(np.arctan2(y2-y, x2-x)) + 90) % 180 - 90
    valid = np.abs(angle) <= 15
    if not valid.any():
        return None
    a, length = angle[valid], np.hypot(x2-x, y2-y)[valid]
    # Length-weighted median, then refine inside the consensus cluster only.
    order = np.argsort(a)
    middle = order[np.searchsorted(np.cumsum(length[order]), length.sum()*.5)]
    group = np.abs(a-a[middle]) <= 1.25
    if length[group].sum() < max(.6*w, .62*length.sum()):
        return None
    return -float(np.average(a[group], weights=length[group]))


def lateral(src, red, blue, rows):
    """Register R/B to green in sensor coordinates. One step = 0.01% scale.

    Keep alpha fixed; divide premultiplied samples by their *own* coverage.
    Missing coverage falls back to the unshifted channel, not a black halo.
    """
    h, w, channels = src.shape
    cx, cy = (w-1)*.5, (h-1)*.5
    x = np.arange(w, dtype=np.float32)[None, :]
    result = src.copy()
    for ch, shift in ((0, red), (2, blue)):
        if not shift:
            continue
        scale = 1 + shift/10000
        mx = (x-cx)*scale+cx
        for start in range(0, h, rows):
            end = min(h, start+rows)
            y = np.arange(start, end, dtype=np.float32)[:, None]
            my = np.clip((y-cy)*scale+cy, 0, h-1)
            top = max(0, int(my[0, 0])-1)
            bottom = min(h, int(my[-1, 0])+3)
            block = src[top:bottom]
            u, v = np.broadcast_arrays(mx, my-top)
            def sample(a):
                return cv2.remap(a, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            plane = block[..., ch]
            dest = result[start:end, :, ch]
            if channels == 3:
                dest[:] = sample(plane)
            else:
                alpha = block[..., 3].astype(np.float32)
                weight = sample(alpha)
                visible = (weight > 0) & (src[start:end, :, 3] > 0)
                value = sample(plane*alpha) / np.maximum(weight, 1e-6)
                dest[visible] = np.rint(value[visible])
    return result


def defringe(rgb, strength, alpha=None):
    """Desaturate narrow violet/magenta rims near contrast, preserving luma."""
    r, g, b = np.moveaxis(rgb, -1, 0)
    purple = np.minimum(r-g, b-g)
    y = .2126*r + .7152*g + .0722*b
    kernel = np.ones((7, 7), np.uint8)
    if alpha is not None:
        visible = alpha > 0
        lo, hi = np.where(visible, y, 1), np.where(visible, y, 0)
        purple = np.where(visible, purple, 0)
    else:
        lo = hi = y
    contrast = cv2.dilate(hi, kernel) - cv2.erode(lo, kernel)
    # Exclude broad patches of genuine purple even when they contain detail.
    thin = purple - cv2.morphologyEx(purple, cv2.MORPH_OPEN, kernel)
    mask = np.clip((purple-.018)*10, 0, 1)*np.clip((thin-.01)*12, 0, 1)
    mask *= np.clip((contrast-.06)*4, 0, 1)*strength
    return rgb + (y[..., None]-rgb)*mask[..., None]
