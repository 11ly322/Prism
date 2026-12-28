"""Prism 11 standalone computational photography. Display RGB plus a separate Bayer mosaic CNN."""
from hashlib import sha256
from pathlib import Path
import io
import os

import cv2 as cv
import numpy as np
from PIL import Image, ImageCms, ImageOps
from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
    QLabel, QListWidget, QProgressBar, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)

import rawengine

MODELS = Path(__file__).resolve().with_name('models11')
HASHES = {'clean': '4b226b29ea243d76b2f21c18fa5cd3dc84b91046b16a240eb0cbd7e822772fd8',
          'x2': 'f921a049a95aff2c9a0c7d9f4d1e21f47684e83cc548c6dc2c2b6442480d74e5',
          'bayer': 'f1e39f9ff8579ea0be6fb87c15ab646ccf0379923a7d64e839d1b1c9b1cb3f14'}
# title, minimum, maximum, capture / method notes
MODES = {
    'clean': ('AI 降噪  ·  PatchNet', 1, 1, '单张。亮度 CNN 残差降噪，色度双边滤波。适合中轻度随机噪声。'),
    'x2': ('AI 超分辨率  ·  2×', 1, 1, '单张。子像素 CNN 重建亮度，色度双三次放大；无法保证恢复真实细节。'),
    'bayer': ('AI RAW 降噪  ·  Bayer 实验版', 1, 1, '仅支持单张 2×2 Bayer 原片，分色位 CNN 在去马赛克前降噪。非机型标定，强降噪可能损失纹理。'),
    'hdr': ('HDR 包围  ·  曝光融合', 2, 9, '同一静止场景的不同曝光。Mertens 多尺度融合，输出 SDR，不是辐射度图。'),
    'radiance': ('HDR 辐射图 · RGBE', 2, 9, '同机位包围曝光，需快门/光圈/ISO。输出线性相对亮度 .hdr 文件；仅预览做色调映射。'),
    'pano': ('全景  ·  平面拼接', 2, 10, '按相邻顺序排列，建议重叠 35–60%。特征配准、透视变换与羽化，适合小转角。'),
    'focus': ('景深合成  ·  焦点堆栈', 2, 16, '从近到远依序拍摄。按局部清晰度融合，扩展合焦范围。'),
    'depth': ('相对深度图  ·  焦点堆栈', 2, 16, '从近到远依序拍摄。估计相对焦平面，近黑远白，不是绝对距离。'),
    'bokeh': ('深度虚化  ·  焦点堆栈', 2, 16, '从近到远依序拍摄。按清晰度估计相对深度，焦点 0 为首帧、100 为末帧。'),
    'map': ('深度虚化  ·  指定深度图', 2, 2, '第一张是照片，第二张是同尺寸灰度深度图。焦点 0 为黑、100 为白。'),
    'polar': ('去反射  ·  多帧暗值融合', 2, 9, '同机位旋转偏振镜，锁定曝光。选取低亮度帧抑制变化的反光，不能去除固定倒影。'),
    'mean': ('堆栈降噪  ·  均值', 2, 16, '同机位、同曝光。多帧平均，降低随机噪声，也可平滑水流。'),
    'median': ('移除过客  ·  中值', 3, 15, '同机位、同曝光。每处背景需在超过一半的照片中可见。'),
    'light': ('光轨  ·  变亮堆栈', 2, 24, '固定机位连拍。逐像素保留各帧中的亮部，适合车流和星轨。'),
}
STACKS = MODES.keys() - {'clean', 'x2', 'bayer', 'pano', 'map'}


class Cancelled(Exception):
    pass


def _silent(percent, message):
    pass


