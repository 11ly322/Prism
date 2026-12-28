"""Pillow-only playback, colour adjustments and still-image export."""

from math import isfinite
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps


def _rgb(image):
    if image.mode.startswith('I;16'):
        return image.convert('I').point(lambda x: x / 257).convert('RGB')
    alpha = image.has_transparency_data
    return image.convert('RGBA' if alpha else 'RGB')


class Document:
    """One seekable decoder. Returned frames belong to the caller."""

    def __init__(self, path: str):
        image = self._image = Image.open(path)
        try:
            playback = image.format in ('GIF', 'WEBP', 'PNG')
            self._offset = int(image.format == 'PNG' and bool(image.info.get('default_image')))
            self.count = image.n_frames - self._offset if playback else 1
            image.seek(self._offset)
            image.load()  # WebP timing and TIFF orientation are resolved during load.
            self._orientation = image.getexif().get(274, 1)
            self.size = image.size[::-1] if self._orientation in (5, 6, 7, 8) else image.size
        except BaseException:
            image.close()
            raise

    def _seek(self, i):
        if not 0 <= i < self.count:
            raise IndexError(i)
        self._image.seek(i + self._offset)
        self._image.load()
        return self._image

    def frame(self, i: int) -> Image.Image:
        image = self._seek(i)
        if self._orientation != 1:
            image = ImageOps.exif_transpose(image)
        return _rgb(image)

    def duration(self, i: int) -> int:
        """Milliseconds, with a 100 ms fallback for missing frame delays."""
        return round(self._seek(i).info.get('duration', 100))

    def close(self):
        self._image.close()


def load_cube(path) -> ImageFilter.Color3DLUT:
    """Read a red-fastest 3D .cube, including optional input bounds."""
    size = None
    table = []
    bounds = {'DOMAIN_MIN': (0.,) * 3, 'DOMAIN_MAX': (1.,) * 3}
    with open(path, encoding='utf-8-sig') as source:
        for line_num, line in enumerate(source, 1):
            parts = line.partition('#')[0].split()
            if not parts or parts[0] == 'TITLE':
                continue
            key = parts[0]
            if key == 'LUT_3D_SIZE':
                if size is not None or len(parts) != 2 or not 2 <= int(parts[1]) <= 65:
                    raise ValueError('Expected one LUT_3D_SIZE from 2 to 65')
                size = int(parts[1])
                continue
            values = tuple(map(float, parts[1:] if key in bounds else parts))
            if len(values) != 3 or not all(map(isfinite, values)):
                raise ValueError(f'Invalid .cube row {line_num}')
            if key in bounds:
                bounds[key] = values
            elif size is None or len(table) >= 3 * size ** 3:
                raise ValueError(f'Unexpected .cube data at line {line_num}')
            else:
                table.extend(values)
    if size is None or len(table) != 3 * size ** 3:
        raise ValueError('Incomplete 3D LUT')
    low, high = bounds['DOMAIN_MIN'], bounds['DOMAIN_MAX']
    if any(a >= b for a, b in zip(low, high)):
        raise ValueError('Invalid LUT domain')
    lut = ImageFilter.Color3DLUT(size, table)
    if low != (0.,) * 3 or high != (1.,) * 3:
        lut.input_curve = [round((v - a * 255) / (b - a))
                           for a, b in zip(low, high) for v in range(256)]
    return lut


def _tone_curve(exposure, contrast):
    # Apply EV in linear light, then contrast in sRGB, quantizing only once.
    gain = 2 ** exposure
    curve = []
    for value in range(256):
        x = value / 255
        x = (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4) * gain
        x = 12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055
        curve.append(round(255 * (.5 + (x - .5) * (1 + contrast / 100))))
    return curve * 3


def adjust(image, exposure, contrast, saturation, lut, strength):
    """Apply EV, contrast, saturation and a percentage mix of the LUT."""
    if not (-5 <= exposure <= 5 and -100 <= contrast <= 100
            and -100 <= saturation <= 100 and 0 <= strength <= 100):
        raise ValueError('Adjustment outside allowed range')
    source = image if image.mode in ('RGB', 'RGBA') else _rgb(image)
    rgb = source.convert('RGB')
    if exposure or contrast:
        rgb = rgb.point(_tone_curve(exposure, contrast))
    if saturation:
        rgb = ImageEnhance.Color(rgb).enhance(1 + saturation / 100)
    if lut is not None and strength:
        curve = getattr(lut, 'input_curve', None)
        graded = (rgb.point(curve) if curve else rgb).filter(lut)
        rgb = graded if strength == 100 else Image.blend(rgb, graded, strength / 100)
    if source.mode == 'RGBA':
        rgb.putalpha(source.getchannel('A'))
    return rgb


def save(image, path, options=None):
    """Export a still from immutable options; never resize the source in place."""
    ext = Path(path).suffix.lower()
    quality = options.quality if options else 95
    compression = options.compression if options else 6
    edge = options.longEdge if options else 0
    if edge and max(image.size) > edge:
        image = image.copy()
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS, reducing_gap=2)
    if ext == '.png':
        image.save(path, format='PNG', compress_level=compression)
    elif ext in ('.jpg', '.jpeg'):
        if image.has_transparency_data:
            rgba = image.convert('RGBA')
            rgb = Image.new('RGB', image.size, 'white')
            rgb.paste(rgba, mask=rgba.getchannel('A'))
        else:
            rgb = image.convert('RGB')
        rgb.save(path, format='JPEG', quality=quality, subsampling=0,
                 icc_profile=image.info.get('icc_profile'))
    else:
        raise ValueError('Expected a PNG or JPEG filename')
