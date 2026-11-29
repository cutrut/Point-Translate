"""Read verified split resources and restore executable assets outside the bundle.

All parts stay below 25,000,000 bytes. Original bytes are streamed in order,
checked with SHA-256, and published atomically only after full verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile

from app_paths import BUNDLE_ROOT, CACHE_ROOT

MANIFEST = 'split-assets.json'
MAX_FILE_BYTES = 25_000_000
PART_BYTES = 24_000_000
BLOCK_BYTES = 1024 * 1024


def _path(bundle, name):
    relative = PurePosixPath(name)
    if not name or relative.is_absolute() or '..' in relative.parts or '\\' in name or ':' in name:
        raise ValueError('Invalid split asset path: ' + name)
    root = Path(bundle).resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError('Split asset path escapes the application folder: ' + name)
    return target


def split_manifest(bundle=BUNDLE_ROOT):
    path = Path(bundle) / MANIFEST
    if not path.is_file():
        return {'format': 1, 'assets': {}}
    manifest = json.loads(path.read_text(encoding='utf8'))
    if manifest.get('format') != 1 or not isinstance(manifest.get('assets'), dict):
        raise ValueError('Unsupported split-assets.json format.')
    return manifest


def has_asset(name, bundle=BUNDLE_ROOT):
    return _path(bundle, name).is_file() or name in split_manifest(bundle)['assets']


def iter_asset(name, bundle=BUNDLE_ROOT):
    """Yield an original asset without assembling a large file in the source tree."""
    source = _path(bundle, name)
    record = split_manifest(bundle)['assets'].get(name)
    if record is None:
        with source.open('rb') as stream:
            yield from iter(lambda: stream.read(BLOCK_BYTES), b'')
        return
    parts = record.get('parts')
    if not isinstance(parts, list) or not parts:
        raise ValueError('No parts recorded for split asset: ' + name)
    digest = hashlib.sha256()
    total = 0
    for part in parts:
        path = _path(bundle, part['path'])
        if not path.is_file():
            raise FileNotFoundError('Missing split asset part: ' + part['path'] + '. Extract the complete ZIP.')
        expected_size = part['bytes']
        if not isinstance(expected_size, int) or not 0 < expected_size < MAX_FILE_BYTES:
            raise ValueError('Invalid split asset part size: ' + part['path'])
        if path.stat().st_size != expected_size:
            raise ValueError('Split asset part size mismatch: ' + part['path'])
        part_digest = hashlib.sha256()
        part_size = 0
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(BLOCK_BYTES), b''):
                part_digest.update(block)
                digest.update(block)
                part_size += len(block)
                total += len(block)
                yield block
        if part_size != expected_size or part_digest.hexdigest() != part['sha256']:
            raise ValueError('Split asset part checksum mismatch: ' + part['path'])
    if total != record['bytes'] or digest.hexdigest() != record['sha256']:
        raise ValueError('Split asset checksum mismatch: ' + name)


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(BLOCK_BYTES), b''):
            digest.update(block)
    return digest.hexdigest()


def asset_path(name, bundle=BUNDLE_ROOT, cache=CACHE_ROOT):
    """Return an ordinary file path, restoring split assets in the user cache."""
    record = split_manifest(bundle)['assets'].get(name)
    if record is None:
        source = _path(bundle, name)
        if not source.is_file():
            raise FileNotFoundError('Missing bundled asset: ' + name + '. Extract the complete ZIP.')
        return source
    # Use a validated digest as a directory name, never an untrusted path.
    digest = record['sha256']
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Invalid split asset SHA-256: ' + name)
    _path(bundle, name)
    target = Path(cache) / digest / PurePosixPath(name).name
    try:
        if target.stat().st_size == record['bytes'] and file_sha256(target) == digest:
            return target
    except FileNotFoundError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.asset-', delete=False) as output:
            temporary = Path(output.name)
            for block in iter_asset(name, bundle):
                output.write(block)
        temporary.chmod(record.get('mode', 0o644) & 0o777)
        try:
            os.replace(temporary, target)
        except PermissionError:
            # Another process may have installed and started the same Windows EXE.
            if not target.is_file() or target.stat().st_size != record['bytes'] or file_sha256(target) != digest:
                raise
        return target
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def resolve_node(bundle=BUNDLE_ROOT):
    name = 'runtime/node.exe' if os.name == 'nt' else 'runtime/node'
    if has_asset(name, bundle):
        return asset_path(name, bundle)
    installed = shutil.which('node')
    if installed:
        return Path(installed)
    raise RuntimeError('Missing Node runtime. Extract the complete ZIP or install Node with node:sqlite support.')


def validate_bundle(bundle=BUNDLE_ROOT):
    bundle = Path(bundle)
    manifest = split_manifest(bundle)
    for name, record in manifest['assets'].items():
        for _ in iter_asset(name, bundle):
            pass
        print('Verified: {} ({} parts, {} bytes)'.format(name, len(record['parts']), record['bytes']))
    oversized = [str(path.relative_to(bundle)) for path in bundle.rglob('*')
                 if path.is_file() and path.stat().st_size >= MAX_FILE_BYTES]
    if oversized:
        raise ValueError('Files at or above 25 MB: ' + ', '.join(oversized))
    print('All application files are below 25,000,000 bytes.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--check', action='store_true', help='Verify all part hashes and the 25 MB file limit')
    actions.add_argument('--prepare', action='store_true', help='Prepare the dictionary and native Node runtime')
    actions.add_argument('--node', nargs=argparse.REMAINDER, help='Run bundled Node with the prepared dictionary')
    args = parser.parse_args()
    try:
        if args.check:
            validate_bundle()
            return 0
        from bundled_data import ensure_dictionary
        dictionary = ensure_dictionary()
        node = resolve_node()
        if args.node is not None:
            environment = dict(os.environ, POINT_TRANSLATE_DICTIONARY=str(dictionary.resolve()))
            return subprocess.call([str(node), *args.node], env=environment)
        print('Offline dictionary and Node runtime are ready.')
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print('[ERROR] ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
