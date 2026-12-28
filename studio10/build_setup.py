"""Windows x64: build both apps first. --test exercises an isolated copy of Setup."""
from pathlib import Path
import hashlib,sys,subprocess,os,json
from main import EXT
root=Path(__file__).resolve().parent
src=root/'installer';dist=root.parent/'Release101';work=root.parent/'build-101'/'Setup'
csc=Path(os.environ['WINDIR'])/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
assert csc.is_file() and (root/'Prism.ico').is_file()
work.mkdir(parents=True,exist_ok=True)
resources={f'Prism10-{p}.exe':(dist/f'Prism-10.0.1-{p}-x64.exe').resolve(strict=True) for p in ('Studio','BigScreen')}

def build(output,defines,files,bundle):
    desc=work/(output.stem+'.cs')
    hashes={key:hashlib.sha256(file.read_bytes()).hexdigest() for key,file in bundle.items()}
    desc.write_text('using System.Collections.Generic; static class Payload { public static readonly string[] Extensions={'+','.join(json.dumps('.'+x) for x in sorted(set(EXT)))+'}; public static readonly Dictionary<string,string> Hashes=new Dictionary<string,string>{'+','.join('{"'+k+'","'+v+'"}' for k,v in hashes.items())+'}; }','utf8')
    args=[str(csc),'/nologo','/optimize+','/codepage:65001','/platform:x64','/target:'+('exe' if defines=='TEST' else 'winexe'),'/win32icon:'+str(root/'Prism.ico'),'/out:'+str(output),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:Microsoft.CSharp.dll']
    if defines:args+=['/define:'+defines]
    args+=['/resource:'+str(p)+','+n for n,p in bundle.items()]
    subprocess.run(args+[str(desc)]+[str(src/f) for f in ['Engine.cs']+files],check=True)
    print(output.name,output.stat().st_size,flush=True)

un=work/'Uninstall-Prism10.exe';build(un,'UNINSTALL',['Program.cs'],{})
resources[un.name]=un
if '--test' in sys.argv:
    test=work/'CheckInstall.exe';build(test,'TEST',['Check.cs'],resources);subprocess.run([str(test)],check=True)
else:
    build(dist/'Prism-10.0.1-Setup-x64.exe','',['Program.cs','Wizard.cs'],resources)
