"""Inspect the actual release's embedded runtime, rather than a self-extractor fixture."""
import importlib.util
import io
import json
import marshal
import os
from pathlib import Path
import struct
import unittest
import zipfile

APPLICATION=os.environ.get('POINT_TRANSLATE_APPLICATION')


@unittest.skipUnless(APPLICATION,'Set POINT_TRANSLATE_APPLICATION to inspect a built Windows application')
class SingleApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyInstaller.archive.readers import CArchiveReader
        cls.path=Path(APPLICATION)
        cls.archive=CArchiveReader(str(cls.path))

    def test_windows_x64_runtime_is_embedded_and_no_installer_is_used(self):
        binary=self.path.open('rb')
        with binary:
            self.assertEqual(binary.read(2),b'MZ')
            binary.seek(0x3c);offset=struct.unpack('<I',binary.read(4))[0]
            binary.seek(offset);self.assertEqual(binary.read(6),b'PE\0\0d\x86')
        names=self.archive.toc
        for name in ('python312.dll','python3.dll','base_library.zip','_tkinter.pyd','_sqlite3.pyd',
                     'vcruntime140.dll','runtime\\node.exe','data\\cjk.sqlite3.xz',
                     '_tcl_data\\init.tcl','_tk_data\\tk.tcl','native_entry','PYZ.pyz'):
            self.assertIn(name,names)
        self.assertFalse(any(n.lower().endswith(('.ps1','.bat','.msi','.sfx')) for n in names))
        self.assertNotIn('data\\custom.sqlite3',names)
        self.assertNotIn('ui_settings.json',names)
        python=self.archive.extract('python312.dll')
        self.assertEqual(python[:2],b'MZ')
        p=struct.unpack_from('<I',python,0x3c)[0]
        self.assertEqual(python[p:p+6],b'PE\0\0d\x86')

    def test_startup_modules_bytecode_and_runtime_resources_are_complete(self):
        for name in ('app_paths.pyc','point_and_translate.pyc','oneocr.pyc',
                     'pynput\\keyboard\\_win32.pyc','numpy\\__init__.pyc',
                     'playwright\\sync_api\\__init__.pyc','PIL\\Image.pyc'):
            self.assertIn(name,self.archive.toc)
            data=self.archive.extract(name)
            self.assertEqual(data[:4],importlib.util.MAGIC_NUMBER)
            self.assertIsInstance(marshal.loads(data[16:]),type(compile('','','exec')))
        with zipfile.ZipFile(io.BytesIO(self.archive.extract('base_library.zip'))) as library:
            for name in ('encodings/__init__.pyc','ctypes/__init__.pyc','tkinter/__init__.pyc','lzma.pyc','subprocess.pyc'):
                self.assertIn(name,library.namelist())
        inventory=json.loads(self.archive.extract('runtime\\WINDOWS-BUNDLE.json'))
        self.assertEqual(inventory['python'],'3.12.10 x64')
        self.assertGreater(inventory['pe_files'],30)
        for name in inventory['files']:
            self.assertIn(name.replace('/','\\'),self.archive.toc)
        for code in ('en','vi','ja','zh-CN','ko','es','fr','de'):
            self.assertIn('native_missing_ocr',json.loads(self.archive.extract('locales\\'+code+'.json')))
        self.assertNotIn('playwright\\driver\\node.exe',self.archive.toc)

    def test_release_zip_contains_exactly_the_application(self):
        release=self.path.with_name('Point-Translate-5.11.0-Windows.zip')
        with zipfile.ZipFile(release) as z:
            self.assertEqual(z.namelist(),['Point-Translate.exe'])
            self.assertEqual(z.getinfo('Point-Translate.exe').file_size,self.path.stat().st_size)
            self.assertIsNone(z.testzip())
