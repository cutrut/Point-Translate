"""Split large application resources into verified parts below 25 MB.

Run: python tools/split_large_files.py
The app reconstructs original assets automatically outside the source folder.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from split_assets import MANIFEST, MAX_FILE_BYTES, PART_BYTES, iter_asset, split_manifest


def split_large_files(root=ROOT, part_bytes=PART_BYTES):
    root = Path(root).resolve()
    if not 0 < part_bytes < MAX_FILE_BYTES:
        raise ValueError('Part size must be between 1 and 24,999,999 bytes.')
    manifest = split_manifest(root)
    manifest['max_file_bytes'] = MAX_FILE_BYTES
    manifest['part_bytes'] = part_bytes
    manifest['cache_policy'] = 'Reconstruct outside the application folder; verify SHA-256 before use.'
    existing_parts = {part['path'] for record in manifest['assets'].values() for part in record['parts']}
    sources = sorted(path for path in root.rglob('*') if path.is_file()
                     and path.stat().st_size > part_bytes
                     and path.relative_to(root).as_posix() not in existing_parts | {MANIFEST}
                     and not any(p in {'__pycache__', '.git', 'node_modules', 'build', 'dist'}
                                 for p in path.relative_to(root).parts))
    for source in sources:
        name = source.relative_to(root).as_posix()
        original_stat = source.stat()
        digest = hashlib.sha256()
        parts = []
        with source.open('rb') as stream:
            for number, content in enumerate(iter(lambda: stream.read(part_bytes), b''), 1):
                part_name = name + '.part{:03d}'.format(number)
                target = root / part_name
                temporary = None
                try:
                    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.split-', delete=False) as output:
                        temporary = Path(output.name)
                        output.write(content)
                    temporary.replace(target)
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
                digest.update(content)
                parts.append({'path': part_name, 'bytes': len(content),
                              'sha256': hashlib.sha256(content).hexdigest()})
        after = source.stat()
        if (after.st_size, after.st_mtime_ns) != (original_stat.st_size, original_stat.st_mtime_ns):
            raise RuntimeError('Source changed while splitting: ' + name)
        previous_parts = manifest['assets'].get(name, {}).get('parts', [])
        manifest['assets'][name] = {'bytes': original_stat.st_size, 'sha256': digest.hexdigest(),
                                    'mode': original_stat.st_mode & 0o777, 'parts': parts}
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=root, prefix='.manifest-', mode='w',
                                             encoding='utf8', delete=False) as output:
                temporary = Path(output.name)
                json.dump(manifest, output, indent=2, ensure_ascii=False)
                output.write('\n')
            os.replace(temporary, root / MANIFEST)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        # Validate every part and the full original digest before removing it.
        for _ in iter_asset(name, root):
            pass
        source.unlink()
        retained = {part['path'] for part in parts}
        for old in previous_parts:
            if old['path'] not in retained:
                (root / old['path']).unlink(missing_ok=True)
        print('{} -> {} parts ({} bytes each at most)'.format(name, len(parts), part_bytes))
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--part-bytes', type=int, default=PART_BYTES)
    args = parser.parse_args()
    split_large_files(args.root, args.part_bytes)
