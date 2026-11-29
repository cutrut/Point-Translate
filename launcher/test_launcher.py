"""Host-side tests for the source entry adapter and lossless overlay packaging."""
from __future__ import annotations
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock
import zipfile
import shutil
import subprocess
import sysconfig
import json

import build_launcher as build
import windows_identity


class WindowIdentityTests(unittest.TestCase):
    def setUp(self):
        class FakeRoot:
            def __init__(self):
                self.icons = []
                self.bindings = {}
            def iconbitmap(self, *args, **kwargs):
                self.icons.append((args, kwargs))
            def bind(self, name, callback, **kwargs):
                self.bindings[name] = callback
            def winfo_id(self):
                return 2**40 + 123
        self.tk = types.SimpleNamespace(Tk=FakeRoot)
        self.user32 = mock.Mock()
        self.user32.GetAncestor.return_value = 2**40 + 456
        self.icon = Path('C:/App with spaces/point-translate.ico')

    def test_icon_is_applied_before_mapping_and_inherited_by_other_windows(self):
        windows_identity.install_window_hooks(self.tk, self.icon, self.user32)
        window = self.tk.Tk()
        self.assertEqual(window.icons, [((str(self.icon),), {}), ((), {'default': str(self.icon)})])
        self.user32.SetPropW.assert_not_called()

    def test_tags_the_native_top_level_hwnd_without_truncating_64_bit_values(self):
        windows_identity.install_window_hooks(self.tk, self.icon, self.user32)
        window = self.tk.Tk()
        window.bindings['<Map>'](types.SimpleNamespace(widget=window))
        self.user32.GetAncestor.assert_called_once_with(2**40 + 123, 2)
        arguments = self.user32.SetPropW.call_args.args
        self.assertEqual(arguments[:2], (2**40 + 456, 'PointTranslate.MainWindow'))
        self.assertEqual(arguments[2].value, 1)

    def test_child_widget_map_does_not_tag_the_wrong_window(self):
        windows_identity.install_window_hooks(self.tk, self.icon, self.user32)
        window = self.tk.Tk()
        window.bindings['<Map>'](types.SimpleNamespace(widget=object()))
        self.user32.GetAncestor.assert_not_called()

    def test_releases_activation_property_on_destruction(self):
        windows_identity.install_window_hooks(self.tk, self.icon, self.user32)
        window = self.tk.Tk()
        event = types.SimpleNamespace(widget=window)
        window.bindings['<Map>'](event)
        window.bindings['<Destroy>'](event)
        self.user32.RemovePropW.assert_called_once_with(2**40 + 456, 'PointTranslate.MainWindow')

    def test_reinstalling_hooks_does_not_stack_tk_initializers(self):
        windows_identity.install_window_hooks(self.tk, self.icon, self.user32)
        first = self.tk.Tk.__init__
        windows_identity.install_window_hooks(self.tk, self.icon, self.user32)
        self.assertIs(self.tk.Tk.__init__, first)
        self.assertEqual(len(self.tk.Tk().icons), 2)


