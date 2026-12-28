"""Prism 11 photo catalog. Originals are always opened read-only.

One file revision owns its preview and EXIF; each virtual copy owns its own
recipe, rating, labels and collection membership. Only the GUI thread writes.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sqlite3
from threading import Event
import time
from uuid import uuid4

from PIL import Image, ImageOps
from PySide6.QtCore import (Qt, Signal, Slot, QTimer, QSize, QAbstractListModel,
                            QModelIndex, QItemSelectionModel, QPointF, QRectF)
from PySide6.QtGui import QColor, QImage, QPixmap, QPainter
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QListView, QComboBox, QLineEdit, QSplitter, QScrollArea, QInputDialog,
    QFileDialog, QMessageBox, QCheckBox, QDialogButtonBox, QAbstractItemView,
    QStyledItemDelegate, QStyle, QSlider, QPlainTextEdit, QApplication)

from library import identity, valid, DEFAULT
from rawengine import EXTENSIONS, is_raw, thumbnail, open_raw
from media import _rgb

FORMATS = EXTENSIONS.union('jpg jpeg jpe jfif png apng gif webp bmp tif tiff mpo ico avif'.split())
LABELS = ['无色标', '红', '黄', '绿', '蓝', '紫']
COLORS = ['', '#f45e64', '#edbd5d', '#56c48d', '#649ffc', '#ac89ed']
GROUPS = [('光色与 LUT', 0, 12), ('曲线', 12, 32), ('混色器', 32, 56),
          ('色轮', 56, 65), ('胶片', 65, 77), ('裁切', 77, 81), ('人像', 81, 88)]
if len(DEFAULT) > 88:
    GROUPS.extend([('专业显影', 'develop', None), ('局部与修复', 'local', None),
                   ('负片与印放', 'negative', None)])
SCHEMA = '''
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS files(
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, folder TEXT NOT NULL,
    revision TEXT UNIQUE NOT NULL, digest TEXT NOT NULL, online INTEGER NOT NULL,
    bytes INTEGER NOT NULL, width INTEGER, height INTEGER, shot TEXT NOT NULL,
    captured INTEGER, camera TEXT NOT NULL, lens TEXT NOT NULL, info TEXT NOT NULL,
    stack TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS by_digest ON files(digest);
CREATE INDEX IF NOT EXISTS by_folder ON files(folder);
CREATE INDEX IF NOT EXISTS by_path ON files(path);
CREATE TABLE IF NOT EXISTS assessment(file INTEGER PRIMARY KEY REFERENCES files ON DELETE CASCADE,
    sharp INTEGER, exposure INTEGER, faces INTEGER, score INTEGER, similar TEXT, candidate INTEGER);
CREATE INDEX IF NOT EXISTS by_scene ON assessment(similar);
CREATE TABLE IF NOT EXISTS previews(file INTEGER PRIMARY KEY REFERENCES files ON DELETE CASCADE,
    jpeg BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS photos(
    id INTEGER PRIMARY KEY, file INTEGER NOT NULL REFERENCES files ON DELETE CASCADE,
    variant TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
    asset TEXT UNIQUE NOT NULL, flag INTEGER DEFAULT 0, label INTEGER DEFAULT 0,
    tags TEXT NOT NULL DEFAULT '', UNIQUE(file, variant));
CREATE TABLE IF NOT EXISTS albums(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE,
    rule TEXT);
CREATE TABLE IF NOT EXISTS members(album INTEGER REFERENCES albums ON DELETE CASCADE,
    photo INTEGER REFERENCES photos ON DELETE CASCADE, PRIMARY KEY(album, photo));
CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY COLLATE NOCASE);
'''


def asset_key(revision, variant=''):
    return revision + ('::' + variant if variant else '')


def digest(path, stop):
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            if stop.is_set():
                raise InterruptedError()
            h.update(block)
    return h.hexdigest()


def _exif(im):
    ex = im.getexif()
    tags = dict(ex)
    if 34665 in tags:
        try:
            tags.update(ex.get_ifd(34665))
        except (ValueError, TypeError, OSError, SyntaxError):
            pass
    def text(k):
        return str(tags.get(k) or '').strip('\0 ')[:180]
    info = {'制造商': text(271), '相机': text(272) or text(50708), '镜头': text(42036),
            '拍摄时间': text(36867) or text(36868) or text(306), '作者': text(315),
            '版权': text(33432), 'ISO': text(34855), '软件': text(305)}
    for k, name, fmt in ((33434, '快门', 's'), (33437, '光圈', 'f'),
                         (37386, '焦距', 'mm'), (37380, '补偿', 'EV')):
        try:
            n = float(tags[k])
            info[name] = (f'1/{1/n:.0f} s' if fmt == 's' and 0 < n < .5 else
                          f'f/{n:g}' if fmt == 'f' else f'{n:g} {fmt}')
        except (KeyError, ValueError, ZeroDivisionError, TypeError, OverflowError):
            continue
    return info


def _raw_preview(path):
    info = {}
    try:
        with Image.open(path) as im:
            info = _exif(im)
    except (ValueError, OSError, SyntaxError, TypeError):
        pass
    with open_raw(path) as raw:
        w, h = raw.sizes.width, raw.sizes.height
        if raw.sizes.flip in (5, 6):
            w, h = h, w
        try:
            meta = raw.other
            for key, val, fmt in [('ISO', meta.iso_speed, '{:g}'), ('快门', meta.shutter_speed, '{:g} s'),
                                  ('光圈', meta.aperture, 'f/{:g}'), ('焦距', meta.focal_length, '{:g} mm')]:
                if val and not info.get(key):
                    info[key] = fmt.format(val)
            if not info.get('拍摄时间') and meta.timestamp and meta.timestamp.year > 1970:
                info['拍摄时间'] = meta.timestamp.strftime('%Y:%m:%d %H:%M:%S')
        except (AttributeError, ValueError, OverflowError, OSError):
            pass
    return thumbnail(path, 768), info, w, h


def inspect_photo(path, stop):
    rev = identity(path)
    size, mtime = json.loads(rev)[1:]
    checksum = digest(path, stop)
    if is_raw(path):
        preview, info, w, h = _raw_preview(path)
    else:
        with Image.open(path) as im:
            info = _exif(im)
            w, h = im.size
            if im.getexif().get(274) in (5, 6, 7, 8):
                w, h = h, w
            im.draft('RGB', (768, 768))
            im.thumbnail((768, 768), Image.Resampling.LANCZOS)
            preview = _rgb(ImageOps.exif_transpose(im)).convert('RGB')
    buf = BytesIO()
    preview.save(buf, 'JPEG', quality=85)
    try:
        stamp = datetime.strptime(info.get('拍摄时间', '')[:19], '%Y:%m:%d %H:%M:%S')
        captured = int((stamp - datetime(1970, 1, 1)).total_seconds())
    except ValueError:
        stamp, captured = datetime.fromtimestamp(mtime / 1e9), None
    if rev != identity(path):
        raise ValueError('导入期间文件已变化')
    record = (str(path), str(path.parent), rev, checksum, size, w, h,
              stamp.isoformat(' '), captured, info.get('相机') or info.get('制造商', ''),
              info.get('镜头', ''), json.dumps({k:v for k,v in info.items() if v}, ensure_ascii=False))
    return record, buf.getvalue()


def scan(inputs, known, stop, emit):
    """Worker: no Qt widgets or SQL connections. Stream bounded batches of previews."""
    seen, batch, failures = set(), [], []
    counts = {'new': 0, 'cached': 0, 'failed': 0}
    def failed(exc):
        counts['failed'] += 1
        if len(failures) < 12:
            failures.append(str(exc)[:200])
    def paths():
        for item in inputs:
            root = Path(item)
            if root.is_dir():
                for base, dirs, files in os.walk(root, onerror=failed):
                    if stop.is_set():
                        return
                    dirs.sort()
                    for name in sorted(files):
                        if Path(name).suffix[1:].lower() in FORMATS:
                            yield Path(base) / name
            else:
                yield root
    last = time.monotonic()
    for item in paths():
        if stop.is_set():
            break
        try:
            p = item.resolve(strict=True)
            if p.suffix[1:].lower() not in FORMATS or not p.is_file():
                raise ValueError('不支持的文件')
            rev = identity(p)
            if rev in seen:
                continue
            seen.add(rev)
            if rev in known:
                batch.append((rev, None))
                counts['cached'] += 1
            else:
                batch.append(inspect_photo(p, stop))
                counts['new'] += 1
        except InterruptedError:
            break
        except Exception as exc:
            failed(f'{item.name}：{exc}')
        if len(batch) >= 24 or time.monotonic() - last > .4:
            emit(batch, counts.copy())
            batch, last = [], time.monotonic()
    if batch:
        emit(batch, counts.copy())
    return counts, failures


def check_revisions(items, stop):
    states = []
    for path, revision, online in items:
        if stop.is_set():
            break
        try:
            actual = int(identity(Path(path)) == revision)
        except OSError:
            actual = 0
        if actual != online:
            states.append((actual, revision))
    return states


def keywords(text):
    return list(dict.fromkeys(x.strip() for x in re.split('[,，;；\n]', text) if x.strip()))


def quality(jpeg):
    """Analyze the cached source preview only; no inference about eyes or identity."""
    import cv2 as cv
    import numpy as np
    from portrait import _faces
    bgr = cv.imdecode(np.frombuffer(jpeg, np.uint8), cv.IMREAD_COLOR)
    if bgr is None:
        raise ValueError('预览不可解码')
    gray = cv.cvtColor(bgr, cv.COLOR_BGR2GRAY)
    faces = _faces(cv.cvtColor(bgr,cv.COLOR_BGR2RGB))
    # When the scene contains a face, favor detail on the largest face over
    # background texture. A face count is not a quality bonus for portraits.
    def detail(img):
        energy = cv.Laplacian(cv.GaussianBlur(img,(3,3),.55),cv.CV_32F).var()
        return min(100., 19.*float(np.log1p(energy)))
    sharp = detail(gray)
    if len(faces):
        x,y,w,h = map(int,max(faces,key=lambda f:f[2]*f[3])[:4])
        patch = gray[max(0,y):y+h,max(0,x):x+w]
        if min(patch.shape)>=16:
            sharp = .35*sharp + .65*detail(patch)
    clipped = float(((gray<5)|(gray>250)).mean())
    exposure = max(0.,100.-max(0.,abs(float(gray.mean())-125)-23)*.7-120.*clipped)
    score = round(.63*sharp+.37*exposure)
    # 64 edge signs + coarse color layout: identical geometry alone does not
    # merge solid, unrelated colors. Similarity is not a claim of duplication.
    sample = cv.resize(gray,(9,8),interpolation=cv.INTER_AREA).astype(np.int16)
    signature = int.from_bytes(np.packbits(np.diff(sample,axis=1)>3).tobytes(),'big')
    color = cv.resize(bgr,(5,5),interpolation=cv.INTER_AREA).astype(np.int16)
    return (round(sharp),round(exposure),len(faces),score), signature, color


def assess(database, ids, stop, progress):
    """Worker reads one preview at a time. Group by fixed scene anchors, not chains."""
    from collections import defaultdict
    db = sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True)
    anchors, groups, stats, bands = {}, defaultdict(list), {}, defaultdict(set)
    missing = 0
    try:
        for i,fid in enumerate(sorted(set(ids))):
            if stop.is_set():
                raise InterruptedError()
            row = db.execute('SELECT jpeg FROM previews WHERE file=?',(fid,)).fetchone()
            if not row or not row[0]:
                missing += 1
                continue
            values, sig, color = quality(row[0])
            stats[fid] = values
            # At most seven changed edges guarantees at least one unchanged byte.
            keys = list(enumerate(sig.to_bytes(8,'big')))
            nearby = set().union(*(bands[k] for k in keys))
            best, anchor = 1e9, None
            for candidate in sorted(nearby):
                previous, tiles = anchors[candidate]
                distance = (sig ^ previous).bit_count()
                if distance>7:
                    continue
                delta = float(abs(color-tiles).mean())
                if delta<=18 and distance+delta/3 < best:
                    best,anchor = distance+delta/3,candidate
                    if not best:
                        break
            if anchor is None:
                anchor = fid
                anchors[fid] = sig,color
                for k in keys:
                    bands[k].add(fid)
            groups[anchor].append(fid)
            if i%8==0:
                progress(i+1)
    finally:
        db.close()
    results = []
    for members in groups.values():
        scene = uuid4().hex if len(members)>1 else ''
        front = max(members,key=lambda fid:stats[fid][3])
        for fid in members:
            candidate = int(fid==front and (bool(scene) or stats[fid][3]>=65))
            results.append((fid,*stats[fid],scene,candidate))
    return results,missing


class Catalog:
    """Attach the existing Library for atomic writes across ratings, copies and relinks.

    The Library cache only contains *unsaved* edits. Never overwrite those, or
    recipes that Library.read cannot validate. Reuse the v6 batch undo format.
    """
    def __init__(self, data_dir, store):
        self.store = store
        if not store.db:
            raise ValueError('显影库不可用，无法安全同步图库')
        recipe_file = store.db.execute('PRAGMA database_list').fetchone()[2]
        if not recipe_file:
            raise ValueError('请使用持久化显影库')
        self.db = sqlite3.connect(Path(data_dir) / 'catalog11.sqlite', timeout=1)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.create_function('fold', 1, str.casefold, deterministic=True)
            self.db.executescript(SCHEMA)
            self.db.execute('ATTACH DATABASE ? AS recipes', (recipe_file,))
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def revisions(self):
        return [tuple(r) for r in self.db.execute('SELECT path,revision,online FROM files')]

    def ingest(self, batch):
        with self.db as db:
            for record, preview in batch:
                if preview is None:
                    db.execute('UPDATE files SET online=1 WHERE revision=?', (record,))
                    continue
                path, _, rev = record[:3]
                db.execute('UPDATE files SET online=0 WHERE path=? AND revision<>?', (path, rev))
                db.execute('''INSERT INTO files(path,folder,revision,digest,bytes,width,height,shot,
                        captured,camera,lens,info,online) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1)
                        ON CONFLICT(revision) DO UPDATE SET online=1''', record)
                fid = db.execute('SELECT id FROM files WHERE revision=?', (rev,)).fetchone()[0]
                db.execute('INSERT OR REPLACE INTO previews VALUES(?,?)', (fid, preview))
                db.execute('INSERT OR IGNORE INTO photos(file,asset) VALUES(?,?)', (fid, rev))

    def preview(self, fid):
        row = self.db.execute('SELECT jpeg FROM previews WHERE file=?', (fid,)).fetchone()
        return row[0] if row and row[0] else b''

    def cached(self):
        return {r[0] for r in self.db.execute('''SELECT revision FROM files f JOIN previews p
                ON f.id=p.file WHERE length(p.jpeg)>0''')}

    def missing_previews(self):
        return [r[0] for r in self.db.execute('''SELECT path FROM files f LEFT JOIN previews p
                ON f.id=p.file WHERE p.jpeg IS NULL OR length(p.jpeg)=0''')]

    def apply_assessment(self, results):
        with self.db as db:
            db.executemany('INSERT OR REPLACE INTO assessment VALUES(?,?,?,?,?,?,?)',results)
            # Re-evaluating a subset must not leave orphaned scene labels or
            # multiple winners in a partially replaced group.
            db.execute('''UPDATE assessment SET similar='',candidate=(score>=65)
                WHERE similar IN (SELECT similar FROM assessment WHERE similar<>''
                                  GROUP BY similar HAVING count(*)=1)''')
            db.execute('''UPDATE assessment AS a SET candidate=(file=(SELECT b.file FROM assessment b
                WHERE a.similar=b.similar ORDER BY score DESC,file LIMIT 1)) WHERE similar<>'' ''')

    def query(self, rule=None, order=0):
        rule = rule or {}
        clauses, args = [], []
        def where(clause, *values):
            clauses.append(clause)
            args.extend(values)
        for word in rule.get('search', '').casefold().split():
            where("instr(fold(path||' '||info||' '||tags||' '||title||' '||shot),?)", word)
        if rule.get('stars'):
            where('stars>=?', rule['stars'])
        for key in ('flag', 'label', 'online', 'stack', 'album', 'digest', 'folder', 'similar'):
            val = rule.get(key)
            if val is None:
                continue
            if key == 'album':
                where('p.id IN (SELECT photo FROM members WHERE album=?)', val)
            elif key == 'folder':
                prefix = os.path.join(val, '').casefold()
                where('folder=? OR instr(fold(folder),?)=1', val, prefix)
            else:
                where(key + '=?', val)
        kinds = {'duplicates': 'copies>1', 'stacks': "stack<>''", 'variants': "variant<>''",
                 'originals': "variant=''", 'unrated': 'stars=0', 'raw': 'israw(path)'}
        if rule.get('kind') in kinds:
            where(kinds[rule['kind']])
        suggestions = {'candidate':'candidate=1', 'similar':"similar<>''", 'faces':'faces>0',
                       'sharp':'sharp<40', 'exposure':'exposure<50', 'rated':'score IS NOT NULL',
                       'new':'score IS NULL'}
        if rule.get('suggest') in suggestions:
            where(suggestions[rule['suggest']])
        orders = ['shot DESC,path,p.id', 'shot,path,p.id', 'fold(path),p.id',
                  'stars DESC,shot DESC,p.id', 'digest,fold(path),p.id', 'p.id DESC', 'stack,shot,p.id',
                  'score DESC,p.id', 'similar DESC,score DESC,p.id', 'sharp DESC,p.id', 'exposure DESC,p.id']
        self.db.create_function('israw', 1, is_raw, deterministic=True)
        sql = '''SELECT p.*, f.path,f.folder,f.revision,f.digest,f.online,f.bytes,f.width,f.height,
                f.shot,f.captured,f.camera,f.lens,f.info,f.stack,
                a.similar,a.score,a.sharp,a.exposure,a.faces,a.candidate,
                (SELECT count(*) FROM files d WHERE d.digest=f.digest) AS copies,
                CASE WHEN json_valid(e.recipe) THEN coalesce(json_extract(e.recipe,'$[3]'),0)
                    ELSE 0 END AS stars
                FROM photos p JOIN files f ON p.file=f.id
                LEFT JOIN assessment a ON a.file=f.id
                LEFT JOIN recipes.edits e ON e.asset=p.asset'''
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        return list(self.db.execute(sql + ' ORDER BY ' + orders[order], args))

    def album(self, name, rule=None):
        name = name.strip()
        if not name:
            raise ValueError('请输入收藏集名称')
        with self.db as db:
            return db.execute('INSERT INTO albums(name,rule) VALUES(?,?)',
                              (name, None if rule is None else json.dumps(rule))).lastrowid

    def membership(self, aid, rows, add):
        rule = self.db.execute('SELECT rule FROM albums WHERE id=?', (aid,)).fetchone()
        if not rule or rule[0] is not None:
            raise ValueError('请选择普通收藏集')
        sql = 'INSERT OR IGNORE INTO members VALUES(?,?)' if add else 'DELETE FROM members WHERE album=? AND photo=?'
        with self.db as db:
            db.executemany(sql, [(aid, r['id']) for r in rows])

    def _read(self, key):
        values, undo, redo, stars, ok = self.store.read(key)
        if not ok:
            raise ValueError('有未保存或损坏的调整记录，本批次未写入')
        return values, undo, redo, stars

    def _write(self, key, values, undo, redo, stars):
        if not valid(values) or stars not in range(6):
            raise ValueError('无效调整或星级')
        data = json.dumps([values, undo[-60:], redo[-60:], stars], ensure_ascii=False)
        self.db.execute('INSERT OR REPLACE INTO recipes.edits VALUES(?,?)', (key, data))
        return data

    def mark(self, rows, field, value, mode='set'):
        if field not in ('flag', 'label', 'stars', 'tags'):
            raise ValueError(field)
        if (field == 'flag' and value not in (-1, 0, 1)) or (field == 'label' and value not in range(6)):
            raise ValueError(value)
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            for r in rows:
                if field == 'stars':
                    key = r['asset']
                    self._write(key, *self._read(key)[:3], value)
                else:
                    new = value
                    if field == 'tags':
                        items = keywords(value)
                        if mode == 'add':
                            items = list(dict.fromkeys(keywords(r['tags']) + items))
                        elif mode == 'remove':
                            items = [x for x in keywords(r['tags']) if x not in items]
                        new = ', '.join(items)
                    db.execute('UPDATE photos SET ' + field + '=? WHERE id=?', (new, r['id']))

    def copy(self, row, title):
        variant = uuid4().hex
        key = asset_key(row['revision'], variant)
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            values, _, _, stars = self._read(row['asset'])
            self._write(key, values, [], [], stars)
            pid = db.execute('''INSERT INTO photos(file,variant,title,asset,flag,label,tags)
                    VALUES(?,?,?,?,?,?,?)''', (row['file'], variant, title.strip() or '副本', key,
                    row['flag'], row['label'], row['tags'])).lastrowid
            db.execute('INSERT INTO members SELECT album,? FROM members WHERE photo=?', (pid,row['id']))
        return pid

    def sync(self, source, targets, groups):
        changes = {}
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            src = self._read(source['asset'])[0]
            for row in targets:
                key = row['asset']
                if key == source['asset']:
                    continue
                values, undo, _, stars = self._read(key)
                new = list(values)
                for i in groups:
                    _, a, b = GROUPS[i]
                    if b is not None:
                        new[a:b] = src[a:b]
                    else:
                        current, settings = json.loads(new[88]), json.loads(src[88])
                        if a in settings:
                            current[a] = settings[a]
                        else:
                            current.pop(a, None)
                        if current != json.loads(new[88]):
                            new[88] = json.dumps(current, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                if tuple(new) == values:
                    continue
                old = db.execute('SELECT recipe FROM recipes.edits WHERE asset=?', (key,)).fetchone()
                updated = self._write(key, new, undo+[values], [], stars)
                changes[key] = (old[0] if old else None, updated)
        return changes

    def relocate(self, row, path, new_revision, checksum):
        if row['digest'] != checksum or identity(path) != new_revision:
            raise ValueError('文件内容与原片不符，未更改路径')
        if row['revision'] == new_revision:
            with self.db as db:
                db.execute('UPDATE files SET online=1 WHERE id=?', (row['file'],))
            return
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM files WHERE revision=?', (new_revision,)).fetchone():
                raise ValueError('新路径已在图库中')
            for old, variant in db.execute('SELECT asset,variant FROM photos WHERE file=?', (row['file'],)).fetchall():
                key = asset_key(new_revision, variant)
                self._read(old)
                if key in self.store.cache or db.execute('SELECT 1 FROM recipes.edits WHERE asset=?', (key,)).fetchone():
                    raise ValueError('目标已有调整，已取消以免覆盖')
                db.execute('INSERT INTO recipes.edits SELECT ?,recipe FROM recipes.edits WHERE asset=?', (key,old))
                db.execute('UPDATE photos SET asset=? WHERE asset=?', (key,old))
            db.execute('UPDATE files SET path=?,folder=?,revision=?,online=1 WHERE id=?',
                       (str(path), str(path.parent), new_revision, row['file']))

    def stack(self, rows, clear=False):
        name = '' if clear else uuid4().hex
        ids = {r['file'] for r in rows}
        if not clear and len(ids) < 2:
            raise ValueError('请至少选择两张不同原片')
        with self.db as db:
            db.executemany('UPDATE files SET stack=? WHERE id=?', [(name, fid) for fid in ids])
            db.execute("UPDATE files SET stack='' WHERE stack IN (SELECT stack FROM files GROUP BY stack HAVING count(*)=1)")

    def bursts(self, rows, gap=2):
        buckets, groups = {}, 0
        for r in rows:
            if r['captured'] is not None and not r['stack']:
                buckets.setdefault((r['folder'],r['camera']), {})[r['file']] = r['captured']
        with self.db as db:
            for bucket in buckets.values():
                prev = None
                group = ''
                for fid, stamp in sorted(bucket.items(), key=lambda item:item[1]):
                    if prev and stamp - prev[1] <= gap:
                        if not group:
                            groups += 1
                            group = uuid4().hex
                            db.execute('UPDATE files SET stack=? WHERE id=?', (group, prev[0]))
                        db.execute('UPDATE files SET stack=? WHERE id=?', (group, fid))
                    else:
                        group = ''
                    prev = (fid, stamp)
        return groups


def caption(row):
    return Path(row['path']).name + ('  /  ' + row['title'] if row['variant'] else '')


def button(layout, text, callback, tip=''):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.setToolTip(tip)
    b.clicked.connect(lambda checked=False: callback())
    layout.addWidget(b)
    return b


def line(layout):
    box = QHBoxLayout()
    box.setSpacing(5)
    layout.addLayout(box)
    return box


class Photos(QAbstractListModel):
    def __init__(self, catalog):
        super().__init__()
        self.catalog, self.rows, self.pixmaps = catalog, [], OrderedDict()

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        r = self.rows[index.row()]
        if role == Qt.DisplayRole:
            return caption(r)
        if role == Qt.ToolTipRole:
            return r['path'] + '\n' + r['shot'] + '   ' + r['camera'] + '\n' + r['tags']
        if role == Qt.DecorationRole:
            fid = r['file']
            if fid not in self.pixmaps:
                jpeg = self.catalog.preview(fid)
                if not jpeg:
                    return QPixmap()
                image = QImage.fromData(jpeg, 'JPEG')
                self.pixmaps[fid] = QPixmap.fromImage(image.scaled(320, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                if len(self.pixmaps) > 120:
                    self.pixmaps.popitem(last=False)
            self.pixmaps.move_to_end(fid)
            return self.pixmaps[fid]


class Tile(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        r = index.model().rows[index.row()]
        rect = option.rect.adjusted(3, 3, -3, -3)
        active = bool(option.state & QStyle.State_Selected)
        painter.save()
        painter.setClipRect(rect)
        painter.fillRect(rect, QColor('#49494c' if active else '#2b2c2e'))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        target = rect.adjusted(8, 8, -8, -49)
        pm = index.data(Qt.DecorationRole)
        if pm and not pm.isNull():
            target.setSize(pm.size().scaled(target.size(), Qt.KeepAspectRatio))
            target.moveCenter(rect.adjusted(8, 8, -8, -49).center())
            painter.drawPixmap(target, pm)
        if r['label']:
            painter.fillRect(rect.left()+3, rect.bottom()-42, 4, 37, QColor(COLORS[r['label']]))
        if r['score'] is not None:
            tag = ('候选 ' if r['candidate'] else '') + str(r['score'])
            if r['similar']:
                tag += '  似·'+r['similar'][:4]
            painter.fillRect(rect.left()+6,rect.top()+6,painter.fontMetrics().horizontalAdvance(tag)+10,22,QColor(12,13,14,208))
            painter.setPen(QColor('#90dfb6' if r['candidate'] else '#f2f2f4'))
            painter.drawText(rect.left()+11,rect.top()+22,tag)
        painter.setPen(QColor('#fff' if active else '#d7d7da'))
        text = painter.fontMetrics().elidedText(caption(r), Qt.ElideMiddle, rect.width()-20)
        painter.drawText(rect.left()+11, rect.bottom()-27, text)
        stars = '★' * r['stars'] or '–'
        flag = {1:'P', -1:'X', 0:''}[r['flag']]
        badges = ['离线' if not r['online'] else '', '副' if r['variant'] else '',
                  '叠' if r['stack'] else '', '重' if r['copies'] > 1 else '']
        painter.setPen(QColor('#f4c481' if r['online'] else '#ff8587'))
        painter.drawText(rect.left()+11, rect.bottom()-8, ' '.join(filter(None, [flag, stars]+badges)))
        if active:
            painter.setPen(QColor('#ff6468' if self.parent().currentIndex() == index else '#ababaf'))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
        painter.restore()


class ZoomView(QWidget):
    """Shared scale and normalized focus point for different image aspect ratios."""
    def __init__(self, group):
        super().__init__()
        self.group, self.image, self.anchor = group, QImage(), None
        self.setMinimumSize(140, 120)
        self.setCursor(Qt.OpenHandCursor)

    def target(self):
        w, h = self.image.width(), self.image.height()
        zoom = self.group.zoom or min(self.width()/max(1,w), self.height()/max(1,h))
        w, h = w*zoom, h*zoom
        def axis(size, extent, pivot):
            if size <= extent:
                return (extent-size)/2
            return min(0., max(extent-size, extent/2-pivot*size))
        return QRectF(axis(w,self.width(),self.group.cx), axis(h,self.height(),self.group.cy), w, h)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#141416'))
        if not self.image.isNull():
            painter.setRenderHint(QPainter.SmoothPixmapTransform, self.group.zoom < 1)
            painter.drawImage(self.target(), self.image)
        painter.end()

    def mousePressEvent(self, event):
        self.anchor = event.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseReleaseEvent(self, event):
        self.anchor = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseMoveEvent(self, event):
        if self.anchor is None or self.image.isNull():
            return
        d = self.anchor - event.position()
        self.anchor = event.position()
        box = self.target()
        self.group.focus(self.group.cx + d.x()/box.width(), self.group.cy + d.y()/box.height())

    def mouseDoubleClickEvent(self, event):
        self.group.scale(0 if self.group.zoom else 1)

    def wheelEvent(self, event):
        if self.image.isNull():
            return
        box, pos = self.target(), event.position()
        scale = (self.group.zoom or box.width()/self.image.width()) * (1.25 if event.angleDelta().y()>0 else .8)
        scale = min(8., max(.03, scale))
        x = (pos.x()-box.x())/box.width() + (self.width()/2-pos.x())/(scale*self.image.width())
        y = (pos.y()-box.y())/box.height() + (self.height()/2-pos.y())/(scale*self.image.height())
        self.group.zoom = scale
        self.group.focus(x, y)
        event.accept()


def render_view(decoder_cls, path, revision, values, limit):
    if identity(Path(path)) != revision:
        raise ValueError('原片已变更')
    if decoder_cls is None:
        if is_raw(path):
            image = thumbnail(path, limit)
        else:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert('RGB')
                image.thumbnail((limit,limit))
        return QImage(image.tobytes(), image.width, image.height, image.width*3, QImage.Format_RGB888).copy()
    decoder = decoder_cls()
    try:
        return decoder.render(path, 0, values, '', limit)[0]
    finally:
        if decoder.doc:
            decoder.doc.close()


class Comparison(QDialog):
    loaded = Signal(int, object)

    def __init__(self, panel, rows):
        super().__init__(panel)
        self.panel, self.rows, self.views, self.labels = panel, rows, [], []
        self.zoom, self.cx, self.cy = 0, .5, .5
        self.jobs, self.alive = [], True
        self.setWindowTitle('同步对比  ·  Prism 11')
        self.resize(1160, 740)
        main = QVBoxLayout(self)
        top = line(main)
        top.addWidget(QLabel('同步缩放与平移    ·    滚轮放大，拖动查看，双击切换'))
        top.addStretch()
        self.status = QLabel('适应')
        top.addWidget(self.status)
        for text, value in [('适应',0), ('50%',.5), ('100%',1), ('200%',2)]:
            button(top, text, lambda v=value: self.scale(v))
        button(top,'返回图库',self.close)
        body = line(main)
        self.loaded.connect(self._ready, Qt.QueuedConnection)
        for i, r in enumerate(rows):
            col = QVBoxLayout()
            body.addLayout(col, 1)
            title = QLabel(caption(r))
            title.setTextFormat(Qt.PlainText)
            title.setWordWrap(True)
            col.addWidget(title)
            view = ZoomView(self)
            view.image = QImage.fromData(panel.catalog.preview(r['file']))
            col.addWidget(view,1)
            self.views.append(view)
            state = QLabel('离线 · 缓存原片')
            state.setWordWrap(True)
            self.labels.append(state)
            col.addWidget(state)
            row = line(col)
            button(row,'留用 P',lambda r=r: panel.mark('flag',1,rows=[r]))
            button(row,'拒绝 X',lambda r=r: panel.mark('flag',-1,rows=[r]))
            button(row,'显影',lambda r=r: self.choose(r))
            if r['online']:
                state.setText('正在显影…')
                values = panel.host.store.read(r['asset'])[0]
                cls = type(panel.host.decoder) if hasattr(panel.host,'decoder') else None
                job = panel.views.submit(render_view, cls, r['path'], r['revision'], values, 6144)
                self.jobs.append(job)
                job.add_done_callback(lambda f, i=i: self.loaded.emit(i, f) if self.alive else None)

    def choose(self, row):
        self.close()
        self.panel.open_row(row)

    @Slot(int,object)
    def _ready(self, i, future):
        if not self.alive:
            return
        try:
            im = future.result()
            self.views[i].image = im
            self.views[i].update()
            self.labels[i].setText(f'对比预览  {im.width()} × {im.height()}  ·  长边上限 6144 px')
        except Exception as exc:
            self.labels[i].setText('仅缓存原片：' + str(exc)[:72])

    def focus(self, x, y):
        self.cx, self.cy = min(1.,max(0.,x)), min(1.,max(0.,y))
        self.status.setText(f'{self.zoom:.0%}' if self.zoom else '适应')
        for view in self.views:
            view.update()

    def scale(self, value):
        self.zoom = value
        self.focus(self.cx, self.cy) if value else self.focus(.5, .5)

    def done(self, result):
        self.alive = False
        for job in self.jobs:
            job.cancel()
        super().done(result)
        self.deleteLater()


class Grid(QListView):
    def keyPressEvent(self, event):
        # QListView otherwise consumes printable keys for filename type-ahead.
        if event.modifiers() == Qt.NoModifier and (Qt.Key_0 <= event.key() <= Qt.Key_9 or
                event.key() in (Qt.Key_X,Qt.Key_P,Qt.Key_U,Qt.Key_C,Qt.Key_Return,Qt.Key_Enter)):
            self.window().keyPressEvent(event)
            return
        super().keyPressEvent(event)


class Panel(QDialog):
    batchReady = Signal(object, object)
    finishedJob = Signal(str, object)
    assessed = Signal(int)

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.catalog = Catalog(host.data_dir, host.store)
        self.model = Photos(self.catalog)
        self.worker = ThreadPoolExecutor(1, thread_name_prefix='prism-catalog')
        self.views = ThreadPoolExecutor(1, thread_name_prefix='prism-compare')
        self.stop = Event()
        self.closed, self.loading, self.job = False, False, ''
        self.pending, self.changes, self.errors = [], {}, []
        self.focus_group, self.album_rules = {}, {}
        self.debounce = QTimer(self, singleShot=True, interval=180)
        self.debounce.timeout.connect(self.reload)
        self.batchReady.connect(self._batch, Qt.QueuedConnection)
        self.finishedJob.connect(self._finished, Qt.QueuedConnection)
        self.assessed.connect(self._assess_progress, Qt.QueuedConnection)
        self.setWindowTitle('图库与选片   /   Prism 11')
        self.setAcceptDrops(True)
        self.resize(1280, 808)
        main = QVBoxLayout(self)
        main.setSpacing(9)
        top = line(main)
        button(top,'＋ 导入目录',self.choose_roots,'一次添加多个文件夹，含子目录；也可直接拖入').setProperty('primary',True)
        button(top,'导入照片',self.choose_files)
        button(top,'重新扫描',self.rescan,'扫描登记过的根目录，更新离线状态')
        self.cancel = button(top,'停止',self.stop.set)
        self.cancel.setEnabled(False)
        top.addStretch()
        button(top,'对比  C',self.compare,'选中 1–4 张，同步拖动与缩放')
        button(top,'计算摄影',lambda:self.send('compute'))
        button(top,'批量交付',lambda:self.send('delivery'))
        button(top,'进入显影',self.open_current).setProperty('primary',True)
        split = QSplitter(Qt.Horizontal)
        main.addWidget(split,1)
        left = self._column(split,208)
        left.addWidget(QLabel('来源   /   递归包含子目录'))
        self.folders = self._combo(left, [('全部目录',None)])
        button(left,'定位离线原片…',self.relink,'选择移动后的同一文件，按完整内容校验')
        left.addSpacing(10)
        left.addWidget(QLabel('收藏集'))
        self.albums = self._combo(left,[('全部照片',None)],self._album_changed)
        row = line(left)
        button(row,'新建',lambda:self.create_album(False))
        button(row,'存为智能',lambda:self.create_album(True),'保存当前筛选条件，结果随照片属性变化')
        row = line(left)
        button(row,'加入',lambda:self.membership(True),'将选中照片加入指定收藏集')
        button(row,'移出',lambda:self.membership(False))
        button(row,'删除集',self.delete_album)
        left.addSpacing(10)
        left.addWidget(QLabel('智能筛选   /   同时满足'))
        self.stars = self._combo(left, [('全部星级',None)]+[(f'至少 {n} 星',n) for n in range(1,6)])
        self.flags = self._combo(left,[('全部旗标',None),('留用 P',1),('拒绝 X',-1),('无旗标 U',0)])
        self.colors = self._combo(left,[('全部色标',None)]+[(v,i) for i,v in enumerate(LABELS)])
        self.online = self._combo(left,[('在线与离线',None),('在线',1),('离线 / 版本已变',0)])
        self.kind = self._combo(left,[('全部类型',None), ('完全重复','duplicates'),('已堆叠','stacks'),
                       ('虚拟副本','variants'),('仅原片','originals'),('未评级','unrated'),('相机 RAW','raw')])
        self.suggest = self._combo(left,[('全部选片建议',None), ('建议候选','candidate'),('相似组','similar'),
                    ('检测到人脸','faces'),('清晰度 < 40','sharp'),('曝光分 < 50','exposure'),
                    ('已评估','rated'), ('未评估','new')])
        button(left,'重置筛选',self.reset)
        left.addSpacing(8)
        button(left,'AI 辅助选片与相似分组',self.analyze,'优先评估所选照片，无选择时评估当前结果。仅作建议，不修改标记。')
        row = line(left)
        button(row,'选中候选',self.select_candidates)
        button(row,'同一相似组',lambda:self.show_group('similar'))
        left.addSpacing(10)
        left.addWidget(QLabel('堆叠与重复'))
        row = line(left)
        button(row,'堆叠',lambda:self.stack(False))
        button(row,'拆出',lambda:self.stack(True))
        button(left,'自动按拍摄间隔堆叠…',self.bursts)
        row = line(left)
        button(row,'同一堆叠',lambda:self.show_group('stack'))
        button(row,'重复原片',lambda:self.show_group('digest'))
        left.addStretch()
        center = QWidget()
        split.addWidget(center)
        body = QVBoxLayout(center)
        body.setContentsMargins(6,0,6,0)
        row = line(body)
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索路径、关键词、日期、相机、镜头、EXIF…')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self.debounce.start())
        row.addWidget(self.search,1)
        self.order = self._combo(row,[(v,i) for i,v in enumerate(['拍摄 ↓','拍摄 ↑','文件名','星级 ↓','重复分组','最近导入','堆叠分组','建议分 ↓','相似分组','清晰度 ↓','曝光分 ↓'])])
        self.order.setFixedWidth(112)
        self.context = QLabel()
        self.context.setWordWrap(True)
        self.context.setTextFormat(Qt.PlainText)
        body.addWidget(self.context)
        self.grid = Grid()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.grid.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.grid.setModel(self.model)
        self.grid.setItemDelegate(Tile(self.grid))
        self.grid.doubleClicked.connect(lambda i: self.open_row(self.model.rows[i.row()]))
        self.grid.selectionModel().selectionChanged.connect(self.selection)
        self.grid.selectionModel().currentChanged.connect(self.selection)
        body.addWidget(self.grid,1)
        row = line(body)
        self.count = QLabel()
        row.addWidget(self.count,1)
        self.advance = QCheckBox('标记后前进')
        row.addWidget(self.advance)
        size = QSlider(Qt.Horizontal)
        size.setRange(140,316)
        size.setToolTip('缩略图尺寸')
        size.setMaximumWidth(120)
        size.valueChanged.connect(lambda v: self.grid.setGridSize(QSize(v, round(v*.67)+56)))
        size.setValue(192)
        row.addWidget(size)
        right = self._column(split,235)
        self.active = QLabel('未选择')
        self.active.setTextFormat(Qt.PlainText)
        self.active.setWordWrap(True)
        right.addWidget(self.active)
        row = line(right)
        for text,n in [('留用',1), ('清除',0), ('拒绝',-1)]:
            button(row,text,lambda n=n:self.mark('flag',n))
        row = line(right)
        for n in range(6):
            b = button(row,str(n),lambda n=n:self.mark('stars',n), f'{n} 星')
            b.setFixedWidth(32)
        row = line(right)
        for n,text in enumerate(LABELS):
            b = button(row,'×' if not n else '●',lambda n=n:self.mark('label',n),text)
            b.setFixedWidth(32)
            if n:
                b.setStyleSheet('color:'+COLORS[n]+';padding:2px;font-size:17px')
        right.addSpacing(8)
        right.addWidget(QLabel('关键词   /   逗号分隔'))
        self.tags = QLineEdit()
        self.tags.setPlaceholderText('人像，日落，项目名')
        right.addWidget(self.tags)
        row = line(right)
        for text,mode in [('追加','add'), ('移除','remove'), ('替换','set')]:
            button(row,text,lambda m=mode:self.mark('tags',self.tags.text(),m))
        right.addSpacing(8)
        button(right,'创建虚拟副本…',self.new_copy)
        button(right,'同步所选调整…',self.sync_dialog,'当前红框照片为源，逐项选择要同步的调整')
        self.undo = button(right,'撤销上次同步',self.undo_sync)
        self.undo.setEnabled(False)
        right.addWidget(QLabel('文件与 EXIF'))
        self.info = QPlainTextEdit()
        self.info.setReadOnly(True)
        self.info.setMinimumHeight(172)
        right.addWidget(self.info,1)
        button(right,'仅从图库移除…',self.forget)
        split.setSizes([228,760,265])
        foot = line(main)
        self.status = QLabel('拖入照片或多个目录  ·  Ctrl / Shift 多选  ·  P / U / X 旗标  ·  0–5 星级  ·  6–9 色标')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        foot.addWidget(self.status,1)
        self.diagnostics = button(foot,'查看错误',self.report)
        self.diagnostics.hide()

    def _column(self, split, width):
        area = QScrollArea()
        area.setMinimumWidth(width+12)
        area.setWidgetResizable(True)
        widget = QWidget()
        area.setWidget(widget)
        box = QVBoxLayout(widget)
        box.setContentsMargins(7,8,7,8)
        box.setSpacing(6)
        split.addWidget(area)
        return box

    def _combo(self, layout, items, callback=None):
        box = QComboBox()
        box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for name,value in items:
            box.addItem(name,value)
        layout.addWidget(box)
        box.currentIndexChanged.connect(callback or (lambda: self.reload()))
        return box

    def _lists(self):
        db = self.catalog.db
        items = [('全部照片',None)]
        self.album_rules.clear()
        for aid,name,rule in db.execute('SELECT id,name,rule FROM albums ORDER BY name'):
            self.album_rules[aid] = json.loads(rule) if rule else None
            items.append((('◆  ' if rule else '') + name, aid))
        dirs = db.execute('SELECT folder FROM files UNION SELECT path FROM roots ORDER BY 1')
        for combo, choices in [(self.albums,items), (self.folders,[('全部目录',None)]+[(p,p) for p, in dirs])]:
            old = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for name,val in choices:
                combo.addItem(name,val)
                combo.setItemData(combo.count()-1,name,Qt.ToolTipRole)
            combo.setCurrentIndex(max(0,combo.findData(old)))
            combo.blockSignals(False)

    def filters(self):
        return {'stars':self.stars,'flag':self.flags,'label':self.colors,'kind':self.kind,
                'folder':self.folders,'online':self.online,'suggest':self.suggest}

    def rule(self):
        options = {k:c.currentData() for k,c in self.filters().items() if c.currentIndex()>0}
        if self.search.text().strip():
            options['search'] = self.search.text().strip()
        return {**options, **self.focus_group}

    def _album_changed(self):
        rule = self.album_rules.get(self.albums.currentData())
        if rule is not None:
            self._set_rule(rule)
        else:
            self.reload()

    def _set_rule(self, rule):
        self.loading = True
        self.focus_group = {k:rule[k] for k in ('stack','digest','similar') if k in rule}
        for key,control in self.filters().items():
            control.setCurrentIndex(max(0,control.findData(rule.get(key))))
        self.search.setText(rule.get('search',''))
        self.debounce.stop()
        self.loading = False
        self.reload()

    def reset(self):
        self.albums.blockSignals(True)
        self.albums.setCurrentIndex(0)
        self.albums.blockSignals(False)
        self._set_rule({})

    def reload(self, ids=None):
        if self.closed or self.loading:
            return
        if ids is None:
            ids = [r['id'] for r in self.selected()]
        lookup = set(ids)
        options = self.rule()
        aid = self.albums.currentData()
        if aid and self.album_rules.get(aid) is None:
            options['album'] = aid
        self.loading = True
        try:
            rows = self.catalog.query(options,self.order.currentIndex())
            self.model.replace(rows)
            sm = self.grid.selectionModel()
            active = None
            for i,r in enumerate(rows):
                if r['id'] in lookup:
                    idx = self.model.index(i)
                    sm.select(idx,QItemSelectionModel.Select)
                    if active is None or r['id'] == ids[0]:
                        active = idx
            if active is not None:
                sm.setCurrentIndex(active,QItemSelectionModel.NoUpdate)
                self.grid.scrollTo(active)
            text = '单击选片，双击显影  ·  叠：堆叠   重：重复   副：虚拟副本'
            if not rows:
                text = '未找到照片，请重置筛选或拖入照片与目录。'
            elif self.focus_group:
                text = '已限定当前组  ·  点击「重置筛选」查看全部照片'
            elif aid and self.album_rules.get(aid) is not None:
                text = '智能收藏集  ·  当前筛选条件可另存为新智能集'
            self.context.setText(text)
        finally:
            self.loading = False
        self.selection()

    def selected(self):
        current = self.grid.currentIndex().row()
        indices = sorted((i.row() for i in self.grid.selectedIndexes()), key=lambda n:(n!=current,n))
        return [self.model.rows[n] for n in indices if n < len(self.model.rows)]

    def selection(self, *args):
        if self.loading or self.closed:
            return
        rows = self.selected()
        self.host.selected_variants = [(r['path'], r['variant']) for r in rows]
        self.host.selected_paths = list(dict.fromkeys(r['path'] for r in rows))
        self.count.setText(f'{len(self.model.rows)} 张   /   已选 {len(rows)}')
        self.active.setText(('当前  ·  ' + caption(rows[0])) if rows else '未选择照片')
        self.tags.setText(rows[0]['tags'] if len(rows)==1 else '')
        if not rows:
            self.info.clear()
            return
        r = rows[0]
        size = f"{r['width']} × {r['height']}   ·   {r['bytes']/1048576:.2f} MB"
        lines = [size, r['path'], '在线' if r['online'] else '离线或原片已改变 · 使用缓存',
                 f"{r['stars']} 星  /  {LABELS[r['label']]}  /  " + {1:'留用',0:'无旗标',-1:'拒绝'}[r['flag']],
                 '关键词  ' + (r['tags'] or '—')]
        if r['captured'] is None:
            lines.append('修改时间  ' + r['shot'])
        lines.extend(f'{k}  {v}' for k,v in json.loads(r['info']).items())
        if r['stack']:
            lines.append('堆叠  ' + r['stack'][:8])
        lines.append(f"同内容文件  {r['copies']}")
        if r['score'] is not None:
            lines[0:0] = [f"建议 {r['score']} / 100   ·   YuNet 人脸 {r['faces']}",
                          f"清晰度 {r['sharp']}   /   曝光 {r['exposure']}",
                          '缓存原片评估，仅作建议，不判断闭眼。']
        self.info.setPlainText('\n'.join(lines))

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        if self.closed:
            return
        self._lists()
        self.reload()
        if not self.job:
            records = self.catalog.revisions()
            if records:
                self._start('检查离线', lambda:check_revisions(records,self.stop))

    def choose_roots(self):
        dlg = QFileDialog(self,'选择导入目录 · Ctrl / Shift 多选')
        dlg.setOption(QFileDialog.DontUseNativeDialog,True)
        dlg.setFileMode(QFileDialog.Directory)
        dlg.setOption(QFileDialog.ShowDirsOnly,True)
        for view in dlg.findChildren(QAbstractItemView):
            if view.objectName() in ('listView', 'treeView'):
                view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        if dlg.exec():
            self.import_paths(dlg.selectedFiles())

    def choose_files(self):
        paths = QFileDialog.getOpenFileNames(self,'导入照片','',
                    '照片 ('+' '.join('*.'+s for s in sorted(FORMATS))+')')[0]
        if paths:
            self.import_paths(paths)

    def rescan(self):
        roots = [p for p, in self.catalog.db.execute('SELECT path FROM roots')]
        roots.extend(self.catalog.missing_previews())
        if roots:
            self.import_paths(roots)
        else:
            self.refresh()
            self.status.setText('尚无目录来源，已请求检查现有照片')

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.import_paths(paths)
            event.acceptProposedAction()

    def _start(self, name, fn):
        self.job = name
        self.stop.clear()
        self.cancel.setEnabled(True)
        future = self.worker.submit(fn)
        future.add_done_callback(lambda f: self.finishedJob.emit(name,f) if not self.closed else None)

    def import_paths(self, paths):
        if not paths or self.closed:
            return
        if self.job:
            self.pending.extend(paths)
            self.status.setText(f'已加入队列：{len(self.pending)} 项')
            return
        items = list(dict.fromkeys(str(Path(p).absolute()) for p in paths))
        records = self.catalog.revisions()
        self.errors.clear()
        self.diagnostics.hide()
        self.status.setText('正在扫描目录…')
        self.last_update = 0
        cached = self.catalog.cached()
        def work():
            roots = [str(Path(p).resolve()) for p in items if Path(p).is_dir()]
            states = check_revisions(records,self.stop)
            counts, errors = scan(items, cached, self.stop, self.batchReady.emit)
            return roots,states,counts,errors
        self._start('导入',work)

    @Slot(object,object)
    def _batch(self, batch, counts):
        if self.closed or self.errors:
            return
        try:
            self.catalog.ingest(batch)
            self.status.setText('导入中   ·   新增 {new}   缓存 {cached}   失败 {failed}'.format(**counts))
            if time.monotonic()-self.last_update > 1.5:
                self.reload()
                self.last_update = time.monotonic()
        except Exception as exc:
            self.stop.set()
            self.errors.append(str(exc))

    def analyze(self):
        if self.job:
            return self.status.setText('请等待当前扫描结束')
        selected = self.selected()
        ids = {r['file'] for r in selected or self.model.rows}
        if not ids:
            return self.status.setText('当前没有可评估照片')
        self.analysis_total = len(ids)
        self.analysis_scope = '所选' if selected else '筛选结果'
        self._assess_progress(0)
        database = self.catalog.db.execute('PRAGMA database_list').fetchone()[2]
        self._start('辅助选片',lambda:assess(database,ids,self.stop,self.assessed.emit))

    @Slot(int)
    def _assess_progress(self, n):
        if not self.closed:
            self.status.setText(f'评估{self.analysis_scope}原片  {n} / {self.analysis_total}  ·  缓存预览、YuNet 人脸、清晰度与曝光，仅作建议')

    def select_candidates(self):
        picks = {}
        for r in self.model.rows:
            if r['candidate'] and (not r['variant'] or r['file'] not in picks):
                picks[r['file']] = r['id']
        if not picks:
            return self.status.setText('当前没有候选，请先评估照片或调整筛选')
        self.reload(list(picks.values()))
        self.status.setText(f'已选中当前结果中的 {len(picks)} 张建议候选，每张原片只选一次，未更改标记')

    def relink(self):
        rows = self.selected()
        if self.job or len(rows)!=1:
            return self.status.setText('请等待扫描结束并选择一张照片')
        row = rows[0]
        path = QFileDialog.getOpenFileName(self,'重新定位：'+caption(row),'',
                            '照片 ('+' '.join('*.'+s for s in sorted(FORMATS))+')')[0]
        if not path:
            return
        path = Path(path).resolve()
        self.status.setText('正在核对原片内容…')
        self._start('重定位',lambda:(row,path,identity(path),digest(path,self.stop)))

    @Slot(str,object)
    def _finished(self, name, future):
        if self.closed:
            return
        self.cancel.setEnabled(False)
        self.job = ''
        try:
            result = future.result()
            states = []
            if name == '辅助选片':
                if self.stop.is_set():
                    raise InterruptedError()
                ratings,missing = result
                self.catalog.apply_assessment(ratings)
                self.order.setCurrentIndex(7)
                count = sum(r[-1] for r in ratings)
                self.status.setText(f'建议候选 {count} / {len(ratings)}  ·  相似组首选或单张 ≥ 65 分  ·  未更改标记'
                                    + (f'  ·  缺 {missing} 张预览，请重新扫描' if missing else ''))
            elif name == '重定位':
                if not self.stop.is_set():
                    self.catalog.relocate(*result)
                    self.status.setText('原片与全部虚拟副本已重定位，已保留显影记录')
            elif name == '导入':
                roots,states,counts,errors = result
                with self.catalog.db as db:
                    db.executemany('INSERT OR IGNORE INTO roots VALUES(?)',[(p,) for p in roots])
                message = '新增 {new}   已在库 {cached}   失败 {failed}'.format(**counts)
                if self.errors:
                    message = '导入中断：' + self.errors[0][:140]
                self.errors.extend(errors)
                self.diagnostics.setVisible(bool(self.errors))
                self.status.setText(('已停止  ·  ' if self.stop.is_set() else '导入完成  ·  ')+message)
            else:
                states = result
            if states:
                with self.catalog.db as db:
                    db.executemany('UPDATE files SET online=? WHERE revision=?',states)
            if name != '检查离线' or states:
                self._lists()
                self.reload()
        except InterruptedError:
            self.status.setText('已停止')
        except Exception as exc:
            self.status.setText(f'{name}失败：{str(exc)[:180]}')
        if self.pending:
            items, self.pending = self.pending, []
            if not self.stop.is_set():
                self.import_paths(items)

    def report(self):
        QMessageBox.information(self,'最近一次导入 · 前 12 条错误','\n'.join(self.errors))

    def create_album(self, smart):
        title = '存为智能收藏集' if smart else '新建收藏集'
        name,ok = QInputDialog.getText(self,title,'保存当前筛选（不限制原收藏集）' if smart else '收藏集名称（包含当前选择）')
        if not ok:
            return
        try:
            aid = self.catalog.album(name,self.rule() if smart else None)
            if not smart:
                self.catalog.membership(aid,self.selected(),True)
            self._lists()
            self.albums.setCurrentIndex(self.albums.findData(aid))
        except Exception as exc:
            self.status.setText('创建失败，名称需唯一：'+str(exc))

    def membership(self, add):
        rows = self.selected()
        if not rows:
            return self.status.setText('请先选择照片')
        aid = self.albums.currentData()
        if add:
            albums = {n:i for i,n in self.catalog.db.execute('SELECT id,name FROM albums WHERE rule IS NULL')}
            if not albums:
                return self.create_album(False)
            name,ok = QInputDialog.getItem(self,'加入收藏集',f'已选 {len(rows)} 张',list(albums),0,False)
            if not ok:
                return
            aid = albums[name]
        try:
            self.catalog.membership(aid,rows,add)
            self.reload()
            self.status.setText('已更新收藏集')
        except Exception as exc:
            self.status.setText(str(exc))

    def delete_album(self):
        aid = self.albums.currentData()
        if aid and QMessageBox.question(self,'删除收藏集','只删除该收藏集，不影响照片与显影。继续？',
                                       QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            with self.catalog.db as db:
                db.execute('DELETE FROM albums WHERE id=?',(aid,))
            self._lists()
            self.reset()

    def mark(self, field, value, mode='set', rows=None):
        direct = rows is None
        rows = self.selected() if direct else rows
        if not rows:
            return self.status.setText('请先选择要标记的照片')
        try:
            advance = self.advance.isChecked() and direct and len(rows)==1 and field!='tags'
            following = self.grid.currentIndex().row()+1
            next_id = self.model.rows[following]['id'] if advance and following<len(self.model.rows) else None
            self.catalog.mark(rows,field,value,mode)
            if field == 'stars' and getattr(self.host,'key',None) in {r['asset'] for r in rows}:
                self.host.s['rating'] = value
                self.host.sync()
            self.reload([next_id] if next_id else None)
            self.status.setText(f'已更新 {len(rows)} 张  ·  '+{'stars':f'{value} 星','label':'色标','flag':'旗标','tags':'关键词'}[field])
        except Exception as exc:
            self.status.setText('标记失败：'+str(exc))

    def show_group(self, key):
        rows = self.selected()
        if not rows or not rows[0][key] or (key=='digest' and rows[0]['copies']<2):
            return self.status.setText('当前照片没有对应分组')
        self.albums.blockSignals(True)
        self.albums.setCurrentIndex(0)
        self.albums.blockSignals(False)
        self._set_rule({key:rows[0][key]})

    def stack(self, clear):
        rows = self.selected()
        if not rows:
            return self.status.setText('请先选择照片')
        try:
            self.catalog.stack(rows,clear)
            self.reload()
            self.status.setText('已更新堆叠  ·  原片与副本共享堆叠')
        except Exception as exc:
            self.status.setText(str(exc))

    def bursts(self):
        seconds,ok = QInputDialog.getInt(self,'连拍堆叠','按当前结果中同目录、同相机的 EXIF 拍摄间隔（秒）分组，跳过已堆叠照片',2,0,300)
        if ok:
            count = self.catalog.bursts(self.model.rows,seconds)
            self.reload()
            self.status.setText(f'新增 {count} 个连拍堆叠  ·  无拍摄时间的照片不自动分组')

    def new_copy(self):
        rows = self.selected()
        if len(rows)!=1:
            return self.status.setText('请选择一张照片创建虚拟副本')
        title,ok = QInputDialog.getText(self,'虚拟副本','副本名称（只保存独立调整，不复制原片）',text='副本')
        if ok:
            try:
                pid = self.catalog.copy(rows[0],title)
                self.reload([pid])
                if not self.selected():
                    self.reset()
                    self.reload([pid])
                self.status.setText('已创建独立副本 · 双击显影；网格共用原片缩略图')
            except Exception as exc:
                self.status.setText('副本失败：'+str(exc))

    def sync_dialog(self):
        rows = self.selected()
        if len(rows)<2:
            return self.status.setText('请多选照片 · 当前红框照片作为调整来源')
        dlg = QDialog(self)
        dlg.setWindowTitle('同步显影调整')
        layout = QVBoxLayout(dlg)
        title = QLabel(f'来源：{caption(rows[0])}\n写入其余 {len(rows)-1} 张，包括勾选项中的默认值。')
        title.setTextFormat(Qt.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        boxes = []
        for i,(text,_,_) in enumerate(GROUPS):
            box = QCheckBox(text)
            box.setChecked(i in (0,1,2,3,4,7))
            boxes.append(box)
            layout.addWidget(box)
        actions = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        actions.accepted.connect(dlg.accept)
        actions.rejected.connect(dlg.reject)
        layout.addWidget(actions)
        if dlg.exec():
            self.sync_rows(rows,[i for i,box in enumerate(boxes) if box.isChecked()])
        dlg.deleteLater()

    def _sync_host(self, keys):
        h = self.host
        if getattr(h,'key',None) in keys:
            h.values,h.undo_stack,h.redo_stack,h.s['rating'],h.s['saved'] = h.store.read(h.key)
            h.original = False
            h.request()

    def sync_rows(self, rows, groups):
        try:
            changes = self.catalog.sync(rows[0],rows[1:],groups)
            if changes:
                self.changes = changes
                self.undo.setEnabled(True)
                self._sync_host(changes)
            self.status.setText(f'已同步 {len(changes)} 张，保留各自评级与历史')
        except Exception as exc:
            self.status.setText('同步失败：'+str(exc))

    def undo_sync(self):
        from batch import undo_batch
        try:
            restored = undo_batch(self.host.store,self.changes)
            self.status.setText(f'已撤销 {len(restored)} 张，保留后续改动 {len(self.changes)-len(restored)} 张')
            self.changes.clear()
            self.undo.setEnabled(False)
            self._sync_host(restored)
        except Exception as exc:
            self.status.setText('撤销失败：'+str(exc))

    def forget(self):
        rows = self.selected()
        if self.job or not rows:
            return self.status.setText('请在扫描结束后选择要移除的照片')
        msg = '将移除所选条目的图库标记和收藏关系。移除原片也会移除其所有虚拟副本。磁盘原片不变。继续？'
        if QMessageBox.question(self,'仅从图库移除',msg,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        with self.catalog.db as db:
            db.executemany('DELETE FROM files WHERE id=?',[(r['file'],) for r in rows if not r['variant']])
            db.executemany('DELETE FROM photos WHERE id=?',[(r['id'],) for r in rows if r['variant']])
        self.model.pixmaps.clear()
        self._lists()
        self.reload([])
        self.status.setText('已移除图库记录  ·  重新扫描目录时可能再次导入原片')

    def open_current(self):
        rows = self.selected()
        if rows:
            self.open_row(rows[0])
        else:
            self.status.setText('请选择要显影的照片')

    def _available(self, rows):
        for r in rows:
            try:
                if identity(Path(r['path'])) == r['revision']:
                    continue
            except OSError:
                pass
            self.status.setText('原片离线或已改变，请重定位：'+caption(r))
            self.refresh()
            return False
        return True

    def open_row(self, row):
        if not self._available([row]):
            jpeg=self.catalog.preview(row['file'])
            if not Path(row['path']).exists() and jpeg and hasattr(self.host,'openOffline') and QMessageBox.question(self,'原片离线','基于缓存预览继续编辑？\n调整保存在原片记录中，预览细节和颜色仅供参考。重新连接原片后可导出。',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                if self.host.openOffline(row,jpeg):self.hide()
            return
        if hasattr(self.host,'openVariant'):
            self.host.openVariant(row['path'],row['variant'])
        elif not row['variant']:
            self.host.openPath(row['path'])
        else:
            return self.status.setText('当前主窗口不支持虚拟副本')
        self.hide()

    def compare(self):
        rows = self.selected()
        if not 1<=len(rows)<=4:
            return self.status.setText('请选中 1–4 张照片进行对比')
        dialog = Comparison(self, rows)
        dialog.open()
        return dialog

    def send(self, tool):
        rows = self.selected()
        if not rows:
            return self.status.setText('请先选择照片')
        if self._available(rows):
            self.selection()
            self.host.openTool(tool)

    def keyPressEvent(self, event):
        if isinstance(self.focusWidget(),(QLineEdit,QPlainTextEdit)):
            return super().keyPressEvent(event)
        if event.modifiers() == Qt.NoModifier:
            key = event.key()
            if Qt.Key_0 <= key <= Qt.Key_5:
                return self.mark('stars',key-Qt.Key_0)
            if Qt.Key_6 <= key <= Qt.Key_9:
                return self.mark('label',key-Qt.Key_5)
            if key in (Qt.Key_P,Qt.Key_X,Qt.Key_U):
                return self.mark('flag',{Qt.Key_P:1,Qt.Key_X:-1,Qt.Key_U:0}[key])
            if key == Qt.Key_C:
                self.compare()
                return
            if key in (Qt.Key_Return,Qt.Key_Enter):
                return self.open_current()
        super().keyPressEvent(event)

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.stop.set()
        self.debounce.stop()
        for dlg in self.findChildren(Comparison):
            dlg.close()
        self.worker.shutdown(wait=True,cancel_futures=True)
        self.views.shutdown(wait=True,cancel_futures=True)
        self.model.replace([])
        self.model.pixmaps.clear()
        self.catalog.close()
