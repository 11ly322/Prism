"""Board snapshots use the same normalized vector paths as photo annotations."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image
from PySide6.QtCore import QObject, Slot
from PySide6.QtWidgets import QFileDialog

from media import save
from settings import ExportSettings
from print_notes import paint


PAPER = {'white': '#fafaf8', 'black': '#132724'}


def render_board(board, text, width, height, destination, options=None):
    # Always export the full page (not the panned viewport) without the controls.
    if not (0 < width <= 65536 and 0 < height <= 65536):
        raise ValueError('无效的画板尺寸')
    scale = 3840 / max(width, height)
    size = max(1, round(width * scale)), max(1, round(height * scale))
    image = paint(Image.new('RGB', size, PAPER[board]), json.loads(text), width)
    with NamedTemporaryFile(dir=destination.parent, suffix=destination.suffix, delete=False) as f:
        tmp = Path(f.name)
    try:
        save(image, tmp, options)
        os.replace(tmp, destination)
    finally:
        tmp.unlink(missing_ok=True)


class BoardActions(ExportSettings):
    @Slot(str, int, str, int, int)
    def exportBoard(self, board, page, text, width, height):
        if not self.stage or self.s['exporting'] or board not in PAPER:
            return
        name = '白板' if board == 'white' else '黑板'
        try:
            path, kind = QFileDialog.getSaveFileName(None, '导出当前画板 · 长边最大 3840 px',
                self.exportPath(None, f'{name}-{page:02d}'), self.exportFilters())
            if not path:
                return
            out = Path(path)
            if not out.suffix:
                out = out.with_suffix('.jpg' if kind.startswith('JPEG') else '.png')
                if out.exists():
                    return self.notice.emit('同名文件已存在，请重新命名')
            if out.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
                return self.notice.emit('请选择 PNG 或 JPEG')
            if out.exists() and self.paths and out.samefile(self.paths[self.s['index']]):
                return self.notice.emit('不能覆盖当前原片')
            self.s['exporting'] = True
            self.sync()
            job = self.outbox.submit(render_board, board, text, width, height, out, self.exportOptions())
            job.add_done_callback(lambda future: self.exported.emit(future, str(out)))
        except Exception as exc:
            self.s['exporting'] = False
            self.sync()
            self.notice.emit('画板导出失败：' + str(exc)[:90])
