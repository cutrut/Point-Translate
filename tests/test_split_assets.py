"""Exercise split resources, verified recovery and real dictionary installation."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from bundled_data import ensure_dictionary
from split_assets import asset_path, has_asset, iter_asset, split_manifest, resolve_node
from tools.split_large_files import split_large_files


class SplitAssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='Point dữ liệu 日本 & ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'source'
        (self.root / 'data').mkdir(parents=True)
        self.cache = Path(self.temp.name) / 'cache'
        self.original = b'SQLite format 3\0' + bytes(range(256)) * 9
        (self.root / 'data/cjk.sqlite3').write_bytes(self.original)
        split_large_files(self.root, 512)

    def test_original_bytes_are_identical_and_second_split_changes_nothing(self):
        self.assertFalse((self.root / 'data/cjk.sqlite3').exists())
        self.assertTrue(has_asset('data/cjk.sqlite3', self.root))
        self.assertEqual(b''.join(iter_asset('data/cjk.sqlite3', self.root)), self.original)
        record = split_manifest(self.root)['assets']['data/cjk.sqlite3']
        self.assertEqual(record['sha256'], hashlib.sha256(self.original).hexdigest())
        self.assertTrue(all(part['bytes'] <= 512 for part in record['parts']))
        before = (self.root / 'split-assets.json').read_bytes()
        split_large_files(self.root, 512)
        self.assertEqual((self.root / 'split-assets.json').read_bytes(), before)

    def test_cache_is_outside_source_and_valid_cached_file_is_reused(self):
        path = asset_path('data/cjk.sqlite3', self.root, self.cache)
        self.assertFalse(path.is_relative_to(self.root))
        self.assertEqual(path.read_bytes(), self.original)
        with mock.patch('split_assets.iter_asset', side_effect=AssertionError('must reuse cache')):
            self.assertEqual(asset_path('data/cjk.sqlite3', self.root, self.cache), path)
        path.write_bytes(b'x' * len(self.original))
        self.assertEqual(asset_path('data/cjk.sqlite3', self.root, self.cache).read_bytes(), self.original)

    def test_missing_middle_part_never_publishes_partial_cache(self):
        (self.root / 'data/cjk.sqlite3.part002').unlink()
        with self.assertRaisesRegex(FileNotFoundError, 'part002'):
            asset_path('data/cjk.sqlite3', self.root, self.cache)
        self.assertEqual(list(self.cache.rglob('.asset-*')), [])
        self.assertEqual(list(self.cache.rglob('cjk.sqlite3')), [])

    def test_corrupt_same_size_part_preserves_existing_cache_on_failed_repair(self):
        path = asset_path('data/cjk.sqlite3', self.root, self.cache)
        path.write_bytes(b'previous cached data')
        part = self.root / 'data/cjk.sqlite3.part002'
        part.write_bytes(b'!' * part.stat().st_size)
        with self.assertRaisesRegex(ValueError, 'checksum'):
            asset_path('data/cjk.sqlite3', self.root, self.cache)
        self.assertEqual(path.read_bytes(), b'previous cached data')
        self.assertEqual(list(self.cache.rglob('.asset-*')), [])

    def test_truncated_part_is_reported_with_exact_filename(self):
        (self.root / 'data/cjk.sqlite3.part002').write_bytes(b'short')
        with self.assertRaisesRegex(ValueError, 'size mismatch: data/cjk.sqlite3.part002'):
            b''.join(iter_asset('data/cjk.sqlite3', self.root))

    def test_reordered_complete_parts_fail_whole_file_checksum(self):
        path = self.root / 'split-assets.json'
        manifest = split_manifest(self.root)
        parts = manifest['assets']['data/cjk.sqlite3']['parts']
        parts[0], parts[-1] = parts[-1], parts[0]
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'checksum mismatch: data/cjk.sqlite3'):
            b''.join(iter_asset('data/cjk.sqlite3', self.root))

    def test_manifest_cannot_read_outside_source(self):
        path = self.root / 'split-assets.json'
        manifest = split_manifest(self.root)
        manifest['assets']['data/cjk.sqlite3']['parts'][0]['path'] = '../private.txt'
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'Invalid split asset path'):
            b''.join(iter_asset('data/cjk.sqlite3', self.root))

    def test_dictionary_installs_from_parts_without_changing_user_data(self):
        dictionary_manifest = {'built_files': {'cjk.sqlite3': {
            'sha256': hashlib.sha256(self.original).hexdigest(), 'bytes': len(self.original)}}}
        (self.root / 'data/dictionary-manifest.json').write_text(json.dumps(dictionary_manifest))
        user = Path(self.temp.name) / 'user'
        user.mkdir()
        (user / 'custom.sqlite3').write_bytes(b'custom data')
        target = ensure_dictionary(self.root, user)
        self.assertEqual(target.read_bytes(), self.original)
        self.assertEqual((user / 'custom.sqlite3').read_bytes(), b'custom data')
        self.assertFalse((self.root / 'data/cjk.sqlite3').exists())
        with mock.patch('bundled_data.iter_asset', side_effect=AssertionError('must reuse installed dictionary')):
            self.assertEqual(ensure_dictionary(self.root, user), target)

    def test_bad_split_dictionary_keeps_previous_installed_database(self):
        manifest = {'built_files': {'cjk.sqlite3': hashlib.sha256(self.original).hexdigest()}}
        (self.root / 'data/dictionary-manifest.json').write_text(json.dumps(manifest))
        user = Path(self.temp.name) / 'user'
        user.mkdir()
        target = user / 'cjk.sqlite3'
        target.write_bytes(b'working user database')
        (self.root / 'data/cjk.sqlite3.part003').unlink()
        with self.assertRaisesRegex(FileNotFoundError, 'part003'):
            ensure_dictionary(self.root, user)
        self.assertEqual(target.read_bytes(), b'working user database')
        self.assertEqual(list(user.glob('.dictionary-*')), [])

    def test_windows_node_resolves_from_parts_with_no_system_node(self):
        runtime = self.root / 'runtime'
        runtime.mkdir()
        content = b'MZ' + b'Windows runtime example' * 100
        (runtime / 'node.exe').write_bytes(content)
        split_large_files(self.root, 512)
        with mock.patch('split_assets.os.name', 'nt'), mock.patch('split_assets.shutil.which', return_value=None), \
             mock.patch('split_assets.asset_path', wraps=lambda name, bundle: asset_path(name, bundle, self.cache)):
            # pathlib.Path chooses its host implementation dynamically; keep POSIX paths
            # while simulating the Windows runtime choice only.
            with mock.patch('split_assets.Path', type(self.root)):
                path = resolve_node(self.root)
        self.assertEqual(path.read_bytes(), content)

    def test_unsplit_resources_remain_supported(self):
        (self.root / 'data/small.bin').write_bytes(b'original small resource')
        self.assertEqual(asset_path('data/small.bin', self.root, self.cache), self.root / 'data/small.bin')
        self.assertEqual(b''.join(iter_asset('data/small.bin', self.root)), b'original small resource')


if __name__ == '__main__':
    unittest.main()
