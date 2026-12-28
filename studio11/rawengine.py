"""Single-frame RAW decoding. An embedded JPEG is never used for an export."""
import io
from pathlib import Path
import os
from threading import BoundedSemaphore
import numpy as np
from PIL import Image, ImageCms, ImageOps
import rawpy
import tifffile
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider
from floatpipe import render16, resize_linear, number, options
from framing import region

EXTENSIONS = frozenset('nef nrw cr2 cr3 crw arw sr2 srf raf rw2 orf ori pef dng srw 3fr fff iiq mos mrw erf x3f mef rwl kdc dcr raw bay cap'.split())
ICC = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
# Bound concurrent raw buffers when a folder, the image and a LUT sheet open together.
_DECODE = BoundedSemaphore(2)


def is_raw(path):
    return Path(path).suffix.lower()[1:] in EXTENSIONS


def is_prism_tiff(path):
    if Path(path).suffix.lower() not in ('.tif','.tiff'):return False
    try:
        with tifffile.TiffFile(path) as t:
            p=t.pages[0]
            return (p.software in ('Prism 10 Studio Alpha 4','Prism 11 Studio') and p.bitspersample==16 and
                    p.samplesperpixel==3 and p.photometric==2 and p.compression==1 and
                    p.imagewidth*p.imagelength<=150_000_000 and len(t.pages)==1)
    except (OSError,ValueError,IndexError,AttributeError):return False


def open_raw(path):
    # Python's file input also supports Unicode paths on Windows.
    if os.name=='nt' and not str(path).isascii():
        with open(path,'rb') as fp: return rawpy.imread(fp)
    return rawpy.imread(str(path))


_SPACES = {'srgb': rawpy.ColorSpace.sRGB, 'p3': rawpy.ColorSpace.P3D65,
           '2020': rawpy.ColorSpace.Rec2020}


def _decode_key(opts):
    gamut = str(opts.get('gamut'))
    return (gamut if gamut in _SPACES else 'srgb',
            bool(number(opts, 'kelvin', 1800, 25000)),
            bool(number(opts, 'recovery', 0)),
            opts.get('demosaic') == 'dcb')


def _decode(raw, half, key):
    gamut, daylight, recover, dcb = key
    balance = raw.daylight_whitebalance if daylight else raw.camera_whitebalance
    known = balance is not None and all(v > 0 and np.isfinite(v) for v in balance[:3])
    kwargs = {}
    if dcb:
        pattern = raw.raw_pattern
        if pattern is None or pattern.shape != (2, 2) or raw.num_colors != 3:
            raise ValueError('DCB 仅适用三色 Bayer RAW，请切换到默认解码')
        kwargs.update(demosaic_algorithm=rawpy.DemosaicAlgorithm.DCB,
                      dcb_iterations=2, dcb_enhance=True)
    # LibRaw uses max rather than min WB coefficient for non-clipping modes.
    # Restore the difference in float, so the recovered headroom survives exposure.
    headroom = max(balance[:3]) / min(balance[:3]) if recover and known else 1.
    result = raw.postprocess(output_bps=16, gamma=(1, 1), output_color=_SPACES[gamut],
        use_camera_wb=known and not daylight, use_auto_wb=not known, no_auto_bright=True,
        half_size=half, highlight_mode=(rawpy.HighlightMode.ReconstructDefault if recover
                                       else rawpy.HighlightMode.Clip), **kwargs)
    if result.dtype != np.uint16 or result.ndim != 3 or result.shape[2] != 3:
        raise ValueError('当前 RAW 不是可处理的三通道图像')
    return result, ('日光基准' if daylight else '相机白平衡') if known else '自动白平衡', headroom


def post(raw, half=False):
    return _decode(raw, half, _decode_key({}))[:2]


