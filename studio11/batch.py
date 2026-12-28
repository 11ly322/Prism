"""Transactional film-only sync. Undo refuses to overwrite subsequent edits."""
import json
from library import valid_film


def apply_batch(store, keys, film):
    if not valid_film(film) or not film[0]:raise ValueError('请先选择胶片')
    if not store.db:raise ValueError('编辑库不可写')
    changes={}
    with store.db as db:
        db.execute('BEGIN IMMEDIATE')
        for key in dict.fromkeys(keys):
            values,undo,redo,stars,ok=store.read(key)
            if not ok:raise ValueError('目标存在未保存或异常记录，未写入本批次')
            new=values[:65]+tuple(film)+values[77:]
            if new==values:continue
            old=db.execute('SELECT recipe FROM edits WHERE asset=?',(key,)).fetchone()
            updated=json.dumps([new,(undo+[values])[-60:],[],stars],ensure_ascii=False)
            db.execute('INSERT OR REPLACE INTO edits VALUES (?,?)',(key,updated))
            changes[key]=(old[0] if old else None,updated)
    return changes


def undo_batch(store,changes):
    if not store.db or not changes:raise ValueError('没有可撤销的批次')
    restored=[]
    with store.db as db:
        db.execute('BEGIN IMMEDIATE')
        for key,(old,updated) in changes.items():
            current=db.execute('SELECT recipe FROM edits WHERE asset=?',(key,)).fetchone()
            if current!=(updated,) or key in store.cache:continue
            if old is None:db.execute('DELETE FROM edits WHERE asset=?',(key,))
            else:db.execute('UPDATE edits SET recipe=? WHERE asset=?',(old,key))
            restored.append(key)
    return restored
