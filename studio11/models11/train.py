"""Regenerate Prism PatchNet weights. Requires only numpy and OpenCV.

Training is offline and optional. No image files, network, third-party model
or pretrained features are used. Output must not exist. Run from an empty
folder, with the same numpy/OpenCV builds for the closest reproduction.
"""
from pathlib import Path
import sys
import cv2 as cv
import numpy as np


def varint(value):
    data = bytearray()
    while value >= 128:
        data.append((value & 127) | 128)
        value >>= 7
    return bytes(data) + bytes([value])


def field(number, value):
    if isinstance(value, int):
        return varint(number * 8) + varint(value)
    if isinstance(value, str):
        value = value.encode('ascii')
    return varint(number * 8 + 2) + varint(len(value)) + value


def export(weights):
    """Minimal protobuf encoder for this ONNX graph only (IR 7 / opset 12)."""
    def io(name, channels):
        shape = b''.join(field(1, field(1 if type(n) is int else 2, n))
                         for n in ['batch', channels, 'h', 'w'])
        return field(1, name) + field(2, field(1, field(1, 1) + field(2, shape)))

    def tensor(name, array):
        return field(5, b''.join(field(1, d) for d in array.shape) + field(2, 1) +
                     field(8, name) + field(9, array.astype('<f4').tobytes()))

    def ints(name, values):
        return field(5, field(1, name) + b''.join(field(8, n) for n in values) + field(20, 7))

    graph = field(2, 'PrismPatchNet') + field(11, io('image', 1))
    source = 'image'
    for j in range(3):
        w, b = weights[2*j:2*j+2]
        k = 7 if j == 0 else 1
        dest, wn, bn = f'conv{j}', f'w{j}', f'b{j}'
        graph += tensor(wn, w.T.reshape(len(b), -1, k, k)) + tensor(bn, b)
        graph += field(1, field(1, source) + field(1, wn) + field(1, bn) +
                       field(2, dest) + field(4, 'Conv') + ints('kernel_shape', [k, k]) +
                       ints('pads', [k//2]*4))
        source = dest
        if j < 2:
            source = f'relu{j}'
            graph += field(1, field(1, dest) + field(2, source) + field(4, 'Relu'))
    graph += field(12, io(source, len(weights[-1])))
    return field(1, 7) + field(2, 'Prism') + field(7, graph) + field(8, field(2, 12))


def sample(rng, n, superres):
    def rand(a, b):
        return rng.uniform(a, b, (n, 1, 1)).astype('f')
    size = 14 if superres == 'x2' else 7
    y, x = (np.ogrid[:size, :size][i].astype('f') - (size-1)/2 for i in range(2))
    theta = rand(0, np.pi * 2)
    u = np.cos(theta)*x + np.sin(theta)*y
    v = np.cos(theta)*y - np.sin(theta)*x
    im = rand(.05, .95) + u*rand(-.045, .045) + v*rand(-.045, .045)
    # Vary edge contrast, width, direction, curvature and location. Include flat,
    # curved, corner and textured regions, plus stochastic fine detail.
    edge = (u + rand(-2, 2) + rand(-.1, .1)*v*v) / rand(.24, 1.85)
    edge = np.minimum(edge, np.where(rand(0, 1)<.35, v+rand(-3, 3), 5))
    im += np.clip(edge, -.5, .5)*rand(-.88, .88)*(rand(0, 1)<.8)
    im += rand(-.22, .22)*np.cos(v*rand(.15, 1.6)+rand(0, 6.29))*(rand(0, 1)<.5)
    im += rand(0, .025)*rng.standard_normal(im.shape, dtype='f')
    np.clip(im, 0, 1, out=im)
    if superres == 'bayer':
        # One Bayer phase at half spatial resolution, before demosaic / WB.
        # Poisson photon counts plus Gaussian read noise; vary scene exposure.
        im = im ** 2.2 * rand(.045, 1.)
        full_well = np.exp(rand(4.8, 8.6))
        signal = rng.poisson(im*full_well).astype('f')/full_well
        read = np.exp(rand(-7., -4.6))*rng.standard_normal(im.shape, dtype='f')
        # Square-root variance stabilization makes shot noise closer to uniform.
        inp = np.sqrt(np.clip(signal+read, 0, 1)+.0025)
        target = np.sqrt(im[:, 3, 3, None]+.0025)
    elif superres == 'x2':
        target = im[:, 6:8, 6:8].reshape(n, 4)
        inp = im.reshape(n, 7, 2, 7, 2).mean(axis=(2, 4))
    else:
        target = im[:, 3, 3, None]
        inp = np.clip(im + rand(.006, .10)*rng.standard_normal(im.shape, dtype='f'), 0, 1)
    return inp.reshape(n, 49), target - inp[:, 3, 3, None]


def train(sr, steps=9000):
    rng = np.random.default_rng(13241 + ('clean', 'x2', 'bayer').index(sr))
    params = []
    for a, b in ((49, 48), (48, 32), (32, 4 if sr == 'x2' else 1)):
        params.extend([rng.standard_normal((a, b), dtype='f') * (1/a)**.5, np.zeros(b, 'f')])
    params[0] -= params[0].mean(axis=0)
    m, v = ([np.zeros_like(x) for x in params] for _ in range(2))
    w1, b1, w2, b2, w3, b3 = params
    for step in range(steps):
        x, y = sample(rng, 384, sr)
        x -= x.mean(axis=1, keepdims=True)
        a = np.maximum(0, cv.gemm(x, w1, 1, None, 0)+b1)
        b = np.maximum(0, cv.gemm(a, w2, 1, None, 0)+b2)
        residual = (b @ w3 + b3) - y
        if step % 1500 == 0:
            print(step, 'MSE relative to input', (residual**2).mean() / (y**2).mean(), flush=True)
        d3 = residual/len(x)
        d2 = (d3 @ w3.T)*(b > 0)
        d1 = cv.gemm(d2, w2, 1, None, 0, flags=cv.GEMM_2_T)*(a > 0)
        rate = .0025 * min(1., .05+2.5*(1-step/steps))
        for i, (inp, d) in enumerate(((x, d1), (a, d2), (b, d3))):
            dw = cv.gemm(inp, d, 1, None, 0, flags=cv.GEMM_1_T)
            for j, g in enumerate((dw, d.sum(axis=0)), 2*i):
                m[j] = .9*m[j]+.1*g
                v[j] = .999*v[j]+.001*g*g
                params[j] -= rate*m[j]/(np.sqrt(v[j])+1e-8)
        # A zero DC response gives exact shift equivariance to uniform light.
        w1 -= w1.mean(axis=0)
    return params


def generate(sr, steps):
    params = train(sr, steps)
    content = export(params)
    net = cv.dnn.readNetFromONNX(np.frombuffer(content, dtype='u1'))
    x, target = sample(np.random.default_rng(741), 256, sr)
    net.setInput(x.reshape(-1, 1, 7, 7))
    pred = net.forward()[:, :, 3, 3]
    expected = x
    for i in range(0, 6, 2):
        expected = expected @ params[i] + params[i+1]
        if i < 4:
            expected = np.maximum(0, expected)
    np.testing.assert_allclose(pred, expected, atol=1e-5)
    ratio = ((target-pred)**2).mean() / (target**2).mean()
    print('Validated OpenCV DNN; holdout MSE relative to input', ratio, flush=True)
    if steps >= 9000:
        assert ratio < .65
        with Path(f'patchnet-{sr}.onnx').open('xb') as f:
            f.write(content)


if __name__ == '__main__':
    generate(sys.argv[1], int(sys.argv[2]) if len(sys.argv)>2 else 9000)