def _read(path, edge):
    if rawengine.is_raw(path):
        doc = rawengine.RawDocument(path)
        try:
            from library import DEFAULT
            return np.array(rawengine.as_image(doc.render(DEFAULT, None, limit=edge)))
        finally:
            doc.close()
    with Image.open(path) as im:
        if im.width*im.height > 120_000_000:
            raise ValueError('单张超过 1.2 亿像素，请先缩小原图')
        if edge:
            im.draft('RGB', (edge, edge))
            im.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        image = ImageOps.exif_transpose(im)
        if 'A' in image.getbands() or 'transparency' in image.info:
            rgba = image.convert('RGBA')
            image = Image.new('RGB', image.size, 'white')
            image.paste(rgba, mask=rgba.getchannel('A'))
        profile = im.info.get('icc_profile')
        if profile and image.mode in ('RGB', 'CMYK'):
            image = ImageCms.profileToProfile(image, io.BytesIO(profile),
                                              ImageCms.createProfile('sRGB'), outputMode='RGB')
        return np.array(image.convert('RGB'))


def _net(mode):
    data = (MODELS / f'patchnet-{mode}.onnx').read_bytes()
    if sha256(data).hexdigest() != HASHES[mode]:
        raise ValueError('模型校验失败，请重新安装完整模型')
    return cv.dnn.readNetFromONNX(np.frombuffer(data, np.uint8))


class _Inference:
    """One net per job. OpenCL is a preference, not a guarantee of GPU execution."""
    def __init__(self, mode, opencl=False):
        self.mode = mode
        self.net = _net(mode)
        self.target = 'CPU'
        if opencl:
            self.target = 'CPU 回退'
            try:
                if (cv.ocl.useOpenCL() and cv.dnn.DNN_TARGET_OPENCL in
                        cv.dnn.getAvailableTargets(cv.dnn.DNN_BACKEND_OPENCV)):
                    self.net.setPreferableBackend(cv.dnn.DNN_BACKEND_OPENCV)
                    self.net.setPreferableTarget(cv.dnn.DNN_TARGET_OPENCL)
                    self.target = 'OpenCL 优先'
            except cv.error:
                self.net = _net(mode)

    def __call__(self, plane):
        blob = np.ascontiguousarray(plane[None, None])
        try:
            self.net.setInput(blob)
            out = self.net.forward()[0]
            if not np.isfinite(out).all():
                raise ArithmeticError('DNN 输出异常')
            return out
        except (cv.error, ArithmeticError):
            if self.target != 'OpenCL 优先':
                raise
            self.net = _net(self.mode)
            self.target = 'CPU 回退'
            return self(plane)


def _mosaic(raw, model, amount, tick):
    """Modify only the current LibRaw unpack buffer. Never mix the four phases."""
    pattern = raw.raw_pattern
    if pattern is None or pattern.shape != (2, 2) or raw.raw_image_visible.ndim != 2:
        raise ValueError('仅接受 2×2 Bayer 马赛克 RAW，不支持 X-Trans、线性或多层传感器')
    buffer = raw.raw_image_visible
    if buffer.size > 64_000_000 or min(buffer.shape) < 16:
        raise ValueError('Bayer 模式支持 16 px 至 6400 万像素的可见原始画面')
    # raw_pattern starts at the sensor origin, not necessarily the visible area.
    phase = raw.raw_colors_visible[:2, :2].copy()
    layout = bytes(raw.color_desc[c] for c in phase.flat)
    if layout not in (b'RGGB', b'GRBG', b'BGGR', b'GBRG'):
        raise ValueError('需要红、绿、蓝三色 Bayer 阵列')
    pad, tile = 4, 320
    levels = raw.camera_white_level_per_channel
    for index, channel in enumerate(phase.flat):
        row, col = divmod(index, 2)
        plane = buffer[row::2, col::2]
        black = raw.black_level_per_channel[channel]
        white = levels[channel] if levels and levels[channel] > black else raw.white_level
        if white <= black:
            raise ValueError('无法确定 RAW 黑白电平')
        # Keep an immutable halo source across every tile of this CFA phase.
        source = cv.copyMakeBorder(plane, pad, pad, pad, pad, cv.BORDER_REFLECT_101)
        h, w = plane.shape
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                pos = index+(y*w+x*min(tile, h-y))/(w*h)
                tick(4+int(20*pos), f'Bayer {index+1} / 4  ·  {model.target}')
                a, b = min(tile, h-y), min(tile, w-x)
                data = source[y:y+a+2*pad, x:x+b+2*pad].astype('f')
                linear = np.clip((data-black)/(white-black), 0, 1)
                signal = np.sqrt(linear+.0025)
                correction = model(signal)[0]
                # Subtract the network DC bias, preserve edges, clipped values
                # and below-black samples. No per-camera calibration is implied.
                gradient = cv.magnitude(cv.Sobel(signal, cv.CV_32F, 1, 0, scale=.125),
                                        cv.Sobel(signal, cv.CV_32F, 0, 1, scale=.125))
                mask = amount/(1+(gradient/.075)**2)
                mask *= (data>black) & (data<white)
                clean = np.square(np.maximum(.05, signal+mask*(correction-model.bias)))-.0025
                delta = (np.clip(clean, 0, 1)-linear)*(white-black)
                plane[y:y+a, x:x+b] = np.rint((data+delta)[pad:-pad, pad:-pad])


