"""Transactional imports of Yomitan v3 ZIPs into a separate user dictionary.

The bundled, checksum-verified database remains read-only. No ZIP members are
extracted or executed; text, structured glossaries and metadata stay in SQLite.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
import zipfile
import zlib
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from ui_i18n import tr


CUSTOM_ID_BASE = 1_000_000_000_000  # Distinct from bundled IDs; safe in JavaScript.
CUSTOM_FILE = 'custom.sqlite3'
LANGUAGE_NAMES = {'ja': 'Japanese', 'zh': 'Chinese', 'ko': 'Korean'}
MAX_BANK_BYTES = 256 * 1024**2
_BANK = re.compile(r'(term|term_meta|kanji|kanji_meta|tag)_bank_\d+\.json')
SCHEMA = '''
    CREATE TABLE IF NOT EXISTS terms(id INTEGER PRIMARY KEY, expression TEXT, reading TEXT,
        definition_id INTEGER, source TEXT, dictionary TEXT, language TEXT,
        definitionTags TEXT, rules TEXT, score REAL, sequence INTEGER, termTags TEXT);
    CREATE TABLE IF NOT EXISTS definitions(id INTEGER PRIMARY KEY, definition BLOB, glossary BLOB,
        signature BLOB UNIQUE);
    CREATE TABLE IF NOT EXISTS dictionaries(title TEXT PRIMARY KEY, language TEXT, priority INTEGER, info TEXT);
    CREATE TABLE IF NOT EXISTS tagMeta(id INTEGER PRIMARY KEY, name TEXT, category TEXT,
        "order" REAL, notes TEXT, score REAL, dictionary TEXT);
    CREATE TABLE IF NOT EXISTS termMeta(id INTEGER PRIMARY KEY, expression TEXT, mode TEXT, data TEXT, dictionary TEXT);
    CREATE TABLE IF NOT EXISTS kanji(id INTEGER PRIMARY KEY, character TEXT, onyomi TEXT, kunyomi TEXT,
        tags TEXT, meanings TEXT, stats TEXT, dictionary TEXT);
    CREATE TABLE IF NOT EXISTS kanjiMeta(id INTEGER PRIMARY KEY, character TEXT, mode TEXT, data TEXT, dictionary TEXT);
    CREATE TABLE IF NOT EXISTS imports(title TEXT PRIMARY KEY, metadata TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS term_expression ON terms(expression);
    CREATE INDEX IF NOT EXISTS term_reading ON terms(reading);
    CREATE INDEX IF NOT EXISTS term_sequence ON terms(sequence);
    CREATE INDEX IF NOT EXISTS tag_name ON tagMeta(name);
    CREATE INDEX IF NOT EXISTS term_meta_expression ON termMeta(expression);
    CREATE INDEX IF NOT EXISTS kanji_character ON kanji(character);
    CREATE INDEX IF NOT EXISTS kanji_meta_character ON kanjiMeta(character);
    PRAGMA user_version=3;
'''


class DictionaryImportError(ValueError):
    pass


class ImportCancelled(DictionaryImportError):
    pass


@dataclass(frozen=True)
class DictionaryArchive:
    index: dict
    banks: tuple
    language: str
    has_media: bool

    @property
    def title(self):
        return self.index['title']


def _read_json(archive, member):
    if member.file_size > MAX_BANK_BYTES:
        raise DictionaryImportError(f'{member.filename}: one JSON file exceeds 256 MiB; split the term banks.')
    try:
        def invalid_number(value):
            raise ValueError(f'Invalid JSON value: {value}')
        return json.loads(archive.read(member).decode('utf-8-sig'), parse_constant=invalid_number)
    except (ValueError, UnicodeError, RuntimeError, zipfile.BadZipFile) as error:
        raise DictionaryImportError(f'{member.filename}: cannot read JSON in ZIP ({error}).') from error


def _inspect(archive):
    members = [item for item in archive.infolist() if not item.is_dir()
               and not item.filename.startswith('__MACOSX/')]
    indexes = [item for item in members if PurePosixPath(item.filename).name == 'index.json']
    if len(indexes) != 1:
        raise DictionaryImportError('The ZIP must contain exactly one Yomitan dictionary index.json.')
    index_member = indexes[0]
    prefix = index_member.filename[:-len('index.json')]
    index = _read_json(archive, index_member)
    if not isinstance(index, dict) or not isinstance(index.get('title'), str) or not index['title'].strip():
        raise DictionaryImportError('index.json is missing a valid dictionary title.')
    if type(index.get('format', index.get('version'))) is not int or index.get('format', index.get('version')) != 3:
        raise DictionaryImportError('Only Yomitan/Yomichan v3 ZIPs are supported (format or version = 3).')
    if not isinstance(index.get('revision'), str):
        raise DictionaryImportError('index.json is missing a string revision.')
    language = index.get('sourceLanguage', '')
    language = {'jpn': 'ja', 'kor': 'ko', 'zho': 'zh', 'cmn': 'zh'}.get(language, language)
    if language and language not in LANGUAGE_NAMES:
        raise DictionaryImportError(f'Source language {language!r} is unsupported; choose Japanese, Chinese or Korean.')
    banks, seen, has_media = [], set(), False
    for member in members:
        if not member.filename.startswith(prefix):
            continue
        name = member.filename[len(prefix):]
        match = _BANK.fullmatch(name)
        if match:
            if name in seen:
                raise DictionaryImportError(f'Duplicate bank in ZIP: {name}.')
            if member.file_size > MAX_BANK_BYTES:
                raise DictionaryImportError(f'{name}: one JSON file exceeds 256 MiB.')
            seen.add(name)
            banks.append((member.filename, match[1], member.file_size))
        elif PurePosixPath(name).suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.svg', '.mp3', '.ogg', '.wav'):
            has_media = True
    if not banks:
        raise DictionaryImportError('No term_bank, term_meta_bank, kanji_bank or tag_bank found in ZIP.')
    # Preserve ZIP directory order, matching the original importer tie-breaking.
    return DictionaryArchive(index, tuple(banks), language, has_media)


def inspect_dictionary(path):
    try:
        with zipfile.ZipFile(path) as archive:
            return _inspect(archive)
    except (zipfile.BadZipFile, OSError) as error:
        raise DictionaryImportError(f'Cannot open dictionary ZIP: {error}') from error


def _string(value, label, *, nullable=False):
    if nullable and value is None:
        return
    if not isinstance(value, str):
        raise DictionaryImportError(f'{label} must be a string.')


def _number(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise DictionaryImportError(f'{label} must be a finite number.')


class CustomDictionaryStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / CUSTOM_FILE
        self._lock = threading.Lock()
        self.directory.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=15)) as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, 3):
                raise DictionaryImportError('The custom dictionary database version is unsupported.')
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)

    def inventory(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            return [json.loads(row[0]) for row in db.execute('SELECT metadata FROM imports ORDER BY rowid')]

    def import_zip(self, path, language, *, priority=False, progress=None, cancel=None):
        if language not in LANGUAGE_NAMES:
            raise DictionaryImportError('Choose Japanese, Chinese or Korean before importing.')
        path = Path(path)
        cancel = cancel or threading.Event()
        progress = progress or (lambda percent, message: None)

        def check_cancel():
            if cancel.is_set():
                raise ImportCancelled(tr('import_cancelled'))

        check_cancel()
        try:
            archive = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as error:
            raise DictionaryImportError(f'Cannot open dictionary ZIP: {error}') from error
        with self._lock, archive:
            package = _inspect(archive)
            if package.language and package.language != language:
                raise DictionaryImportError(f'This ZIP declares {LANGUAGE_NAMES[package.language]}; choose the matching language.')
            title = package.title
            base = self.directory/'cjk.sqlite3'
            if base.exists():
                with closing(sqlite3.connect(base.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                    if db.execute('SELECT 1 FROM dictionaries WHERE title=?', (title,)).fetchone():
                        raise DictionaryImportError(f'“{title}” is already bundled; duplicate imports are rejected.')
            progress(0, tr('progress_checking', file=path.name))
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024**2), b''):
                    check_cancel()
                    digest.update(chunk)
            with closing(sqlite3.connect(self.path, timeout=15)) as db:
                db.execute('PRAGMA synchronous=NORMAL')
                db.execute('BEGIN IMMEDIATE')
                try:
                    if db.execute('SELECT 1 FROM dictionaries WHERE title=?', (title,)).fetchone():
                        raise DictionaryImportError(f'“{title}” is already installed; duplicate imports are rejected.')
                    ids = {table: max(CUSTOM_ID_BASE-1, db.execute(f'SELECT coalesce(max(id),0) FROM {table}').fetchone()[0])
                           for table in ('terms', 'definitions', 'tagMeta', 'termMeta', 'kanji', 'kanjiMeta')}
                    score = 20000 if priority else 0
                    db.execute('INSERT INTO dictionaries VALUES (?,?,?,?)',
                               (title, language, score, json.dumps(package.index, ensure_ascii=False)))
                    counts = dict(terms=0, term_meta=0, kanji=0, kanji_meta=0, tags=0)
                    total_bytes = sum(size for _, _, size in package.banks) or 1
                    done_bytes = 0
                    for name, kind, size in package.banks:
                        check_cancel()
                        rows = _read_json(archive, archive.getinfo(name))
                        if not isinstance(rows, list):
                            raise DictionaryImportError(f'{name}: a bank must be a JSON array.')
                        for number, row in enumerate(rows, 1):
                            check_cancel()
                            try:
                                self._insert_row(db, ids, counts, kind, row, title, language)
                            except (DictionaryImportError, TypeError, ValueError, OverflowError) as error:
                                raise DictionaryImportError(f'{name}, row {number}: {error}') from error
                            if number % 500 == 0:
                                percent = 5 + 90*(done_bytes+size*number/max(1, len(rows)))/total_bytes
                                progress(percent, tr('progress_importing', title=title, count=sum(counts.values())))
                        done_bytes += size
                        progress(5+90*done_bytes/total_bytes, tr('progress_read', file=name, count=sum(counts.values())))
                    if not sum(counts.values()):
                        raise DictionaryImportError('The dictionary is empty; no entries were imported.')
                    check_cancel()
                    metadata = dict(title=title, language=language, revision=package.index['revision'],
                        file=path.name, sha256=digest.hexdigest(), custom=True, priority=score,
                        imported_at=datetime.now(timezone.utc).isoformat(), has_media=package.has_media,
                        yomitan_index=package.index, **counts)
                    db.execute('INSERT INTO imports VALUES (?,?)', (title, json.dumps(metadata, ensure_ascii=False)))
                    check_cancel()
                    db.commit()
                except BaseException:
                    db.rollback()
                    raise
        return metadata

    @staticmethod
    def _insert_row(db, ids, counts, kind, row, title, language):
        def next_id(table):
            ids[table] += 1
            return ids[table]

        if not isinstance(row, list):
            raise DictionaryImportError('Each entry must be an array.')
        if kind == 'term':
            if len(row) != 8:
                raise DictionaryImportError('A v3 term entry must have 8 fields.')
            expression, reading, tags, rules, score, glossary, sequence, term_tags = row
            for value, name in ((expression, 'expression'), (reading, 'reading'), (rules, 'rules'), (term_tags, 'termTags')):
                _string(value, name)
            _string(tags, 'definitionTags', nullable=True)
            _number(score, 'score')
            if not expression or not isinstance(glossary, list) or type(sequence) is not int:
                raise DictionaryImportError('expression must not be empty; glossary must be an array and sequence must be an integer.')
            raw = json.dumps(glossary, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            signature = hashlib.sha256(raw.encode('utf8')).digest()
            found = db.execute('SELECT id FROM definitions WHERE signature=?', (signature,)).fetchone()
            if found:
                definition_id = found[0]
            else:
                from cjk_words import flatten_definition
                definition_id = next_id('definitions')
                text = re.sub(r'\n\s*\n+', '\n', flatten_definition(glossary)).strip()
                db.execute('INSERT INTO definitions VALUES (?,?,?,?)',
                           (definition_id, zlib.compress(text.encode('utf8')), zlib.compress(raw.encode('utf8')), signature))
            db.execute('INSERT INTO terms VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (next_id('terms'), expression, reading or expression, definition_id, title, title,
                        language, tags, rules, score, sequence, term_tags))
            counts['terms'] += 1
        elif kind in ('term_meta', 'kanji_meta'):
            if len(row) != 3:
                raise DictionaryImportError('A metadata entry must have 3 fields.')
            expression, mode, data = row
            _string(expression, 'expression'); _string(mode, 'mode')
            table, field = ('termMeta', 'expression') if kind == 'term_meta' else ('kanjiMeta', 'character')
            db.execute(f'INSERT INTO {table}(id,{field},mode,data,dictionary) VALUES (?,?,?,?,?)',
                       (next_id(table), expression, mode, json.dumps(data, ensure_ascii=False, allow_nan=False), title))
            counts[kind] += 1
        elif kind == 'tag':
            if len(row) != 5:
                raise DictionaryImportError('A tag entry must have 5 fields.')
            name, category, order, notes, score = row
            _string(name, 'name'); _string(category, 'category'); _string(notes, 'notes')
            _number(order, 'order'); _number(score, 'score')
            db.execute('INSERT INTO tagMeta VALUES (?,?,?,?,?,?,?)',
                       (next_id('tagMeta'), name, category, order, notes, score, title))
            counts['tags'] += 1
        elif kind == 'kanji':
            if len(row) != 6:
                raise DictionaryImportError('A v3 Han-character entry must have 6 fields.')
            character, onyomi, kunyomi, tags, meanings, stats = row
            for value, name in ((character, 'character'), (onyomi, 'onyomi'), (kunyomi, 'kunyomi'), (tags, 'tags')):
                _string(value, name)
            if not isinstance(meanings, list) or not all(isinstance(x, str) for x in meanings) or not isinstance(stats, dict):
                raise DictionaryImportError('meanings must be an array of strings; stats must be an object.')
            db.execute('INSERT INTO kanji VALUES (?,?,?,?,?,?,?,?)',
                       (next_id('kanji'), character, onyomi, kunyomi, tags,
                        json.dumps(meanings, ensure_ascii=False), json.dumps(stats, ensure_ascii=False, allow_nan=False), title))
            counts['kanji'] += 1
