"""Relative scene radiance from bracketed, static photographs with exposure metadata."""
import numpy as np
from PIL import Image
from rawengine import is_raw,open_raw


def exposure(path):
    if is_raw(path):
        with open_raw(path) as raw:
            info=raw.other
            t,iso,f=info.shutter_speed,info.iso_speed,info.aperture
    else:
        with Image.open(path) as im:
            ex=im.getexif();tags=dict(ex);tags.update(ex.get_ifd(34665))
            t,iso,f=tags.get(33434),tags.get(34855),tags.get(33437)
    if isinstance(iso,tuple):iso=iso[0]
    if not all(x and 0<float(x)<1e6 for x in [t,iso,f]):raise ValueError('需要每张照片的快门、光圈与 ISO 元数据')
    return float(t)*float(iso)/float(f)**2


def merge(images,exposures,tick):
    # Work in linear sRGB with midtone weights. Use the shortest frame for
    # all-clipped pixels and longest for very deep shadows, never divide by zero.
    weights=np.asarray(exposures,dtype='f')
    if len(images)!=len(weights) or not np.isfinite(weights).all() or min(weights)<=0 or max(weights)/min(weights)<1.1:
        raise ValueError('请使用同一静止场景的不同曝光照片')
    scale=np.exp(np.median(np.log(weights)))/weights
    ramp=np.arange(256,dtype='f')/255
    linear=np.where(ramp<=.04045,ramp/12.92,((ramp+.055)/1.055)**2.4)
    gain=np.maximum(.00001,1-np.abs(2*ramp-1))**2
    h,w=images[0].shape[:2];result=np.empty((h,w,3),np.float32)
    for y in range(0,h,128):
        tick(50+int(43*y/h),'重建线性相对辐射值')
        strip=result[y:y+128];strip.fill(0);mass=np.zeros_like(strip)
        for i,im in enumerate(images):
            pixels=im[y:y+128];k=gain[pixels];strip+=k*linear[pixels]*scale[i];mass+=k
        strip/=mass
        invalid=mass<1e-8
        if invalid.any():
            short=int(np.argmax(scale));long=int(np.argmin(scale));base=images[short][y:y+128]
            fallback=np.where(base>127,linear[base]*scale[short],linear[images[long][y:y+128]]*scale[long])
            strip[invalid]=fallback[invalid]
    return np.clip(result,0,1e6,out=result)


def display(data):
    lum=data@np.float32([.2126,.7152,.0722]);key=np.exp(np.log(lum+.001).mean())
    linear=data*(.18/key)/(1+lum[...,None]*(.18/key))
    return np.rint(np.clip(linear,0,1)**(1/2.2)*255).astype('u1')