def _bayer(path, amount, edge, tick, opencl):
    from floatpipe import render16
    from library import DEFAULT
    if not rawengine.is_raw(path):
        raise ValueError('请选择 Bayer RAW 原片')
    tick(1, '解包 RAW 传感器数据')
    model = _Inference('bayer', opencl)
    model.bias = model(np.full((9, 9), .5, 'f'))[0, 4, 4]
    with rawengine._DECODE, rawengine.open_raw(path) as raw:
        _mosaic(raw, model, amount, tick)
        tick(85, '去马赛克与相机白平衡')
        linear, _ = rawengine.post(raw)
    tick(90, '16 位 sRGB 显影')
    return render16(linear, DEFAULT, limit=edge)


def _enhance(rgb, mode, amount, tick, opencl=False):
    net = _Inference(mode, opencl)
    scale = 2 if mode == 'x2' else 1
    h, w = rgb.shape[:2]
    out = np.empty((h*scale, w*scale, 3), np.uint8)
    tile, pad = 320, 4
    padded = cv.copyMakeBorder(rgb, pad, pad, pad, pad, cv.BORDER_REFLECT_101)
    for y in range(0, h, tile):
        for x in range(0, w, tile):
            tick(20+int(75*(y*w+x*min(tile, h-y))/(w*h)), 'PatchNet  ·  ' + net.target)
            a, b = min(tile, h-y), min(tile, w-x)
            block = padded[y:y+a+2*pad, x:x+b+2*pad].astype(np.float32)/255
            ycc = cv.cvtColor(block, cv.COLOR_RGB2YCrCb)
            lum = ycc[:, :, 0]
            residual = net(lum)
            if scale == 2:
                large = cv.resize(ycc, None, fx=2, fy=2, interpolation=cv.INTER_CUBIC)
                reconstructed = (residual + lum).reshape(2, 2, *lum.shape).transpose(2, 0, 3, 1)
                large[:, :, 0] += amount * (reconstructed.reshape(large.shape[:2])-large[:, :, 0])
                ycc = large
            else:
                ycc[:, :, 0] += amount * residual[0]
                for c in (1, 2):
                    plane = ycc[:, :, c]
                    plane += amount * (cv.bilateralFilter(plane, 7, .105, 2)-plane)
            margin = scale*pad
            core = ycc[margin:-margin, margin:-margin]
            result = cv.cvtColor(core, cv.COLOR_YCrCb2RGB)
            out[y*scale:(y+a)*scale, x*scale:(x+b)*scale] = np.clip(result*255+.5, 0, 255)
    return out


def _gray(rgb):
    return cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)


def _features(rgb):
    small = _gray(rgb)
    h, w = small.shape
    ratio = min(1., 1500/max(h, w))
    if ratio < 1:
        small = cv.resize(small, None, fx=ratio, fy=ratio, interpolation=cv.INTER_AREA)
    points, desc = cv.SIFT_create(nfeatures=4500).detectAndCompute(small, None)
    coords = np.array([p.pt for p in points], np.float32)/ratio
    return coords, desc


