import hashlib
import json
import lzma
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from bundled_data import ensure_dictionary


class BundledDataTests(unittest.TestCase):
    def fixture(self,base):
        bundle=base/'bundled';data=bundle/'data';data.mkdir(parents=True)
        content=b'SQLite format 3\0'+b'example offline dictionary'*100
        (data/'cjk.sqlite3.xz').write_bytes(lzma.compress(content))
        (data/'dictionary-manifest.json').write_text(json.dumps({'built_files':{
            'cjk.sqlite3':hashlib.sha256(content).hexdigest()}}))
        return bundle,base/'user',content

    def test_first_launch_extracts_verified_data_and_preserves_user_dictionary(self):
        with tempfile.TemporaryDirectory(prefix='Point dữ liệu & ') as name:
            bundle,user,content=self.fixture(Path(name));user.mkdir()
            (user/'custom.sqlite3').write_bytes(b'user data')
            path=ensure_dictionary(bundle,user)
            self.assertEqual(path.read_bytes(),content)
            self.assertEqual((user/'custom.sqlite3').read_bytes(),b'user data')
            self.assertTrue((user/'dictionary-manifest.json').is_file())
            with mock.patch('bundled_data.lzma.open',side_effect=AssertionError('cache was re-expanded')):
                self.assertEqual(ensure_dictionary(bundle,user),path)

    def test_bad_download_never_overwrites_existing_data(self):
        with tempfile.TemporaryDirectory() as name:
            bundle,user,content=self.fixture(Path(name));user.mkdir()
            target=user/'cjk.sqlite3';target.write_bytes(b'previous working version')
            (bundle/'data/cjk.sqlite3.xz').write_bytes(lzma.compress(content+b'corrupt'))
            with self.assertRaisesRegex(ValueError,'checksum'):ensure_dictionary(bundle,user)
            self.assertEqual(target.read_bytes(),b'previous working version')
            self.assertFalse((user/'bundled-dictionary-version.json').exists())
            self.assertEqual(list(user.glob('.dictionary-*')),[])

    def test_incomplete_cache_is_repaired_and_raw_source_mode_is_supported(self):
        with tempfile.TemporaryDirectory() as name:
            bundle,user,content=self.fixture(Path(name))
            ensure_dictionary(bundle,user)
            (user/'cjk.sqlite3').write_bytes(b'broken')
            self.assertEqual(ensure_dictionary(bundle,user).read_bytes(),content)
            (bundle/'data/cjk.sqlite3.xz').unlink()
            (bundle/'data/cjk.sqlite3').write_bytes(content)
            self.assertEqual(ensure_dictionary(bundle,bundle/'data').read_bytes(),content)
            self.assertEqual(ensure_dictionary(bundle,bundle/'data').read_bytes(),content)
