"""Remove a bundled dictionary and unreachable definitions, preserving other row IDs."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3


def digest(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024**2),b''):result.update(block)
    return result.hexdigest()


def remove_dictionary(database, manifest, title):
    before_bytes=database.stat().st_size
    db=sqlite3.connect(database)
    db.executescript('PRAGMA secure_delete=ON; PRAGMA temp_store=MEMORY; PRAGMA cache_size=-65536;')
    counts=dict(db.execute('SELECT dictionary,COUNT(*) FROM terms GROUP BY dictionary'))
    removed={}
    for table, in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        columns={row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
        if 'dictionary' in columns:
            removed[table]=db.execute(f'DELETE FROM "{table}" WHERE dictionary=?',(title,)).rowcount
    removed['dictionaries']=db.execute('DELETE FROM dictionaries WHERE title=?',(title,)).rowcount
    removed['definitions']=db.execute('DELETE FROM definitions WHERE id NOT IN (SELECT definition_id FROM terms)').rowcount
    db.commit()
    expected={name:count for name,count in counts.items() if name!=title}
    assert dict(db.execute('SELECT dictionary,COUNT(*) FROM terms GROUP BY dictionary'))==expected
    assert db.execute('SELECT COUNT(*) FROM terms t LEFT JOIN definitions d ON d.id=t.definition_id WHERE d.id IS NULL').fetchone()[0]==0
    print('Removed',removed,flush=True)
    db.execute('VACUUM')
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    db.close()
    metadata=json.loads(manifest.read_text(encoding='utf-8'))
    metadata['sources']=[item for item in metadata['sources'] if item['yomitan_index']['title']!=title]
    sha=digest(database)
    metadata['built_files']['cjk.sqlite3']={'bytes':database.stat().st_size,'sha256':sha}
    manifest.write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return {'removed_dictionary':title,'removed':removed,'retained_terms':expected,
            'bytes_before':before_bytes,'bytes_after':database.stat().st_size,'sha256':sha}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--title',required=True)
    p.add_argument('--report',type=Path)
    a=p.parse_args();report=remove_dictionary(a.database,a.manifest,a.title)
    if a.report:a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
