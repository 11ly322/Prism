"""Display-only ICC conversion. Cache transforms per worker, not across threads."""
from pathlib import Path
from threading import local
from PIL import ImageCms
import numpy as np
_tls=local()

def load_profile(path):
    p=Path(path);key=(str(p),p.stat().st_mtime_ns)
    if getattr(_tls,'key',None)!=key:
        if p.stat().st_size>32*1024*1024:raise ValueError('显示配置过大')
        with p.open('rb') as stream:profile=ImageCms.getOpenProfile(stream)
        transform=ImageCms.buildTransform(ImageCms.createProfile('sRGB'),profile,'RGB','RGB',renderingIntent=1)
        _tls.transform=transform;_tls.key=key
    return _tls.transform


def monitor(im,profile='',clipping=False):
    if not profile and not clipping:return im
    rgb=im.convert('RGB')
    result=ImageCms.applyTransform(rgb,load_profile(profile)) if profile else rgb
    if clipping:
        from PIL import Image
        pixels=np.asarray(rgb);a=np.array(result)
        a[pixels.max(axis=2)<=1]=[28,96,255];a[pixels.max(axis=2)>=254]=[255,45,24]
        result=Image.fromarray(a)
    if im.mode=='RGBA':result.putalpha(im.getchannel('A'))
    return result
