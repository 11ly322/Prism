import tempfile, unittest
from pathlib import Path
import numpy as np
import tifffile
from rawengine import RawDocument,is_prism_tiff,thumbnail
from library import DEFAULT,identity
from main import export_snapshot
from test_dng import make_dng

class TestPrint(unittest.TestCase):
    def test_tiff(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'RAW测试.dng';make_dng(p)
            self.assertLessEqual(max(thumbnail(p).size),360)
            t=p.with_suffix('.tif'); export_snapshot(str(p),0,DEFAULT,str(t),identity(p))
            self.assertTrue(is_prism_tiff(t))
            doc=RawDocument(t)
            try:
                pixels=doc.render(DEFAULT,None)
                np.testing.assert_array_equal(pixels,tifffile.imread(t))
                self.assertGreater(np.unique(pixels).size,256)
                changed=doc.render((-.5,)+DEFAULT[1:],None)
                self.assertLess(changed.mean(),pixels.mean())
            finally:doc.close()
