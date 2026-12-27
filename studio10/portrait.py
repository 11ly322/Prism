"""Offline YuNet detection and conservative landmark-guided retouching."""
from pathlib import Path
from threading import local
import numpy as np

_MODEL = Path(__file__).with_name('models') / 'face_detection_yunet_2023mar.onnx'
_tls = local()


def _faces(rgb):
    import cv2 as cv
    h, w = rgb.shape[:2]
    scale = min(1., 1024 / max(h, w))
    size = max(1, round(w * scale)), max(1, round(h * scale))
    if min(size) < 16:
        return []
    small = cv.resize(rgb, size, interpolation=cv.INTER_AREA) if scale < 1 else rgb
    if rgb.dtype == np.uint16:
        small = cv.convertScaleAbs(small, alpha=1 / 257)
    # A detector owns mutable DNN buffers and input dimensions. Never share it
    # between the interactive decoder and the full-size export worker.
    if not hasattr(_tls, 'detector'):
        # Loading in memory also supports non-ASCII Windows extraction paths.
        model = np.frombuffer(_MODEL.read_bytes(), np.uint8)
        _tls.detector = cv.FaceDetectorYN.create('onnx', model, np.empty(0, np.uint8),
                                                size, 0.8, 0.3, 5000)
    # Sliding a control does not change detector input. Reuse only the last
    # exact match per thread, never detections from another frame or crop.
    cache = getattr(_tls, 'recent', None)
    if cache is not None and cache[0] == (w,h) and np.array_equal(cache[1],small):
        return cache[2]
    detector = _tls.detector
    detector.setInputSize(size)
    _, faces = detector.detect(cv.cvtColor(small, cv.COLOR_RGB2BGR))
    if faces is None:
        faces = []
    else:
        faces[:, :14:2] *= w / size[0]
        faces[:, 1:14:2] *= h / size[1]
    _tls.recent = (w,h), small.copy(), faces
    return faces


DEFAULT_DETAILS = (50, 50, 50, 50, 50, 50)