@unittest.skipUnless(sys.platform == 'linux' and shutil.which('gcc'), 'Linux embedding ABI harness')
class EmbeddingIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.host = Path(cls.temp.name) / 'point-translate-host'
        subprocess.run(['gcc', '-O2', str(build.HERE / 'embedding_harness.c'), '-ldl', '-o', str(cls.host)], check=True, capture_output=True)
        cls.library = Path(sysconfig.get_config_var('LIBDIR')) / sysconfig.get_config_var('LDLIBRARY')
        if not cls.library.is_file():
            candidates = list((Path(sys.base_prefix) / 'lib').glob('libpython3.12.so*'))
            if not candidates:
                raise unittest.SkipTest('Shared CPython library is unavailable')
            cls.library = candidates[0]

    def check_embedded(self, settings, status, deferred_exit=False, app_system_exit=False):
        with tempfile.TemporaryDirectory(prefix='Point Translate Việt ') as folder:
            root = Path(folder)
            for name in ['single_exe_entry.py', 'windows_identity.py']:
                shutil.copyfile(build.HERE / name, root / name)
            (root / 'desktop_launcher.py').write_text('''import json, os, sys, subprocess
from pathlib import Path
def main():
    child = subprocess.check_output([sys.executable, '-c', 'import sys; print(sys.version_info[:2])'], text=True).strip()
    Path('result.json').write_text(json.dumps({'host': os.readlink('/proc/self/exe'), 'python_for_workers': sys.executable, 'args': sys.argv[1:], 'child_version': child}))
    status = int(os.environ['TEST_APP_STATUS'])
    if os.environ.get('TEST_APP_SYSTEM_EXIT') == '1':
        raise SystemExit(status)
    return status
''')
            command = [str(self.host), str(self.library), sys.executable, sys.base_prefix, str(root / 'single_exe_entry.py')]
            if settings:
                command.append('--settings')
            env = dict(os.environ, TEST_APP_STATUS=str(status))
            if deferred_exit:
                env.update(POINT_TRANSLATE_EMBEDDED='1', TEST_HOST_RETURN_MARKER=str(root / 'native-return.txt'))
            if app_system_exit:
                env['TEST_APP_SYSTEM_EXIT'] = '1'
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, status, result.stderr)
            report = json.loads((root / 'result.json').read_text())
            self.assertEqual(report['host'], str(self.host))
            self.assertEqual(Path(report['python_for_workers']).resolve(), Path(sys.executable).resolve())
            self.assertEqual(report['args'], ['--settings'] if settings else [])
            self.assertEqual(report['child_version'], '(3, 12)')
            if deferred_exit:
                marker = root / 'native-return.txt'
                self.assertTrue(marker.is_file(), 'Python exited the entire native host before native error reporting could run')
                self.assertEqual(marker.read_text(), f'returned=0;status={status}')

    def test_gui_entry_runs_inside_the_host_and_original_workers_keep_real_python(self):
        self.check_embedded(False, 0)

    def test_settings_are_forwarded_in_the_embedded_process(self):
        self.check_embedded(True, 0)

    def test_original_error_exit_status_is_preserved_by_the_embedded_host(self):
        self.check_embedded(False, 7)

    def test_error_return_does_not_bypass_native_error_reporting(self):
        self.check_embedded(False, 7, deferred_exit=True)

    def test_system_exit_inside_the_app_does_not_terminate_the_host(self):
        self.check_embedded(False, 12, deferred_exit=True, app_system_exit=True)


