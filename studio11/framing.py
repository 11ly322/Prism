"""Crop on the oriented pixel grid, before resampling. Meter ungraded sRGB."""
import numpy as np
from PIL import Image


def bounds(size, crop):
    width,height=size
    x,y,w,h=crop
    l=min(width-1,round(x*width));t=min(height-1,round(y*height))
    return l,t,min(width,max(l+1,round((x+w)*width))),min(height,max(t+1,round((y+h)*height)))


def region(data, box):
    l,t,r,b=box
    if isinstance(data,Image.Image):
        return data if box==(0,0,*data.size) else data.crop(box)
    return data[t:b,l:r]


def retouch(data, strength, details):
    if not strength:return data,-1
    from portrait import beautify
    if not isinstance(data,Image.Image):return beautify(data,strength,details)
    rgb,count=beautify(np.asarray(data.convert('RGB')),strength,details)
    if not count:return data,0
    result=Image.fromarray(rgb)
    if data.mode=='RGBA':result.putalpha(data.getchannel('A'))
    result.info.update(data.info)
    return result,count


def meter(rgba):
    # Trim both tails and blend geometric and median luminance for backlit scenes.
    rgb=rgba[rgba[...,3]>32,:3].astype(np.float32)/255
    if not len(rgb):return 0.
    rgb=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    lum=rgb @ np.array([.2126,.7152,.0722],np.float32)
    low,mid,high=np.percentile(lum,[5,50,98])
    if high<.0001:return 0.
    key=.5*mid+.5*np.exp(np.mean(np.log(np.clip(lum,max(low,.002),max(high,.002)))))
    ev=np.log2(.18/max(.001,key))
    if ev>0: ev=min(ev,max(0,np.log2(.94/high))+.3)
    return round(float(np.clip(ev,-2,2)),2)