def _transform(first, second, pano=False):
    dst, d1 = first
    src, d2 = second
    if min(len(dst), len(src)) >= 8:
        pairs = cv.BFMatcher().knnMatch(d2, d1, k=2)
        good = [a for a, b in pairs if a.distance < .755*b.distance]
        if len(good) >= 8:
            a = src[[m.queryIdx for m in good]]
            b = dst[[m.trainIdx for m in good]]
            if pano:
                matrix, mask = cv.findHomography(a, b, cv.RANSAC, 3.5)
            else:
                matrix, mask = cv.estimateAffinePartial2D(a, b, method=cv.RANSAC)
            if matrix is not None and mask.sum() >= max(7, .27*len(good)):
                return matrix
    raise ValueError('配准失败：请检查重叠、顺序与纹理。三脚架固定堆栈可关闭自动对齐。')


def _align(images, tick):
    ref = _features(images[0])
    h, w = images[0].shape[:2]
    for i in range(1, len(images)):
        tick(22+int(23*i/len(images)), '校正位移与旋转')
        m = _transform(ref, _features(images[i]))
        if not .75 < np.linalg.det(m[:, :2]) < 1.32 or np.max(np.abs(m[:, 2])/[w, h]) > .22:
            raise ValueError('堆栈机位偏差过大，无法对齐')
        images[i] = cv.warpAffine(images[i], m, (w, h), borderMode=cv.BORDER_REFLECT_101)


def _panorama(images, tick):
    transforms = [np.eye(3)]
    bounds = []
    for i, rgb in enumerate(images):
        tick(20+int(33*i/len(images)), '匹配相邻画面')
        points = _features(rgb)
        if i:
            transforms.append(transforms[-1] @ _transform(last, points, True))
        last = points
        h, w = rgb.shape[:2]
        corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        xy = cv.perspectiveTransform(corners[None], transforms[-1])[0]
        if (not np.isfinite(xy).all() or not cv.isContourConvex(xy) or
                not .18 < cv.contourArea(xy)/(w*h) < 5):
            raise ValueError('全景透视变形过大，请重新选择相邻视角')
        bounds.extend(xy)
    x0, y0 = np.floor(np.min(bounds, axis=0))
    width, height = map(int, np.ceil(np.max(bounds, axis=0))-[x0, y0])
    if width*height > 32_000_000 or max(width, height) > 30000:
        raise ValueError('全景画布过大，请缩小输入或减少张数')
    shift = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]])
    out = np.zeros((height, width, 3), np.float32)
    total = np.zeros((height, width), np.float32)
    for i, (rgb, transform) in enumerate(zip(images, transforms)):
        tick(55+int(37*i/len(images)), '羽化拼接')
        h, w = rgb.shape[:2]
        yy, xx = np.ogrid[:h, :w]
        weight = np.minimum(np.minimum(yy+1, h-yy), np.minimum(xx+1, w-xx)).astype(np.float32)
        size = (width, height)
        alpha = cv.warpPerspective(weight, shift @ transform, size)
        layer = cv.warpPerspective(rgb, shift @ transform, size, borderMode=cv.BORDER_REPLICATE)
        total += alpha
        for c in range(3):
            out[:, :, c] += layer[:, :, c]*alpha
    out /= np.maximum(total, .001)[:, :, None]
    return np.clip(out+.5, 0, 255).astype(np.uint8)


def _blur(rgb, depth, focus, amount, tick):
    # Blur at several radii; exclude in-focus pixels when estimating background
    # colour so sharp foreground silhouettes don't bleed into distant planes.
    distance = np.clip(np.abs(depth-focus)*1.7-.055, 0, 1)
    distance = cv.GaussianBlur(distance, (0, 0), 1.3)
    result = rgb.astype(np.float32)
    radius = max(1., min(rgb.shape[:2])*.018*amount)
    for i in range(1, 5):
        tick(72+i*4, '按焦距分层虚化')
        sigma = max(.55, radius*i/4)
        alpha = np.clip(distance*4-(i-1), 0, 1)
        weight = np.clip(alpha+.015, 0, 1)
        mass = cv.GaussianBlur(weight, (0, 0), sigma)
        for c in range(3):
            layer = cv.GaussianBlur(rgb[:, :, c]*weight, (0, 0), sigma)/mass
            result[:, :, c] += alpha*(layer-result[:, :, c])
    return np.clip(result+.5, 0, 255).astype(np.uint8)