class PayloadTests(unittest.TestCase):
    def make_zip(self, folder, names):
        path = Path(folder) / 'source.zip'
        with zipfile.ZipFile(path, 'w') as z:
            for name in names:
                z.writestr(name, b'print("original")\n')
        return path

    def test_accepts_original_root_and_records_sizes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.make_zip(folder, ['Point-Translate-main/point_and_translate.py'])
            self.assertEqual(build.validate_archive(path)['entries'], 1)

    def test_rejects_traversal_absolute_and_windows_paths(self):
        for name in ['Point-Translate-main/../../outside.py', '/Point-Translate-main/a.py',
                     'Point-Translate-main/C:/outside.py', 'Point-Translate-main/dir\\outside.py']:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                path = self.make_zip(folder, ['Point-Translate-main/point_and_translate.py', name])
                with self.assertRaises(ValueError):
                    build.validate_archive(path)

    def test_rejects_missing_app(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.make_zip(folder, ['Point-Translate-main/other.py'])
            with self.assertRaises(ValueError):
                build.validate_archive(path)

    def test_modified_payload_is_rejected_before_pe_parsing(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = b'original zip bytes'
            path = Path(folder) / 'app.exe'
            footer = build.FOOTER.pack(build.MAGIC, 1024, len(payload), hashlib.sha256(payload).digest())
            path.write_bytes(b'MZ' + b'\0' * 1022 + b'X' + payload[1:] + footer)
            with self.assertRaisesRegex(ValueError, 'ZIP bytes were modified'):
                build.verify(path)

    def test_truncated_executable_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'app.exe'
            footer = build.FOOTER.pack(build.MAGIC, 1024, 100, b'\0' * 32)
            path.write_bytes(b'MZ' + b'\0' * 1022 + footer)
            with self.assertRaisesRegex(ValueError, 'overlay footer'):
                build.verify(path)

    def test_real_bootstrap_parses_as_powershell(self):
        from tree_sitter import Language, Parser
        import tree_sitter_powershell
        entry = (build.HERE / 'single_exe_entry.py').read_text()
        script = (build.HERE / 'bootstrap.ps1').read_text().replace('@@SINGLE_EXE_ENTRY@@', entry.rstrip())
        tree = Parser(Language(tree_sitter_powershell.language())).parse(script.encode('utf-8'))
        self.assertFalse(tree.root_node.has_error, tree.root_node)
        compile(entry, 'single_exe_entry.py', 'exec')


class EntryTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('point_exe_adapter_test', build.HERE / 'single_exe_entry.py')
        self.entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.entry)
        self.directory = tempfile.TemporaryDirectory()
        self.entry.__file__ = str(Path(self.directory.name) / 'app' / 'single_exe_entry.py')
        Path(self.entry.__file__).parent.mkdir()
        self.cwd = os.getcwd()
        self.path = sys.path[:]
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        self.addCleanup(setattr, sys, 'path', self.path)

    def run_app(self, start, argv=None):
        module = types.ModuleType('desktop_launcher')
        module.main = start
        with mock.patch.dict(sys.modules, {'desktop_launcher': module}), mock.patch.object(sys, 'argv', argv or ['single_exe_entry.py']), mock.patch.dict(os.environ, {}, clear=False):
            return self.entry.main()

    def test_uses_original_desktop_launcher_and_preserves_settings_argument(self):
        calls = []
        def original():
            calls.append((os.getcwd(), sys.argv[:]))
            return 0
        self.assertEqual(self.run_app(original, ['single_exe_entry.py', '--settings']), 0)
        self.assertEqual(calls, [(str(Path(self.entry.__file__).parent), ['single_exe_entry.py', '--settings'])])

    def test_preserves_original_failure_status(self):
        self.assertEqual(self.run_app(lambda: 7), 7)

    def test_reports_unhandled_startup_exception(self):
        def original():
            raise RuntimeError('OCR runtime is unavailable')
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(self.run_app(original), 1)
        self.assertIn('OCR runtime is unavailable', errors.getvalue())

    def test_windows_cp1252_streams_can_print_original_unicode_startup_messages(self):
        output = io.BytesIO()
        errors = io.BytesIO()
        stdout = io.TextIOWrapper(output, encoding='cp1252', errors='strict')
        stderr = io.TextIOWrapper(errors, encoding='cp1252', errors='strict')
        def original():
            print(chr(0x2500) * 60)
            print(chr(0x2705) + ' oneocr import OK')
            return 0
        try:
            with mock.patch.object(sys, 'stdout', stdout), mock.patch.object(sys, 'stderr', stderr):
                status = self.run_app(original)
            stdout.flush()
            stderr.flush()
            self.assertEqual(status, 0, errors.getvalue().decode('cp1252', errors='replace'))
            self.assertEqual(output.getvalue().decode('utf-8'), '\u2500' * 60 + '\n\u2705 oneocr import OK\n')
        finally:
            stdout.close()
            stderr.close()

    def test_supplies_logs_when_pythonw_has_no_standard_streams(self):
        streams = []
        def original():
            streams.extend([sys.stdout, sys.stderr, sys.stdin])
            print('original startup log')
            return 0
        with mock.patch.object(sys, 'stdout', None), mock.patch.object(sys, 'stderr', None), mock.patch.object(sys, 'stdin', None):
            self.assertEqual(self.run_app(original), 0)
        for stream in streams:
            stream.close()
        self.assertIn('original startup log', (Path(self.directory.name) / 'startup.log').read_text())


if __name__ == '__main__':
    unittest.main()
