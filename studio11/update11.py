"""Manual GitHub Release downloads. Validate length and SHA-256, never launch assets."""
import re,hashlib,urllib.request,uuid
from pathlib import Path

BASE='https://github.com/11ly322/Prism/releases/download/'


def options(items,tag):
    if not re.fullmatch(r'v\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?',tag):return []
    assets=next((r.get('assets',[]) for r in items if r.get('tag_name')==tag and not r.get('draft')),[])
    out=[]
    for asset in assets:
        name=asset.get('name','');url=asset.get('browser_download_url');size=asset.get('size',0);digest=asset.get('digest') or ''
        if (asset.get('state')=='uploaded' and name in [f'Prism-{tag[1:]}-{kind}-x64.exe' for kind in ('Setup','Studio','BigScreen')]
            and url==BASE+tag+'/'+name and type(size) is int and 0<size<=2_000_000_000 and re.fullmatch('sha256:[0-9a-f]{64}',digest)):
            out.append((name,size,digest[7:],url))
    return sorted(out,key=lambda a:('Setup-' not in a[0],a[0]))


def stable_fallback():
    request=urllib.request.Request('https://github.com/11ly322/Prism/releases/latest/download/SHA256SUMS.txt',headers={'User-Agent':'Prism-Desktop/11'})
    with urllib.request.urlopen(request,timeout=15) as response:text=response.read(16384).decode('utf8')
    assets=[];version=None
    for line in text.splitlines():
        match=re.fullmatch(r'([0-9a-f]{64})\s+(Prism-(\d+\.\d+\.\d+)-(?:Studio|Setup|BigScreen)-x64\.exe)',line)
        if not match:continue
        digest,name,v=match.groups()
        if version and version!=v:raise ValueError('发布清单存在多个版本')
        version=v;assets.append((name,0,digest,BASE+'v'+version+'/'+name))
    if not assets:raise ValueError('找不到可校验的稳定版')
    return (tuple(map(int,version.split('.'))),True,'v'+version,'GitHub API 暂不可用。以下为官方稳定版校验清单，不含预发布。'),assets


def fetch(asset,folder,progress,cancel):
    name,size,expected,url=asset
    if not re.fullmatch(r'Prism-[a-zA-Z0-9.-]+-x64\.exe',name) or not url.startswith(BASE):raise ValueError('无效下载地址')
    target=Path(folder)/name
    if target.exists():raise FileExistsError('同名文件已存在，请选择其他目录')
    tmp=target.with_name(uuid.uuid4().hex+'.part');h=hashlib.sha256();count=0
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Prism-Desktop/11'}),timeout=20) as response,tmp.open('xb') as out:
            if not size:size=int(response.headers.get('Content-Length','0'))
            if not 0<size<=2_000_000_000:raise ValueError('下载大小无效')
            while not cancel.is_set():
                block=response.read(1024*1024)
                if not block:break
                count+=len(block)
                if count>size:raise ValueError('下载长度异常')
                h.update(block);out.write(block);progress(int(100*count/size))
        if cancel.is_set():raise InterruptedError('已取消下载')
        if count!=size or h.hexdigest()!=expected:raise ValueError('长度或 SHA-256 不匹配，已丢弃下载')
        if target.exists():raise FileExistsError('同名文件已存在')
        tmp.rename(target);return target
    finally:tmp.unlink(missing_ok=True)
