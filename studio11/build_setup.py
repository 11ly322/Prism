"""Prism 11.0.0 single-folder Setup and Portable ZIP.

Build both apps first:
  python build.py Studio
  python build.py BigScreen
  python build_setup.py
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parent
base = root.parent
src = root / 'installer'
dist = base / 'Release11UI'
work = base / 'build-ui' / 'Setup'
work.mkdir(parents=True, exist_ok=True)
csc = Path(os.environ['WINDIR']) / 'Microsoft.NET' / 'Framework64' / 'v4.0.30319' / 'csc.exe'
assert csc.is_file() and (root / 'Prism.ico').is_file()
apps = {p: dist / f'Prism-11.0.0-{p}-x64' for p in ('Studio', 'BigScreen')}
for p, folder in apps.items():
    assert (folder / f'Prism-11.0.0-{p}-x64.exe').is_file(), folder

payloads = {}
for p, folder in apps.items():
    zpath = work / f'Prism{p}.zip'
    files = [f for f in folder.rglob('*') if f.is_file()]
    newest = max(f.stat().st_mtime for f in files)
    if not zpath.exists() or zpath.stat().st_mtime < newest:
        with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for f in sorted(files):
                z.write(f, f.relative_to(folder).as_posix())
    payloads[f'Prism{p}.zip'] = zpath
    print(zpath.name, zpath.stat().st_size, flush=True)


def compile_exe(output, defines, files, resources):
    args = [str(csc), '/nologo', '/optimize+', '/codepage:65001', '/platform:x64',
            '/target:winexe', '/win32icon:' + str(root / 'Prism.ico'), '/out:' + str(output),
            '/r:System.dll', '/r:System.Core.dll', '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll',
            '/r:Microsoft.CSharp.dll', '/r:System.IO.Compression.dll',
            '/r:System.IO.Compression.FileSystem.dll']
    if defines:
        args.append('/define:' + defines)
    for name, path in resources.items():
        args.append('/resource:' + str(path) + ',' + name)
    args += [str(src / f) for f in ['Engine.cs'] + files]
    subprocess.run(args, check=True)
    print(output.name, output.stat().st_size, flush=True)


uninstaller = work / 'Uninstall-Prism11.exe'
compile_exe(uninstaller, 'UNINSTALL', ['Program.cs'], {})
setup = dist / 'Prism-11.0.0-Setup-x64.exe'
payloads['PrismUninstaller.exe'] = uninstaller
compile_exe(setup, '', ['Program.cs', 'Wizard.cs'], payloads)

# Portable archive: same single-root layout as an installed copy, without Setup.
portable = dist / 'Prism-11.0.0-Portable-x64.zip'
launcher_studio = '@echo off\r\nstart "" "%~dp0Studio\\Prism-11.0.0-Studio-x64.exe"\r\n'
launcher_stage = '@echo off\r\nstart "" "%~dp0BigScreen\\Prism-11.0.0-BigScreen-x64.exe"\r\n'
marker = ('Prism 11.0.0\r\n安装根目录包含 Studio、BigScreen、Data、Licenses 和卸载器。\r\n'
          '所有设置、编辑记录、缓存和临时文件都在 Data 下，不写注册表或 AppData。\r\n')
with zipfile.ZipFile(portable, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for p, folder in apps.items():
        for f in sorted(folder.rglob('*')):
            if f.is_file():
                z.write(f, ('Prism11/' + p + '/' + f.relative_to(folder).as_posix()))
    z.writestr('Prism11/Data/Studio/.keep', '')
    z.writestr('Prism11/Data/BigScreen/.keep', '')
    z.writestr('Prism11/Data/Temp/.keep', '')
    z.writestr('Prism11/Data/Cache/.keep', '')
    z.writestr('Prism11/Licenses/README.txt', 'Fonts: Noto Sans SC / IBM Plex (SIL OFL). Icons: Lucide (ISC). App: MIT.\r\n')
    z.writestr('Prism11/INSTALL.txt', marker.encode('utf-8'))
    z.write(uninstaller, 'Prism11/Uninstall-Prism11.exe')
    z.writestr('Prism11/Start Prism Studio.cmd', launcher_studio)
    z.writestr('Prism11/Start Prism BigScreen.cmd', launcher_stage)
print(portable.name, portable.stat().st_size, flush=True)
