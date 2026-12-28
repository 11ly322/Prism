"""Offline PP-HumanSeg person probabilities for Prism 11. See segment_models/MODEL.txt."""
from hashlib import sha256
from pathlib import Path
from threading import Lock

import cv2 as cv
import numpy as np


_MODEL = Path(__file__).resolve().with_name('segment_models') / 'human_segmentation_pphumanseg_2023mar.onnx'
_SHA256 = '552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24'
_lock = Lock()
_net = None


def _load():
    try:
        with _MODEL.open('rb') as stream:
            data = stream.read(6_163_938 + 1)
    except OSError as exc:
        raise RuntimeError('无法读取人物分割模型，请重新安装完整模型') from exc
    if sha256(data).hexdigest() != _SHA256:
        raise RuntimeError('人物分割模型校验失败，请重新安装完整模型')
    return cv.dnn.readNetFromONNX(np.frombuffer(data, dtype=np.uint8))


def mask(rgb: np.ndarray) -> np.ndarray:
    """Map H×W×3 uint8 RGB to H×W float32 person probabilities; background is 1 - mask.

    Supply the full frame, not a rendering strip. No detection threshold is applied.
    A missing, damaged or unusable model raises RuntimeError rather than a blank mask.
    """
    global _net
    if not isinstance(rgb, np.ndarray) or rgb.dtype != np.uint8:
        raise TypeError('需要 uint8 RGB 数组')
    if rgb.ndim != 3 or rgb.shape[2] != 3 or not rgb.size:
        raise ValueError('需要非空 H×W×3 RGB 图像')
    h, w = rgb.shape[:2]
    try:
        # Input is already RGB. Map [0, 255] to [-1, 1] after resizing.
        blob = cv.dnn.blobFromImage(rgb, 1 / 127.5, (192, 192), (127.5,) * 3, swapRB=False)
        # OpenCV Net has mutable inputs and workspace. Detach output before unlocking.
        with _lock:
            if _net is None:
                _net = _load()
            _net.setInput(blob)
            output = _net.forward().copy()
        # This graph includes Softmax; class 1 is the person, not a logit.
        if output.shape != (1, 2, 192, 192) or not np.isfinite(output).all():
            raise RuntimeError('人物分割模型输出异常')
        result = cv.resize(output[0, 1], (w, h), interpolation=cv.INTER_LINEAR)
        return np.clip(result, 0, 1, out=result)
    except cv.error as exc:
        raise RuntimeError('OpenCV 人物分割推理失败') from exc
