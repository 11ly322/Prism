"""User-scoped export preferences and thread-independent encoding snapshots."""
from dataclasses import dataclass
from pathlib import Path
import re

from PySide6.QtCore import QObject, QSettings, QStandardPaths, Slot
from PySide6.QtWidgets import QFileDialog


@dataclass(frozen=True, slots=True)
class ExportOptions:
    quality: int = 95
    compression: int = 6
    longEdge: int = 0


_PREFIX = 'export/v1/'
_DEFAULTS = dict(quality=95, compression=6, longEdge=0, format='auto',
                 location='last', suffix='-Prism', folder='', last='')
_FILTERS = {'jpeg': 'JPEG (*.jpg *.jpeg)', 'png': 'PNG (*.png)',
            'tiff': 'TIFF 16-bit sRGB (*.tif *.tiff)'}


def _checked(key, value):
    if key in ('quality', 'compression', 'longEdge'):
        n = int(value)
        if key == 'quality' and 1 <= n <= 100: return n
        if key == 'compression' and 0 <= n <= 9: return n
        if key == 'longEdge' and (n == 0 or 64 <= n <= 65535): return n
    elif isinstance(value, str):
        if key == 'location' and value in ('last', 'source', 'folder'): return value
        if key == 'format' and value in ('auto', *_FILTERS): return value
        if key in ('last', 'folder') and (not value or Path(value).is_absolute()): return value
        if key == 'suffix' and len(value) <= 32 and not re.search(r'[\\/:*?"<>|\x00-\x1f]|[. ]$', value):
            return value
    raise ValueError(key)


class ExportSettings(QObject):
    def initSettings(self):
        prefs = dict(stage=bool(self.stage))
        for key, default in _DEFAULTS.items():
            try:
                prefs[key] = _checked(key, self.config.value(_PREFIX + key, default))
            except (ValueError, TypeError, OverflowError):
                prefs[key] = default
        if self.stage and prefs['format'] == 'tiff': prefs['format'] = 'auto'
        self.s['exportPrefs'] = prefs

    def exportOptions(self):
        p = self.s['exportPrefs']
        return ExportOptions(p['quality'], p['compression'], p['longEdge'])

    def exportPath(self, src, stem, raw=False):
        p = self.s['exportPrefs']
        folder = p.get(p['location'], '')
        if folder and Path(folder).is_dir():
            parent = Path(folder)
        elif src:
            parent = Path(src).absolute().parent
        else:
            pictures = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
            parent = Path(pictures) if pictures and Path(pictures).is_dir() else Path.home()
        return str(parent / (Path(stem).name + p['suffix']))

    def exportFilters(self, raw=False):
        choices = ['tiff', 'png', 'jpeg'] if raw and not self.stage else ['png', 'jpeg']
        key = self.s['exportPrefs']['format']
        if key in choices:
            choices.remove(key)
            choices.insert(0, key)
        return ';;'.join(_FILTERS[k] for k in choices)

    def _storeExport(self, **changes):
        prefs = self.s['exportPrefs']
        for k, v in changes.items():
            if prefs[k] != v:
                self.config.setValue(_PREFIX + k, v)
                prefs[k] = v
        self.config.sync()
        if self.config.status() != QSettings.NoError:
            self.notice.emit('设置未写入磁盘，本次会话仍然有效')
        self.sync()

    def rememberExport(self, path):
        path = Path(path).absolute()
        fmt = {'.jpg':'jpeg', '.jpeg':'jpeg', '.png':'png', '.tif':'tiff', '.tiff':'tiff'}.get(path.suffix.lower())
        if fmt:
            self._storeExport(last=str(path.parent), format=fmt)

    @Slot(str, str, result=bool)
    def setExportPreference(self, key, value):
        if key not in _DEFAULTS or key in ('folder', 'last'): return False
        if self.stage and key == 'format' and value == 'tiff': return False
        try:
            checked = _checked(key, value)
        except (TypeError, ValueError, OverflowError):
            return False
        self._storeExport(**{key: checked})
        return True

    @Slot()
    def chooseExportFolder(self):
        p = self.s['exportPrefs']
        folder = QFileDialog.getExistingDirectory(None, '选择默认导出位置', p['folder'] or p['last'])
        if folder:
            self._storeExport(folder=str(Path(folder).absolute()), location='folder')

    @Slot()
    def resetExportSettings(self):
        self._storeExport(**_DEFAULTS)
