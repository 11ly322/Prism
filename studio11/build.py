"""Build Prism 11 as one-folder apps.
Usage: python build.py Studio|BigScreen
"""
import sys
from pathlib import Path
from PyInstaller.__main__ import run

src = Path(__file__).resolve().parent
base = src.parent
if len(sys.argv) != 2 or sys.argv[1] not in ('Studio', 'BigScreen'):
    raise SystemExit('python build.py Studio | python build.py BigScreen')
product = sys.argv[1]
stage = product == 'BigScreen'
name = f'Prism-11.0.0-{product}-x64'
work = base / 'build-11ui' / product
dist = base / 'Release11UI'
work.mkdir(parents=True, exist_ok=True)
dist.mkdir(parents=True, exist_ok=True)
args = ['--onedir', '--windowed', '--noconfirm', '--name', name, '--icon', str(src / 'Prism.ico'),
        '--workpath', str(work / 'work'), '--specpath', str(work), '--distpath', str(dist), '--log-level', 'WARN',
        '--hidden-import', 'PySide6.QtSvg']
args += ['--collect-all', 'rawpy', '--hidden-import', 'PIL.ImageCms']
assets = ['RAW-LICENSE.txt', 'LICENSE.LibRaw', 'Prism.ico', 'LICENSE']
assets += sorted(f.name for f in src.glob('*.qml'))
if stage:
    args += ['--exclude-module', 'portrait', '--exclude-module', 'cv2']
    for mod in ('develop11', 'local11', 'connect11', 'compute11', 'delivery11', 'negative11'):
        args += ['--exclude-module', mod]
else:
    args += ['--add-data', str((src / 'models').resolve(strict=True)) + ';models']
    for directory in ['models11', 'extensions11', 'segment_models']:
        for f in (src / directory).rglob('*'):
            if f.is_file() and '__pycache__' not in f.parts and f.suffix not in ('.py', '.pyc'):
                args += ['--add-data', str(f) + ';' + f.parent.relative_to(src).as_posix()]
    assert all((src / 'boxes' / f'{i}.png').is_file() for i in range(1, 25))
    args += ['--add-data', str(src / 'boxes') + ';boxes']
args += ['--add-data', str(src / 'icons') + ';icons']
args += ['--add-data', str(src / 'design') + ';design']
for name_ in sorted(set(assets)):
    path = (src / name_).resolve(strict=True)
    args += ['--add-data', f'{path};.']
for mod in ['main', 'media', 'library', 'tone', 'extras', 'grade', 'floatpipe', 'rawengine', 'portable']:
    assert (src / (mod + '.py')).is_file()
run(args + [str((src / ('stage_entry.py' if stage else 'main.py')).resolve(strict=True))])
print('Built', dist / name)
