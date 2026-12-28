"""Single-folder paths for Prism 10.1 Studio / BigScreen.

Installed (frozen) layout::

    <root>/Studio/Prism-10.1.0-Studio-x64.exe
    <root>/BigScreen/Prism-10.1.0-BigScreen-x64.exe
    <root>/Data/Studio/...       recipes-v7.sqlite, settings.ini
    <root>/Data/BigScreen/...    settings.ini
    <root>/Data/Temp/
    <root>/Data/Cache/

In a source checkout the directory holding this module is the root.  The
development root can be redirected with ``PRISM_DATA_ROOT``.  Frozen builds
always use the installation root (the folder above ``Studio``/``BigScreen``),
so no application-owned data is read from or written to ``%APPDATA%`` or the
registry.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

VERSION = '11.0.0'
PRODUCTS = ('Studio', 'BigScreen')
ENV_ROOT = 'PRISM_DATA_ROOT'
RECENT_KEY = 'recent/v1'
RECENT_LIMIT = 8


def frozen() -> bool:
    """True inside a PyInstaller build."""
    return bool(getattr(sys, 'frozen', False))


def code_dir() -> Path:
    """Directory holding bundled QML and resources."""
    return Path(__file__).resolve().parent


def freeze_dir() -> Path:
    """Directory PyInstaller unpacked read-only resources into (or code dir)."""
    base = getattr(sys, '_MEIPASS', None)
    return Path(base) if base else code_dir()


def root() -> Path:
    """Installation root (frozen) or source/data root (development)."""
    if frozen():
        folder = Path(sys.executable).resolve().parent
        if folder.name in PRODUCTS:
            return folder.parent
        # Tolerate an exe placed directly in the installation root.
        if (folder.parent / 'Data').is_dir():
            return folder.parent
        return folder
    override = os.environ.get(ENV_ROOT)
    if override:
        candidate = Path(os.path.expandvars(os.path.expanduser(override)))
        if not candidate.is_absolute():
            candidate = code_dir() / candidate
        return candidate.resolve()
    return code_dir()


def product(name: str) -> str:
    if name not in PRODUCTS:
        raise ValueError('unknown Prism product: %r' % (name,))
    return name


def data_root() -> Path:
    return root() / 'Data'


def data_dir(name: str) -> Path:
    return data_root() / product(name)


def temp_dir() -> Path:
    return data_root() / 'Temp'


def cache_dir() -> Path:
    return data_root() / 'Cache'


def qml_cache_dir() -> Path:
    return cache_dir() / 'qml'


def settings_path(name: str) -> Path:
    return data_dir(name) / 'settings.ini'


def library_path(name: str) -> Path:
    return data_dir(name) / 'recipes-v7.sqlite'


def describe(name: str = 'Studio') -> dict:
    """JSON-friendly snapshot used by diagnostics and the self-check flag."""
    name = product(name)
    return {
        'version': VERSION,
        'frozen': frozen(),
        'root': str(root()),
        'dataRoot': str(data_root()),
        'dataDir': str(data_dir(name)),
        'studioData': str(data_dir('Studio')),
        'bigScreenData': str(data_dir('BigScreen')),
        'temp': str(temp_dir()),
        'cache': str(cache_dir()),
        'qmlCache': str(qml_cache_dir()),
        'settings': str(settings_path(name)),
    }


def prepare(name: str | None = None) -> dict:
    """Create the in-root data folders and redirect temp/cache environment.

    Call as early as possible (before Qt/Pillow/tempfile use).  Only the
    current process environment is changed; no Windows registry, AppData or
    system-wide setting is touched.  ``tempfile.tempdir`` is pinned so
    ``TemporaryFile``/Pillow and Qt's QML disk cache never fall back to the
    system drive.
    """
    name = product(name) if name else 'Studio'
    paths = (
        data_root(),
        data_dir('Studio'),
        data_dir('BigScreen'),
        temp_dir(),
        cache_dir(),
        qml_cache_dir(),
    )
    for folder in paths:
        folder.mkdir(parents=True, exist_ok=True)
    temp = temp_dir()
    cache = cache_dir()
    env = {
        'TMP': str(temp),
        'TEMP': str(temp),
        'TMPDIR': str(temp),
        'QML_DISK_CACHE_PATH': str(qml_cache_dir()),
        'XDG_CACHE_HOME': str(cache),
    }
    for key, value in env.items():
        os.environ[key] = value
    tempfile.tempdir = str(temp)
    info = describe(name)
    info['env'] = env
    info['tempfileDir'] = tempfile.gettempdir()
    return info
