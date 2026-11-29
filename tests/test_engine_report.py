"""Exercise the real Python -> JSON pipe -> original JS -> SQLite path."""
import json
import unittest
from pathlib import Path
from cjk_words import WordDictionary


class WorkerParityTests(unittest.TestCase):
    def test_pipe_results_match_independent_indexeddb_report(self):
        path = Path(__file__).with_name('engine-parity-results.json')
        report = json.loads(path.read_text(encoding='utf8'))
        self.assertEqual(report['mismatches'], 0)
        book = WordDictionary()
        try:
            for case in report['results']:
                with self.subTest(cursor=case['id']):
                    result = book.lookup(case['text'], case['language'])
                    self.assertEqual(result['originalTextLength'], case['length'])
                    actual = [{'id': entry['id'], 'term': entry['headwords'][0]['term'],
                               'reading': entry['headwords'][0]['reading'],
                               'sources': entry['headwords'][0]['sources']}
                              for entry in result['entries'][:5]]
                    self.assertEqual(actual, case['candidates'])
        finally:
            book.close()


if __name__ == '__main__':
    unittest.main()
