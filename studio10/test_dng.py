"""Synthetic single-IFD Bayer DNG for RAW decoding tests."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import tifffile


HEIGHT, WIDTH = 320, 512


def make_dng(path):
    """Write an uncompressed RGGB gradient with no thumbnail or preview."""
    y, x = np.ogrid[:HEIGHT, :WIDTH]
    x = x / (WIDTH - 1)
    y = y / (HEIGHT - 1)
    samples = np.empty((HEIGHT, WIDTH), dtype=np.uint16)
    samples[::2, ::2] = 4096 + 48000 * x[:, ::2]
    samples[::2, 1::2] = 4096 + 48000 * y[::2]
    samples[1::2, ::2] = 4096 + 48000 * y[1::2]
    samples[1::2, 1::2] = 4096 + 48000 * (1 - x[:, 1::2])

    # XYZ D65 to linear sRGB, stored as signed rationals (ColorMatrix1).
    matrix = (32405, -15371, -4985, -9693, 18760, 415, 556, -2040, 10572)
    tags = [
        (50706, 'B', 4, (1, 4, 0, 0), False),  # DNGVersion
        (50707, 'B', 4, (1, 1, 0, 0), False),  # DNGBackwardVersion
        (50708, 's', 0, 'Prism Synthetic RGGB', False),
        (33421, 'H', 2, (2, 2), False),  # CFARepeatPatternDim
        (33422, 'B', 4, (0, 1, 1, 2), False),  # CFAPattern
        (50717, 'I', 1, 65535, False),  # WhiteLevel
        (50721, '2i', 9, tuple(v for n in matrix for v in (n, 10000)), False),
        (50728, '2I', 3, (1, 1, 1, 1, 1, 1), False),  # AsShotNeutral
        (50778, 'H', 1, 21, False),  # CalibrationIlluminant1: D65
    ]
    tifffile.imwrite(path, samples, photometric=32803, metadata=None, extratags=tags)


class TestDng(unittest.TestCase):
    def test_linear_decode(self):
        import rawpy

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'gradient.dng'
            make_dng(path)
            with tifffile.TiffFile(path) as tif:
                self.assertEqual(len(tif.pages), 1)
                page = tif.pages[0]
                self.assertFalse(page.subifds)
                self.assertEqual(page.photometric, 32803)
                self.assertEqual(page.bitspersample, 16)
            with rawpy.imread(str(path)) as raw:
                with self.assertRaises(rawpy.LibRawNoThumbnailError):
                    raw.extract_thumb()
                rgb = raw.postprocess(output_bps=16, gamma=(1, 1),
                                      use_camera_wb=True, no_auto_bright=True)

        self.assertEqual(rgb.shape, (HEIGHT, WIDTH, 3))
        self.assertEqual(rgb.dtype, np.uint16)
        for channel in range(3):
            with self.subTest(channel=channel):
                self.assertGreater(np.unique(rgb[:, :, channel]).size, 256)


if __name__ == '__main__':
    unittest.main()