def _stack(images, mode, focus, amount, tick):
    h, w = images[0].shape[:2]
    if mode == 'hdr':
        tick(50, '融合曝光金字塔')
        # OpenCV MergeMertens uses COLOR_RGB2GRAY internally.
        merged = cv.createMergeMertens(1., 1., 1.).process(images)
        return np.clip(merged*255+.5, 0, 255).astype(np.uint8)
    if mode == 'map':
        return _blur(images[0], _gray(images[1]).astype('f')/255, focus, amount, tick)
    if mode in ('mean', 'median', 'light'):
        out = np.empty_like(images[0])
        for y in range(0, h, 128):
            tick(48+int(45*y/h), '堆栈合并')
            planes = np.stack([im[y:y+128] for im in images])
            if mode == 'mean':
                row = planes.mean(axis=0, dtype='f')
            elif mode == 'median':
                row = np.median(planes, axis=0)
            else:
                row = planes.max(axis=0)
            out[y:y+128] = np.rint(row)
        return out
    accum = np.zeros((h, w, 3), np.float32)
    depth = np.zeros((h, w), np.float32)
    mass = np.zeros_like(depth)
    for i, image in enumerate(images):
        tick(48+int(22*i/len(images)), '估计局部对比度与权重')
        gray = _gray(image).astype(np.float32)
        if mode == 'polar':
            weight = np.exp(-cv.GaussianBlur(gray, (0, 0), 1.8)/13)
        else:
            energy = cv.Laplacian(cv.GaussianBlur(gray, (0, 0), .75), cv.CV_32F)
            weight = (cv.GaussianBlur(np.abs(energy), (0, 0), 3.)+.35)**4
        mass += weight
        depth += weight*(i/(len(images)-1))
        for c in range(3):
            accum[:, :, c] += image[:, :, c]*weight
    depth /= mass
    if mode == 'depth':
        return cv.cvtColor(np.clip(depth*255+.5, 0, 255).astype(np.uint8), cv.COLOR_GRAY2RGB)
    merged = np.clip(accum/mass[:, :, None]+.5, 0, 255).astype(np.uint8)
    if mode == 'bokeh':
        return _blur(merged, depth, focus, amount, tick)
    if mode == 'polar':
        return cv.addWeighted(images[0], 1-amount, merged, amount, 0)
    return merged


def _default_strength(mode):
    # A full synthetic edge correction can oversharpen real camera images.
    return {'x2': 40, 'bayer': 70}.get(mode, 100)


def process(paths, mode, *, edge=2560, strength=None, focus=50, align=True, tick=_silent, opencl=False):
    """Render an independent sRGB array (Bayer: 16-bit, other: 8-bit); no edits or sidecar writes."""
    if strength is None:
        strength = _default_strength(mode)
    paths = [Path(p) for p in paths]
    _, low, high, _ = MODES[mode]
    if not low <= len(paths) <= high or len(set(p.resolve() for p in paths)) != len(paths):
        raise ValueError(f'需要 {low}–{high} 张不同照片')
    if not 0 <= focus <= 100 or not 1 <= strength <= 100 or edge < 0:
        raise ValueError('请检查处理参数')
    if mode == 'bayer':
        return _bayer(paths[0], strength/100, edge, tick, opencl)
    images, pixels = [], 0
    for i, path in enumerate(paths):
        tick(int(20*i/len(paths)), f'读取 {i+1} / {len(paths)}  ·  {path.name}')
        img = _read(path, edge)
        h, w = img.shape[:2]
        if min(w, h) < 16:
            raise ValueError('图像尺寸过小')
        if mode != 'pano' and images and images[0].shape != img.shape:
            raise ValueError('各帧处理尺寸必须一致，请检查方向与比例')
        pixels += w*h
        cap = {'clean': 65, 'x2': 26, 'hdr': 8}.get(mode, 12)
        if w*h > cap*1_000_000 or pixels > 64_000_000:
            raise ValueError(f'超过内存保护限额（单张 {cap} MP、合计 64 MP），请降低输入长边或减少张数')
        images.append(img)
    if mode in HASHES:
        return _enhance(images[0], mode, strength/100, tick, opencl)
    if mode == 'pano':
        return _panorama(images, tick)
    if align and mode in STACKS:
        _align(images, tick)
    if mode=='radiance':
        import radiance11
        return radiance11.merge(images,[radiance11.exposure(p) for p in paths],tick)
    return _stack(images, mode, focus/100, strength/100, tick)


