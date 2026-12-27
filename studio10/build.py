import sys
from pathlib import Path
from PyInstaller.__main__ import run

src = Path(__file__).resolve().parent
base = src.parent
if len(sys.argv)!=2 or sys.argv[1] not in ('Studio','BigScreen'):
    raise SystemExit('python build.py Studio | python build.py BigScreen')
product=sys.argv[1]
stage=product=='BigScreen'
work=base/'build-101'/product
args = ['--onefile','--windowed','--name',f'Prism-10.0.1-{product}-x64','--icon',str(src/'Prism.ico'),
        '--workpath',str(work/'work'),'--specpath',str(work),
        '--distpath',str(base/'Release101'),'--log-level','WARN']
args.extend(['--collect-all','rawpy','--hidden-import','PIL.ImageCms'])
assets = ['RAW-LICENSE.txt','LICENSE.LibRaw','Chip.qml','Rail.qml','Welcome.qml','BigScreen.qml' if stage else 'Main.qml','Prism.ico','LICENSE']
assets.extend(f.name for f in src.glob('Stage*.qml' if stage else 'Develop*.qml'))
if stage:
    args.extend(['--exclude-module','portrait','--exclude-module','cv2'])
    assets.append('LabPalette.qml')
else:
    args.extend(['--add-data',str((src/'models').resolve(strict=True))+';models'])
    assets.extend(f.name for f in src.glob('Lab*.qml'))
    assert all((src/'boxes'/f'{i}.png').is_file() for i in range(1,25))
    args.extend(['--add-data', str(src/'boxes')+';boxes'])
assets.extend(f.name for f in src.glob('Motion*.qml'))
for name in assets:
    args.extend(['--add-data',str((src/name).resolve(strict=True))+';.'])
for mod in ['main','media','library','tone','extras','grade','floatpipe','rawengine']:
    assert (src/(mod+'.py')).is_file()
run(args+[str((src/('stage_entry.py' if stage else 'main.py')).resolve(strict=True))])