def _correct(src, u, v, points, controls):
    """Return only the RGB correction; sizes here are relative to one detected face."""
    import cv2 as cv
    smooth, blemish, uniform, under_eye, light, texture = (n / 100 for n in controls)
    sh, sw = src.shape[:2]
    radius = max(1, min(6, round(min(sh, sw)*.013)))
    ycc = cv.cvtColor(src, cv.COLOR_RGB2YCrCb)
    lum, chroma = ycc[:, :, 0], ycc[:, :, 1:]
    # Measure the baselines on the subject, not against an absolute complexion.
    mask = np.clip((1 - ((u-.5)/.48)**2 - ((v-.5)/.48)**2) * 3.8, 0, 1)
    direction = points[1] - points[0]
    length = float(np.linalg.norm(direction))
    cs, sn = direction / length if length > .03 else (1., 0.)
    eyes = np.zeros((sh, sw), np.float32)
    # Follow head tilt for the eye bags and the feathered feature exclusions.
    for i, ((px, py), rx, ry) in enumerate(zip(points, (.21,.21,.105,.22,.22), (.132,.132,.075,.113,.113))):
        dx, dy = u-px, v-py
        local_x, local_y = cs*dx + sn*dy, cs*dy - sn*dx
        r2 = (local_x/rx)**2 + (local_y/ry)**2
        mask *= np.clip((r2 - .43)*1.8, 0, 1)
        if i < 2:
            eyes += np.exp(-((local_x/.14)**2 + ((local_y-.13)/.063)**2))
    # Exclude the center of the lips even for an open mouth.
    lip = points[3:5].mean(axis=0)
    mask *= np.clip((((u-lip[0])/.17)**2 + ((v-lip[1])/.095)**2 - .4)*1.8, 0, 1)
    sample = (mask > .6) & (lum > .035) & (lum < .97)
    if not sample.any():return None
    sample_ycc = ycc[sample]
    # Bound the median work on large faces; operate in float32 throughout.
    sample_ycc = sample_ycc[::max(1,len(sample_ycc)//8192)]
    center = np.median(sample_ycc, axis=0)
    mad = np.median(np.abs(sample_ycc-center), axis=0)
    spread = np.clip(2.8*mad[1:]+.026, .039, .095)
    offset = chroma - center[1:]
    mask *= np.exp(-.58*np.sum((offset/spread)**2, axis=2))
    mask *= np.clip(lum/.095,0,1) * np.clip((1-lum)/.11,0,1)
    # Keep strong edges such as hair, glasses and beard contours intact.
    edge = cv.magnitude(cv.Sobel(lum, cv.CV_32F, 1, 0, scale=.125),
                        cv.Sobel(lum, cv.CV_32F, 0, 1, scale=.125))
    mask *= 1/(1+(edge/.102)**2)
    amount = float(np.clip((.70-center[0])*1.5+.62,.28,1.20))
    sigma = float(np.clip(.045+.30*mad[0],.05,.098))
    base = cv.bilateralFilter(lum, 2*radius+1, sigma, .90*radius)
    # Frequency separation: retain a bounded part of the finest texture while
    # softening mid-scale variations. Texture alone never sharpens a face.
    fine = lum - cv.GaussianBlur(lum,(0,0),max(.55, .32*radius))
    micro = np.clip(fine, -.033, .033)
    correction = (base-lum + texture*.80*micro) * (.94*smooth)
    # A local, two-scale dark/red outlier target avoids cloning unrelated skin.
    small = cv.GaussianBlur(lum,(0,0),max(.42,.42*radius))
    wide = cv.GaussianBlur(lum,(0,0),1.7*radius)
    red = chroma[:,:,0]
    red_peak = np.maximum(0,red-cv.GaussianBlur(red,(0,0),1.8*radius))
    spot = np.clip((wide-small + .9*red_peak-.013)/.057,0,1)
    spot *= np.clip((.21-np.abs(wide-lum))/.075,0,1)
    correction += blemish*spot*np.clip(wide-lum,0,.105)*.78
    # Lift genuine shadows under each eye; do not paint over lit cheeks.
    shadow = np.maximum(0, .58*center[0]+.42*wide-base)
    correction += under_eye*eyes*np.minimum(.080, shadow*.65)
    correction += light*amount*.218*lum*(1-lum)
    # Correct local color variation, but preserve the individual's median hue.
    tint = -offset * (.52*uniform + .40*blemish*spot)[:,:,None]
    delta = cv.cvtColor(np.dstack((np.zeros_like(lum), tint+.5)),cv.COLOR_YCrCb2RGB)
    delta += np.clip(correction,-.09,.125)[:,:,None]
    return delta*mask[:,:,None]


def _retouch(out, face, amount, details):
    import cv2 as cv
    x, y, w, h = face[:4]
    x0, y0 = max(0, int(x)), max(0, int(y))
    patch = out[y0:int(np.ceil(y+h)), x0:int(np.ceil(x+w))]
    ph, pw = patch.shape[:2]
    if min(ph, pw) < 8:
        return
    # Work on bounded patches, then transfer only the correction (not a
    # resampled face) back to the original, retaining full-resolution detail.
    ratio = min(1., 768 / max(ph, pw))
    sw, sh = max(1, round(pw * ratio)), max(1, round(ph * ratio))
    top = np.iinfo(out.dtype).max
    src = cv.resize(patch, (sw, sh), interpolation=cv.INTER_AREA).astype(np.float32) / top
    yy, xx = np.ogrid[:sh, :sw]
    u = ((xx.astype('f') + .5) * pw/sw + x0 - x) / w
    v = ((yy.astype('f') + .5) * ph/sh + y0 - y) / h
    points = (face[4:14].reshape(5,2) - face[:2]) / face[2:4]
    delta = _correct(src, u, v, points, details)
    if delta is None:return
    delta *= amount*top
    # Restrict scratch memory even for full-frame high-resolution portraits.
    columns = (np.arange(pw, dtype='f') + .5) * (sw/pw) - .5
    for start in range(0, ph, 192):
        strip = patch[start:start+192]
        rows = (np.arange(start, start+len(strip), dtype='f') + .5) * (sh/ph) - .5
        dx, dy = np.meshgrid(columns, rows)
        change = cv.remap(delta, dx, dy, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
        strip[:] = np.clip(np.rint(strip + change), 0, top)


def beautify(rgb, strength, details=DEFAULT_DETAILS):
    """Return (RGB, count); smoothing, spots, complexion, eye shadow, light, texture."""
    if not isinstance(details, (list,tuple)) or len(details)!=6 or not all(
            isinstance(n,(int,np.integer)) and not isinstance(n,bool) and 0<=n<=100 for n in details):
        raise ValueError('Expected six integer portrait parameters in 0..100')
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype not in (np.uint8, np.uint16):
        raise ValueError('Expected RGB uint8 or uint16')
    if not isinstance(strength, (int, np.integer)) or not 0 <= strength <= 100:
        raise ValueError('Expected integer strength in 0..100')
    if not strength or min(rgb.shape[:2]) < 16:
        return rgb, 0
    faces = _faces(rgb)
    if not len(faces):
        return rgb, 0
    if not any(details[:5]):return rgb,len(faces)
    out = rgb.copy(order='C')
    for face in faces:
        _retouch(out, face, int(strength) / 100, details)
    return out, len(faces)
