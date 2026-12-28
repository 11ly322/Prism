"""Local, per-revision recipes. No edits are written into source photographs."""
import json
import os
import sqlite3
from pathlib import Path
from math import isfinite
from film import DEFAULT_FILM, FILM_NAMES
from grade import DEFAULT_GRADE, valid_grade

DEFAULT = (0., 0., 0., '', 100.) + (0.,) * 7
NAMES = ('曝光', '对比度', '饱和度', 'LUT', '混合强度', '色温', '色调', '高光', '阴影', '白场', '黑场', '自然饱和度')
PRESETS = (DEFAULT, (.18, 6, -4, '', 100, 23, 4, -22, 16, 6, -6, 14),
           (-.08, 12, -8, '', 100, -22, 3, -15, 8, 3, -12, 12),
           (0, 18, -100, '', 100, 0, 0, -14, 15, 6, -12, 0))


PRESETS = tuple(row + tuple(DEFAULT_GRADE) + tuple(DEFAULT_FILM) + (0.,0.,1.,1.,0) + (50,)*6 + ('{}',) for row in PRESETS)
DEFAULT = PRESETS[0]
NAMES += tuple('曲线 '+c for c in ('RGB','R','G','B') for _ in range(5))
NAMES += tuple(c+k for c in '红橙黄绿青蓝紫洋' for k in ('色相','饱和度','明度'))
NAMES += tuple(c+k for c in ('阴影','中间调','高光') for k in ('色相','着色','亮度'))


NAMES += ('底片','胶片强度','颗粒','光晕','柔光','柔光类型','相纸','画幅','迫冲','颗粒尺寸','彩色颗粒','相纸反差')


def valid_film(row):
    bounds=((0,len(FILM_NAMES)),(0,100),(0,100),(0,100),(0,100),(0,1),(0,3),(0,2),(-2,2),(0,100),(0,100),(-100,100))
    return (isinstance(row,(tuple,list)) and len(row)==len(bounds) and
            all(type(x) is int and lo<=x<=hi for x,(lo,hi) in zip(row,bounds)))


def upgrade(row):
    return tuple(row)+DEFAULT[len(row):] if len(row) in (12,65,72,77,82,88) else tuple(row)


def identity(path):
    stat = path.stat()
    return json.dumps([os.path.normcase(str(path.resolve())), stat.st_size, stat.st_mtime_ns], ensure_ascii=False)


PRO_NAMES={'develop':'专业显影','local':'局部与修复','negative':'负片与印放'}


def valid_pro(text):
    if not isinstance(text,str) or len(text)>4*1024*1024:return False
    if text=='{}':return True
    try:
        obj=json.loads(text)
        if not isinstance(obj,dict) or not all(k in PRO_NAMES and isinstance(v,dict) for k,v in obj.items()):return False
        json.dumps(obj,allow_nan=False)
        return True
    except (ValueError,TypeError,RecursionError):return False


def valid(values):
    if len(values) != len(DEFAULT) or not valid_grade(values[12:65]) or not valid_film(values[65:77]) or not isinstance(values[3], str):
        return False
    x,y,w,h,beauty=values[77:82]
    if not all(type(t) is int and 0<=t<=100 for t in values[82:88]):return False
    if not valid_pro(values[88]):return False
    if not all(type(n) in (float,int) and isfinite(n) and 0<=n<=1 for n in (x,y,w,h)):return False
    if not w or not h or x+w>1.0000001 or y+h>1.0000001:return False
    if type(beauty) is not int or not 0<=beauty<=100:return False
    for i, v in enumerate(values[:12]):
        if i == 3: continue
        if not isinstance(v, (int, float)) or not isfinite(v): return False
        lo, hi = {0:(-5,5), 4:(0,100)}.get(i,(-100,100))
        if not lo <= v <= hi: return False
    return True


def describe(before, after):
    if after == DEFAULT: return '原片'
    if after in PRESETS: return ('自然','暖阳','冷调','黑白')[PRESETS.index(after)]
    for i,(a,b) in enumerate(zip(before, after)):
        if a != b:
            if i==88:
                old,new=json.loads(a),json.loads(b)
                return ' · '.join(name for k,name in PRO_NAMES.items() if old.get(k)!=new.get(k)) or '专业工具'
            if i>=82:return ('细腻磨皮','瑕疵淡化','肤色均匀','眼下淡纹','柔光提亮','纹理保留')[i-82]+f'  {b}%'
            if i==81:return f'AI 美颜  {b}%'
            if i>=77:return f'裁切  {after[79]:.0%} × {after[80]:.0%}'
            if i==65:return FILM_NAMES[b-1] if b else '旁路胶片'
            return NAMES[i]+'  '+((Path(b).name or '移除') if i == 3 else f'{b:+.2f}')
    return '当前版本'


class Library:
    def __init__(self, folder, legacy=None):
        self.cache = {}
        self.db = None
        self.available = False
        if folder is None: return
        try:
            folder = Path(folder)
            folder.mkdir(parents=True, exist_ok=True)
            new = folder/'recipes-v7.sqlite'
            old = folder/'recipes-v6.sqlite'
            if not old.is_file() and legacy:old=Path(legacy)/'recipes-v6.sqlite'
            if not old.is_file():old=folder/'recipes-v5.sqlite'
            if not old.is_file():old=folder/'recipes-v4.sqlite'
            if not old.is_file():old=folder/'recipes-v3.sqlite'
            if not old.is_file():old=folder/'recipes-v2.sqlite'
            if not old.is_file(): old=folder/'recipes-v1.sqlite'
            migrate = not new.exists() and old.is_file()
            self.db = sqlite3.connect(new, timeout=.3)
            if migrate:
                prior = sqlite3.connect(old.resolve().as_uri()+'?mode=ro', uri=True, timeout=.3)
                try: prior.backup(self.db)
                finally: prior.close()
            self.db.execute('CREATE TABLE IF NOT EXISTS edits (asset TEXT PRIMARY KEY, recipe TEXT NOT NULL)')
            self.available = True
        except (OSError,sqlite3.Error):
            self.close()

    def read(self, key):
        blank = (DEFAULT, [], [], 0, self.available)
        if not key: return blank
        raw = self.cache.get(key)
        if raw is None and self.db:
            try:
                row = self.db.execute('SELECT recipe FROM edits WHERE asset=?',(key,)).fetchone()
                if row: raw = row[0]
            except sqlite3.Error: return (*blank[:4],False)
        if not raw: return blank
        try:
            values, undo, redo, stars = json.loads(raw)
            values,undo,redo = upgrade(values), list(map(upgrade,undo)), list(map(upgrade,redo))
            if not all(valid(v) for v in [values]+undo+redo) or stars not in range(6):
                raise ValueError('Invalid recipe')
            return tuple(values),list(map(tuple,undo)),list(map(tuple,redo)),stars,key not in self.cache
        except (TypeError,ValueError): return (*blank[:4],False)

    def write(self,key,values,undo,redo,stars):
        if not key: return False
        raw = json.dumps([values,undo[-60:],redo[-60:],stars], ensure_ascii=False)
        if self.db:
            try:
                with self.db:
                    self.db.execute('INSERT OR REPLACE INTO edits VALUES (?,?)',(key,raw))
                self.cache.pop(key,None)
                return True
            except sqlite3.Error: pass
        self.cache[key] = raw
        return False

    def close(self):
        if self.db: self.db.close()
        self.db = None
        self.available = False
