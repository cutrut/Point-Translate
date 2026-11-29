"""Build clean full-source and Windows ZIPs from the current application tree.

The Windows ZIP contains one PyInstaller application with embedded CPython.
No Python installer or PowerShell bootstrap is used.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from split_assets import has_asset, iter_asset, split_manifest
EXCLUDED_DIRS = {'__pycache__', 'node_modules', '.git', '.pytest_cache', 'BotChromeProfile', 'dist', 'build'}
EXCLUDED_NAMES = {'keybindings.json', 'word_settings.json', 'ui_settings.json',
                  'custom.sqlite3', 'custom.sqlite3-wal', 'custom.sqlite3-shm',
                  'parity-mismatch.json'}


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024**2), b''):
            digest.update(block)
    return digest.hexdigest()


def version():
    for node in ast.parse((ROOT / 'point_and_translate.py').read_text(encoding='utf8')).body:
        if isinstance(node, ast.Assign) and any(isinstance(n, ast.Name) and n.id == 'APP_VERSION' for n in node.targets):
            return ast.literal_eval(node.value).split()[0]
    raise ValueError('APP_VERSION is missing')


def package_files(windows=False):
    for path in sorted(ROOT.rglob('*')):
        relative = path.relative_to(ROOT)
        if not path.is_file() or any(part in EXCLUDED_DIRS for part in relative.parts):
            continue
        if path.name in EXCLUDED_NAMES or path.suffix in ('.pyc', '.tmp', '.log'):
            continue
        if windows and relative.parts[0] in ('tests', 'tools'):
            continue
        if 'yomitan' in str(relative).lower():
            raise ValueError('Unexpected old filename: ' + str(relative))
        yield path, relative


def validate_inputs():
    required = ['point_and_translate.py', 'cjk_words.py', 'japanese_reading.py',
                'dictionary_importer.py', 'dictionary_viewer.py', 'dictionary_bridge.py',
                'dictionary_worker.mjs', 'dictionary_database.mjs', 'process_pause.py',
                'ui_i18n.py', 'clipboard_support.py', 'desktop_launcher.py', 'Check_And_Install.bat', 'Start_Point_And_Translate.bat',
                'split_assets.py', 'bundled_data.py', 'app_paths.py', 'data/japanese-romaji.json',
                'vendor/dictionary_engine/js/language/translator.js',
                'LICENSE', 'THIRD_PARTY.md', 'licenses/Dictionary-Engine-GPL-3.0.txt']
    required += ['locales/' + code + '.json' for code in ('en', 'vi', 'ja', 'zh-CN', 'ko', 'es', 'fr', 'de')]
    missing = [name for name in required if not (ROOT / name).is_file()]
    if missing:
        raise FileNotFoundError(missing)
    for name in ('runtime/node.exe', 'data/cjk.sqlite3'):
        if not has_asset(name, ROOT):
            raise FileNotFoundError(name)
    for name in split_manifest(ROOT)['assets']:
        for _ in iter_asset(name, ROOT):
            pass
    manifest = json.loads((ROOT / 'data/dictionary-manifest.json').read_text())
    for name, expected in manifest['built_files'].items():
        if isinstance(expected, dict):
            expected = expected['sha256']
        digest = hashlib.sha256()
        for block in iter_asset('data/' + name, ROOT):
            digest.update(block)
        if digest.hexdigest() != expected:
            raise ValueError('Bundled dictionary checksum mismatch: ' + name)
    provenance = json.loads((ROOT / 'vendor/dictionary_engine/SOURCE.json').read_text())
    for name, expected in provenance['files'].items():
        if sha256(ROOT / 'vendor/dictionary_engine' / name) != expected:
            raise ValueError('Upstream core checksum mismatch: ' + name)
    for name in ('Check_And_Install.bat', 'Start_Point_And_Translate.bat'):
        data = (ROOT / name).read_bytes()
        if b'\r\n' not in data or b'\n' in data.replace(b'\r\n', b''):
            raise ValueError('BAT must retain CRLF line endings: ' + name)


def build_application(output, release, python_root, windows_site, work):
    from native_build import build_native
    return build_native(ROOT, output, release, python_root, windows_site, work)


def build(output, python_root, windows_site, work, source_name='Point-Translate-main.zip'):
    validate_inputs()
    output.mkdir(parents=True, exist_ok=True)
    release = version()
    source_path = output / source_name
    files = list(package_files())
    with zipfile.ZipFile(source_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source, relative in files:
            archive.write(source, str(Path('Point-Translate-main') / relative))
    with zipfile.ZipFile(source_path) as archive:
        if archive.testzip():
            raise ValueError('Source ZIP CRC failed')
    print(json.dumps({'file': str(source_path), 'files': len(files), 'bytes': source_path.stat().st_size,
                      'sha256': sha256(source_path)}), flush=True)
    release_path = build_application(output, release, python_root, windows_site, work)
    paths = [source_path, release_path]
    for path in paths:
        if path.stat().st_size >= 500_000_000:
            raise ValueError('Archive exceeds 500 MB: ' + path.name)
        print(json.dumps({'file': str(path), 'bytes': path.stat().st_size, 'sha256': sha256(path)}), flush=True)
    checksum_path = output / f'Point-Translate-{release}-SHA256SUMS.txt'
    checksum_path.write_text(''.join(sha256(path) + '  ' + path.name + '\n' for path in paths), encoding='utf8')
    print('Checksums:', checksum_path, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT.parent / 'deliverables')
    parser.add_argument('--windows-python',type=Path,required=True)
    parser.add_argument('--windows-site',type=Path,required=True)
    parser.add_argument('--work-dir',type=Path,required=True)
    parser.add_argument('--source-name', default='Point-Translate-main.zip')
    args = parser.parse_args()
    build(args.output_dir.resolve(), args.windows_python, args.windows_site, args.work_dir, args.source_name)
