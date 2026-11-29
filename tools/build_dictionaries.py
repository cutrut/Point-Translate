"""Build a lossless SQLite term store for the unmodified Yomitan engine.

python tools/build_dictionaries.py --downloads PATH [--download]
The bundled data is already built. Term-bank fields retain their original values;
an empty reading falls back to expression exactly as DictionaryImporter does.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sqlite3
import sys
import urllib.request
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cjk_words import flatten_definition


def build(downloads, output, download=False):
    sources = json.loads((ROOT / 'tools/dictionary_sources.json').read_text())
    downloads.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    temp = output / 'cjk.build.sqlite3'
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    db.executescript('''
        PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE terms(id INTEGER PRIMARY KEY, expression TEXT, reading TEXT,
            definition_id INTEGER, source TEXT, dictionary TEXT, language TEXT,
            definitionTags TEXT, rules TEXT, score REAL, sequence INTEGER, termTags TEXT);
        CREATE TABLE definitions(id INTEGER PRIMARY KEY, definition BLOB, glossary BLOB);
        CREATE TABLE dictionaries(title TEXT PRIMARY KEY, language TEXT, priority INTEGER, info TEXT);
        CREATE TABLE tagMeta(id INTEGER PRIMARY KEY, name TEXT, category TEXT,
            "order" REAL, notes TEXT, score REAL, dictionary TEXT);
        CREATE TABLE termMeta(id INTEGER PRIMARY KEY, expression TEXT, mode TEXT, data TEXT, dictionary TEXT);
    ''')
    definitions, metadata = {}, []
    for source in sources:
        path = downloads / source['file']
        if download and not path.exists():
            with urllib.request.urlopen(source['url'], timeout=90) as response, path.open('wb') as out:
                import shutil
                shutil.copyfileobj(response, out)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != source['sha256']:
            raise ValueError(f'Checksum mismatch: {path.name}')
        count = 0
        with zipfile.ZipFile(path) as archive:
            info = json.loads(archive.read('index.json'))
            title = info['title']
            if info.get('format') != 3:
                raise ValueError('Expected Yomitan v3 dictionary')
            db.execute('INSERT INTO dictionaries VALUES (?,?,?,?)',
                       (title, source['language'], source['priority'], json.dumps(info, ensure_ascii=False)))
            def banks(prefix):
                return sorted((n for n in archive.namelist() if re.fullmatch(prefix + r'_bank_\d+\.json', n)),
                              key=lambda n: int(n.removeprefix(prefix + '_bank_')[:-5]))
            for name in banks('term'):
                for term in json.loads(archive.read(name)):
                    expression, reading, tags, rules, score, glossary, sequence, term_tags = term
                    reading = reading or expression
                    raw = json.dumps(glossary, ensure_ascii=False, separators=(',', ':')).encode('utf8')
                    signature = hashlib.sha256(raw).digest()
                    definition_id = definitions.get(signature)
                    if definition_id is None:
                        text = re.sub(r'\n\s*\n+', '\n', flatten_definition(glossary)).strip()
                        definition_id = db.execute('INSERT INTO definitions(definition,glossary) VALUES (?,?)',
                            (zlib.compress(text.encode('utf8')), zlib.compress(raw))).lastrowid
                        definitions[signature] = definition_id
                    db.execute('INSERT INTO terms(expression,reading,definition_id,source,dictionary,language,'
                               'definitionTags,rules,score,sequence,termTags) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                               (expression, reading, definition_id, source['title'], title, source['language'],
                                tags, rules, score, sequence, term_tags))
                    count += 1
                db.commit()
            for name in banks('tag'):
                for row in json.loads(archive.read(name)):
                    db.execute('INSERT INTO tagMeta(name,category,"order",notes,score,dictionary) VALUES (?,?,?,?,?,?)',
                               (*row, title))
            for name in banks('term_meta'):
                for expression, mode, data in json.loads(archive.read(name)):
                    db.execute('INSERT INTO termMeta(expression,mode,data,dictionary) VALUES (?,?,?,?)',
                               (expression, mode, json.dumps(data, ensure_ascii=False), title))
        db.commit()
        metadata.append(dict(source, terms=count, yomitan_index=info))
        print(source['title'], count, 'unmodified term rows', flush=True)
    db.executescript('''
        CREATE INDEX term_expression ON terms(expression);
        CREATE INDEX term_reading ON terms(reading);
        CREATE INDEX term_sequence ON terms(sequence);
        CREATE INDEX tag_name ON tagMeta(name);
        CREATE INDEX term_meta_expression ON termMeta(expression);
        PRAGMA user_version=2;
    ''')
    assert db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
    db.close()
    temp.replace(output / 'cjk.sqlite3')
    path = output / 'cjk.sqlite3'
    manifest = {'built_at': datetime.now(timezone.utc).isoformat(), 'schema': 2, 'sources': metadata,
                'engine': 'unmodified Yomitan Translator, original DictionaryDatabase query/conversion methods',
                'definition_storage': 'deduplicated zlib UTF-8 text and lossless glossary JSON',
                'built_files': {'cjk.sqlite3': {'bytes': path.stat().st_size,
                    'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}}}
    (output / 'dictionary-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print('cjk.sqlite3', path.stat().st_size, 'bytes', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--downloads', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'data')
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    build(args.downloads, args.output, args.download)
