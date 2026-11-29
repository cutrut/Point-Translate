"""Build independent IndexedDB test data directly from pinned original ZIPs.

First: node tests/engine_parity.mjs --keys /tmp/engine-keys.json
Then: python tools/build_reference_fixture.py --downloads PATH --keys PATH
"""
import argparse
import gzip
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(downloads, key_path, extra_keys=None):
    keys = {key: set(value) for key, value in json.loads(key_path.read_text()).items()}
    if extra_keys:
        for key, value in extra_keys.items():
            keys[key].update(value)
    additional = {key: set() for key in keys}
    fixture = {'terms': [], 'tagMeta': [], 'termMeta': [], 'dictionaries': []}
    term_id = 0
    for source in json.loads((ROOT / 'tools/dictionary_sources.json').read_text()):
        path = downloads / source['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source['sha256']
        with zipfile.ZipFile(path) as archive:
            info = json.loads(archive.read('index.json'))
            fixture['dictionaries'].append(info)
            title = info['title']
            for name in sorted(archive.namelist(), key=lambda n: int(m.group(1)) if (m := re.search(r'_(\d+)\.json$', n)) else 0):
                if re.fullmatch(r'term_bank_\d+\.json', name):
                    for expression, reading, tags, rules, score, glossary, sequence, term_tags in json.loads(archive.read(name)):
                        term_id += 1
                        reading = reading or expression
                        if expression in keys[source['language']] or reading in keys[source['language']]:
                            fixture['terms'].append(dict(id=term_id, expression=expression, reading=reading,
                                definitionTags=tags, rules=rules, score=score, glossary=glossary,
                                sequence=sequence, termTags=term_tags, dictionary=title))
                            for definition in glossary:
                                if isinstance(definition, list) and definition and isinstance(definition[0],str):
                                    additional[source['language']].add(definition[0])
                elif re.fullmatch(r'tag_bank_\d+\.json', name):
                    for tag, category, order, notes, score in json.loads(archive.read(name)):
                        fixture['tagMeta'].append(dict(name=tag, category=category, order=order, notes=notes, score=score, dictionary=title))
                elif re.fullmatch(r'term_meta_bank_\d+\.json', name):
                    for expression, mode, data in json.loads(archive.read(name)):
                        fixture['termMeta'].append(dict(expression=expression, mode=mode, data=data, dictionary=title))
    if extra_keys is None and any(additional.values()):
        # Yomitan performs a second, dictionary-provided form-of lookup after
        # algorithmic deinflection. Seed those targets independently as well.
        return build(downloads, key_path, additional)
    destination = ROOT / 'tests/reference-dictionary.json.gz'
    with gzip.GzipFile(destination, 'wb', mtime=0) as out:
        out.write(json.dumps(fixture, ensure_ascii=False, separators=(',', ':')).encode('utf8'))
    print('Independent reference rows:', {key: len(value) for key, value in fixture.items()}, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--downloads', required=True, type=Path)
    parser.add_argument('--keys', required=True, type=Path)
    args = parser.parse_args()
    build(args.downloads, args.keys)
