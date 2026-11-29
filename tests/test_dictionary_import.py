"""Real ZIP-to-SQLite import, worker reload and transactional rollback."""
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

from cjk_words import WordDictionary
from app_paths import DATA_DIR
from bundled_data import ensure_dictionary
from dictionary_importer import CustomDictionaryStore, DictionaryImportError, ImportCancelled, CUSTOM_ID_BASE

ROOT = Path(__file__).resolve().parent.parent


def archive(path, title='Local test dictionary', language='ja', bad_second_row=False):
    rows = [['量子茶会', 'りょうしちゃかい', '', '', 1, ['A locally imported quantum tea party.'], 1, '']]
    if bad_second_row:
        rows.append(['broken row'])
    with zipfile.ZipFile(path, 'w') as output:
        output.writestr('index.json', json.dumps({'title': title, 'format': 3, 'revision': 'test-1',
                                                'sourceLanguage': language}))
        output.writestr('term_bank_1.json', json.dumps(rows, ensure_ascii=False))
        output.writestr('term_meta_bank_1.json', json.dumps([['量子茶会', 'freq', 123]]))
        output.writestr('kanji_bank_1.json', json.dumps([
            ['量', 'リョウ', 'はか.る', '', ['quantity; quantum'], {}]], ensure_ascii=False))
    return path


class DictionaryImportTests(unittest.TestCase):
    def test_real_worker_applies_import_immediately_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory(prefix='Point translate 日本 & ', dir=ROOT.parent) as directory:
            data = Path(directory)
            source = ensure_dictionary()
            try:
                os.link(source, data / 'cjk.sqlite3')
            except OSError:
                shutil.copyfile(source, data / 'cjk.sqlite3')
            (data / 'dictionary-manifest.json').write_bytes((ROOT / 'data/dictionary-manifest.json').read_bytes())
            path = archive(data / 'extra dictionary.zip')
            book = WordDictionary(data)
            try:
                imported = book.import_dictionary(path, 'ja', priority=True)
                self.assertEqual(imported['terms'], 1)
                self.assertEqual(imported['term_meta'], 1)
                self.assertEqual(imported['kanji'], 1)
                self.assertFalse(imported.get('restart_required'))
                result = book.lookup('量子茶会', 'ja')
                self.assertEqual(result['originalTextLength'], 4)
                self.assertGreaterEqual(result['entries'][0]['id'], CUSTOM_ID_BASE)
                details = book.details('量子茶会', 'ja')
                self.assertIn('quantum tea party', details)
                self.assertIn('quantity; quantum', details)
                self.assertIn('123', details)
                self.assertTrue(any(row['title'] == imported['title'] and row['custom']
                                    for row in book.inventory()))
                with self.assertRaises(DictionaryImportError):
                    book.import_dictionary(path, 'ja')
            finally:
                book.close()

    def test_bad_later_row_rolls_back_whole_dictionary(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            store = CustomDictionaryStore(data)
            with self.assertRaises(DictionaryImportError):
                store.import_zip(archive(data / 'bad.zip', bad_second_row=True), 'ja')
            self.assertEqual(store.inventory(), [])
            with sqlite3.connect(store.path) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM terms').fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT count(*) FROM dictionaries').fetchone()[0], 0)

    def test_cancelled_and_wrong_language_imports_preserve_installed_data(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            store = CustomDictionaryStore(data)
            store.import_zip(archive(data / 'good.zip'), 'ja')
            before = store.inventory()
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(ImportCancelled):
                store.import_zip(data / 'good.zip', 'ja', cancel=cancel)
            with self.assertRaises(DictionaryImportError):
                store.import_zip(archive(data / 'wrong.zip', title='Wrong language'), 'zh')
            self.assertEqual(store.inventory(), before)