def save_new(rgb, folder, first, mode, tick=_silent):
    """Never open an existing file for writing, even if another job races us."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stem = f'{Path(first).stem[:80]}-Prism-{mode}'
    for n in range(1, 10001):
        ext = 'hdr' if rgb.dtype==np.float32 else 'tif' if rgb.dtype == np.uint16 else 'png'
        path = folder / f'{stem}-{n:03d}.{ext}'
        tick(96, '写入新的 ' + ext.upper())
        try:
            stream = path.open('xb')
        except FileExistsError:
            continue
        info = os.fstat(stream.fileno())
        try:
            with stream:
                if ext == 'hdr':
                    ok,buf=cv.imencode('.hdr',cv.cvtColor(rgb,cv.COLOR_RGB2BGR))
                    if not ok:raise ValueError('HDR 编码失败')
                    stream.write(buf.tobytes())
                elif ext == 'tif':
                    rawengine.save16(rgb, stream)
                else:
                    Image.fromarray(rgb).save(stream, 'PNG', icc_profile=rawengine.ICC, compress_level=3)
                tick(100, '已写入')
        except BaseException:
            if path.exists() and os.path.samestat(info, path.stat()):
                path.unlink()
            raise
        return path
    raise FileExistsError('输出目录中同名文件过多，请改选目录')


class _Job(QThread):
    progress = Signal(int, str)

    def __init__(self, paths, mode, settings, folder):
        super().__init__()
        self.paths, self.mode, self.settings, self.folder = paths, mode, settings, folder
        self.output, self.preview, self.error = None, None, ''
        self.percent = -1

    def tick(self, pct, message):
        if self.isInterruptionRequested():
            raise Cancelled()
        if self.percent != pct:
            self.progress.emit(pct, message)
            self.percent = pct

    def run(self):
        try:
            rgb = process(self.paths, self.mode, **self.settings, tick=self.tick)
            h, w = rgb.shape[:2]
            self.dimensions = f'{w} × {h}'
            ratio = min(1., 1400/max(w, h))
            small = cv.resize(rgb, (max(1, round(w*ratio)), max(1, round(h*ratio))),
                              interpolation=cv.INTER_AREA)
            if small.dtype == np.float32:
                from radiance11 import display
                small=display(small)
            if small.dtype == np.uint16:
                small = cv.convertScaleAbs(small, alpha=1/257)
            self.preview = QImage(small.data, small.shape[1], small.shape[0], small.strides[0],
                                  QImage.Format_RGB888).copy()
            self.tick(95, '准备结果')
            if self.folder is not None:
                self.output = save_new(rgb, self.folder, self.paths[0], self.mode, self.tick)
        except Cancelled:
            self.error = '已取消，本次没有写入文件。'
        except Exception as exc:
            self.error = '处理失败：' + (str(exc) or type(exc).__name__)[:260]


class Panel(QDialog):
    def __init__(self, host):
        super().__init__()
        self.host, self.job = host, None
        self._selection, self._pixmap = None, None
        self.folder = Path(host.data_dir) / 'Computations'
        self.setWindowTitle('计算摄影  ·  Prism 11')
        self.resize(1020, 670)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        body = QHBoxLayout()
        body.setSpacing(18)
        layout.addLayout(body, 1)
        self.controls = QWidget()
        left = QVBoxLayout(self.controls)
        left.setContentsMargins(0, 0, 0, 0)
        self.controls.setMinimumWidth(326)
        body.addWidget(self.controls, 2)
        right = QVBoxLayout()
        body.addLayout(right, 3)

        def button(row, text, callback):
            btn = QPushButton(text)
            btn.setAutoDefault(False)
            btn.clicked.connect(callback)
            row.addWidget(btn)
            return btn

        def percent(label, initial, low=0):
            line = QHBoxLayout()
            caption = QLabel(label)
            line.addWidget(caption)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(low, 100)
            line.addWidget(slider, 1)
            value = QSpinBox()
            value.setRange(low, 100)
            value.setSuffix(' %')
            value.valueChanged.connect(slider.setValue)
            slider.valueChanged.connect(value.setValue)
            slider.setValue(initial)
            line.addWidget(value)
            left.addLayout(line)
            return slider, value, caption

        left.addWidget(QLabel('01   计算方式'))
        self.mode = QComboBox()
        for key, (title, *_) in MODES.items():
            self.mode.addItem(title, key)
        left.addWidget(self.mode)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(48)
        left.addWidget(self.hint)
        self.count = QLabel()
        left.addWidget(self.count)
        self.files = QListWidget()
        self.files.setAlternatingRowColors(False)
        self.files.setMinimumHeight(80)
        self.files.setDragDropMode(QListWidget.InternalMove)
        left.addWidget(self.files, 1)
        row = QHBoxLayout()
        left.addLayout(row)
        button(row, '载入选片', lambda: self.refresh(True))
        button(row, '添加', self._add)
        button(row, '移除', self._remove)
        button(row, '清空', lambda: self._set_files([]))
        self.align = QCheckBox('自动对齐堆栈（小幅平移、旋转、缩放）')
        self.align.setChecked(True)
        left.addWidget(self.align)
        self.opencl = QCheckBox('DNN 优先 OpenCL（不可用时回退 CPU）')
        self.opencl.setToolTip('默认 CPU。驱动决定可用性，不保证所有算子都在 GPU 上执行。')
        left.addWidget(self.opencl)
        left.addSpacing(8)
        left.addWidget(QLabel('03   参数与输出'))
        self.strength = percent('强度', 100, 1)
        self.focus = percent('焦点', 50)
        self.edge = QComboBox()
        for edge in (1280, 1920, 2560, 3840, 0):
            self.edge.addItem(f'输入长边上限  ·  {edge} px' if edge else '输入原尺寸  ·  受内存限额保护', edge)
        self.edge.setCurrentIndex(2)
        left.addWidget(self.edge)
        self.destination = QPushButton()
        self.destination.setAutoDefault(False)
        self.destination.clicked.connect(self._choose_dir)
        left.addWidget(self.destination)
        self._set_dir(self.folder)
        notice = QLabel('读取原片首帧，不套用编辑。Bayer 模式输出 16 位 sRGB TIFF；辐射图为 RGBE HDR；其余先显影，输出 8 位 sRGB PNG。透明铺白，不复制元数据。')
        notice.setWordWrap(True)
        left.addWidget(notice)

        self.caption = QLabel('结果预览')
        right.addWidget(self.caption)
        self.canvas = QLabel('选择计算方式和照片，再点击「预览」')
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setMinimumSize(250, 160)
        self.canvas.setSizePolicy(self.canvas.sizePolicy().Policy.Ignored,
                                  self.canvas.sizePolicy().Policy.Ignored)
        right.addWidget(self.canvas, 1)
        self.status = QLabel('离线处理  ·  不更改原片')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status.setMinimumHeight(42)
        right.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        right.addWidget(self.progress)
        bar = QHBoxLayout()
        right.addLayout(bar)
        self.open_dir = button(bar, '打开目录', self._open_dir)
        bar.addStretch()
        self.cancel = button(bar, '取消', self._cancel)
        self.cancel.setEnabled(False)
        self.preview = button(bar, '预览', lambda: self._start(False))
        self.export = button(bar, '生成新文件', lambda: self._start(True))
        self.export.setProperty('primary', True)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.files.currentRowChanged.connect(self._update)
        self.refresh()

    def _set_dir(self, folder):
        self.folder = Path(folder)
        self.destination.setText('选择输出目录  ·  ' + (self.folder.name or str(self.folder))[:22])
        self.destination.setToolTip(str(self.folder))

    def _choose_dir(self):
        folder = QFileDialog.getExistingDirectory(self, '选择输出目录', str(self.folder.parent))
        if folder:
            self._set_dir(folder)

    def _open_dir(self):
        if not self.folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder))):
            self.status.setText('目录尚未创建或无法打开：' + str(self.folder))

    def _paths(self):
        return [self.files.item(i).data(Qt.UserRole) for i in range(self.files.count())]

    def _set_files(self, paths):
        self.files.clear()
        for path in dict.fromkeys(Path(p) for p in paths if p):
            self.files.addItem(path.name)
            item = self.files.item(self.files.count()-1)
            item.setData(Qt.UserRole, str(path))
            item.setToolTip(str(path))
        if self.files.count():
            self.files.setCurrentRow(0)
        self._update()

    def refresh(self, force=False):
        selection = tuple(self.host.selected_paths or [self.host.s.get('asset', '')])
        if not self.job and (force or selection != self._selection):
            self._selection = selection
            self._set_files(selection)

    def showEvent(self, event):
        self.refresh()
        super().showEvent(event)

    def _add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, '选择照片或 RAW')
        if paths:
            self._set_files(self._paths() + paths)

    def _remove(self):
        row = self.files.currentRow()
        if row >= 0:
            self.files.takeItem(row)
            self._update()

    def _mode_changed(self):
        mode = self.mode.currentData()
        self.strength[0].setValue(_default_strength(mode))
        self.edge.setCurrentIndex(self.edge.findData(0 if mode == 'bayer' else 2560))
        self._update()

    def _update(self):
        mode = self.mode.currentData()
        _, low, high, note = MODES[mode]
        self.hint.setText(note)
        n = self.files.count()
        condition = '仅处理高亮一张' if high == 1 else f'全部参与，需 {low}–{high} 张，可拖动排序'
        self.count.setText(f'02   输入  ·  {n} 张  /  {condition}')
        for widget in self.strength:
            widget.setEnabled(mode in ('clean', 'x2', 'bayer', 'bokeh', 'map', 'polar'))
        for widget in self.focus:
            widget.setEnabled(mode in ('bokeh', 'map'))
        self.opencl.setEnabled(mode in HASHES)
        self.align.setEnabled(mode in STACKS)
        ok = self.files.currentRow() >= 0 if high == 1 else low <= n <= high
        for button in (self.preview, self.export):
            button.setEnabled(ok and self.job is None)

    def _start(self, save):
        if self.job is not None:
            return
        paths = self._paths()
        mode = self.mode.currentData()
        if mode in HASHES:
            paths = paths[self.files.currentRow():self.files.currentRow()+1]
        edge = self.edge.currentData() if save else min(self.edge.currentData() or 1200, 1200)
        settings = dict(edge=edge, opencl=self.opencl.isChecked(), align=self.align.isChecked(), strength=self.strength[0].value(),
                        focus=self.focus[0].value())
        self.job = _Job(paths, mode, settings, self.folder if save else None)
        self.job.progress.connect(self._progress)
        self.job.finished.connect(self._finished)
        self.controls.setEnabled(False)
        self.cancel.setEnabled(True)
        self._update()
        self._progress(0, '准备处理…')
        self.job.start()

    def _progress(self, pct, message):
        self.progress.setValue(pct)
        self.status.setText(message)

    def _cancel(self):
        if self.job:
            self.job.requestInterruption()
            self.cancel.setEnabled(False)
            self.status.setText('正在等待当前计算步骤结束…')

    def _finished(self):
        job = self.job
        if job is None:
            return
        self.job = None
        self.controls.setEnabled(True)
        self.cancel.setEnabled(False)
        self._update()
        if job.error:
            self._progress(0, job.error)
        else:
            self._pixmap = QPixmap.fromImage(job.preview)
            self._redraw()
            self.caption.setText(f'{MODES[job.mode][0]}   /   {job.dimensions}')
            self._progress(100, '已生成：' + str(job.output) if job.output else
                           '预览输入长边上限 1200 px，未写入文件。实际输出效果可能随分辨率改变。')
        job.deleteLater()

    def _redraw(self):
        if self._pixmap:
            self.canvas.setPixmap(self._pixmap.scaled(self.canvas.size(), Qt.KeepAspectRatio,
                                                     Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._redraw()

    def reject(self):
        self._cancel()
        super().reject()

    def shutdown(self):
        if self.job:
            self.job.requestInterruption()
            self.job.wait()
            self.job.deleteLater()
            self.job = None
        self._pixmap = None
        self.canvas.clear()