def as_image(rgb):
    # Round the 16-bit output once at the display / JPEG / PNG boundary.
    result=Image.fromarray(((rgb.astype(np.uint32)+128)//257).astype(np.uint8))
    result.info['icc_profile']=ICC
    return result


def save16(rgb, dest):
    tifffile.imwrite(dest, rgb, photometric='rgb', metadata=None, iccprofile=ICC,
                     software='Prism 10 Studio Alpha 4', compression=None)


class RawDocument:
    count=1
    def __init__(self,path):
        self.path = path
        self.variant = self.variant_key = None
        self.proxy = self.proxy_limit = None
        self.is_tiff=not is_raw(path)
        if self.is_tiff:
            self.encoded=tifffile.imread(path)
            if self.encoded.dtype!=np.uint16 or self.encoded.ndim!=3 or self.encoded.shape[-1]!=3:
                raise ValueError('RGB TIFF layout')
            self.size=self.encoded.shape[1],self.encoded.shape[0]
            self.wb='已显影 TIFF'; self.details='16 bit / 通道'
            ramp=np.arange(65536,dtype=np.float32)/65535
            linear=np.where(ramp<=.04045,ramp/12.92,((ramp+.055)/1.055)**2.4)
            self.linear=np.rint(linear*65535).astype(np.uint16)[self.encoded]
            return
        try:
            with _DECODE, open_raw(path) as raw:
                self.linear, self.wb=post(raw)
                self.size=self.linear.shape[1], self.linear.shape[0]
                try:
                    meta=raw.other
                    fields=[f'ISO {meta.iso_speed:.0f}' if meta.iso_speed else '',
                            f'{meta.focal_length:g} mm' if meta.focal_length else '',
                            f'f/{meta.aperture:.1f}' if meta.aperture else '',
                            f'1/{1/meta.shutter_speed:.0f} s' if 0<meta.shutter_speed<.5 else (f'{meta.shutter_speed:g} s' if meta.shutter_speed else '')]
                    self.details='   '.join(x for x in fields if x)
                except (ValueError,OverflowError,OSError,UnicodeError):self.details=''
        except (rawpy.LibRawError,ValueError) as ex:
            raise ValueError('RAW 无法显影，可能是机型、压缩模式不支持或文件损坏：'+str(ex)) from ex

    def render(self, values, lut, limit=0, *, box=None):
        box = tuple(box) if box else (0, 0, *self.size)
        l, t, r, b = box
        scaled = limit and max(r-l, b-t) > limit
        if self.is_tiff and not scaled:
            from library import DEFAULT
            # Avoid a second sRGB round trip if only post-develop tools are active.
            opts = options(values)
            if tuple(values[:88]) == DEFAULT[:88] and not any(
                    opts.get(k) for k in ('wb', 'kelvin', 'wbTint', 'recovery')):
                return region(self.encoded, box)
        key = _decode_key({} if self.is_tiff else options(values))
        data, headroom = self.linear, 1.
        if key != _decode_key({}):
            # Keep at most one alternative decode. Moving Kelvin/recovery sliders
            # only changes the float transform, not the costly demosaic.
            if key != self.variant_key:
                self.variant = self.variant_key = None
                with _DECODE, open_raw(self.path) as raw:
                    variant, _, headroom = _decode(raw, False, key)
                if variant.shape != self.linear.shape:
                    raise ValueError('RAW 重新解码后尺寸不一致')
                self.variant, self.variant_key = (variant, headroom), key
            data, headroom = self.variant
        data = region(data, box)
        if scaled:
            cache_key = (limit, box, key)
            if self.proxy_limit != cache_key:
                self.proxy = resize_linear(data, limit)
                self.proxy_limit = cache_key
            data = self.proxy
        return render16(data, values, lut, gamut=key[0], headroom=headroom)

    def close(self):
        self.linear = self.proxy = self.variant = self.encoded = None


def thumbnail(path, edge=360):
    with _DECODE, open_raw(path) as raw:
        try:
            thumb=raw.extract_thumb()
            if thumb.format==rawpy.ThumbFormat.JPEG:
                with Image.open(io.BytesIO(thumb.data)) as im:
                    orient=im.getexif().get(274,1)
                    im.draft('RGB',(edge,edge))
                    preview=ImageOps.exif_transpose(im).convert('RGB')
            else:
                preview=Image.fromarray(thumb.data).convert('RGB'); orient=1
            rotate={3:180,5:90,6:270}.get(raw.sizes.flip)
            if orient==1 and rotate: preview=preview.rotate(rotate,expand=True)
        except (rawpy.LibRawError,ValueError,OSError):
            linear,_=post(raw,True)
            from library import DEFAULT
            preview=as_image(render16(linear,DEFAULT,limit=edge))
        preview.thumbnail((edge,edge))
        return preview


class RawThumbs(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self.files={}

    def requestImage(self,key,size,requested):
        path=self.files.get(key.split('/')[0])
        if not path:return QImage()
        try:
            im=thumbnail(path)
            data=im.tobytes()
            image=QImage(data,im.width,im.height,im.width*3,QImage.Format_RGB888).copy()
        except Exception:
            image=QImage(160,100,QImage.Format_RGB32);image.fill(0xff343940)
        size.setWidth(image.width());size.setHeight(image.height())
        return image
