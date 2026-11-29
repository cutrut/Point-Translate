"""Validate and atomically install the compressed offline database once per version."""
from __future__ import annotations
import hashlib
import json
import lzma
import os
import shutil
import tempfile
from pathlib import Path
from app_paths import BUNDLE_ROOT, DATA_DIR, FROZEN, prepare_state


def ensure_dictionary(bundle=BUNDLE_ROOT, destination=DATA_DIR):
    bundle, destination = Path(bundle), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((bundle/'data/dictionary-manifest.json').read_text(encoding='utf8'))
    def copy_manifest():
        source = bundle/'data/dictionary-manifest.json'
        output = destination/'dictionary-manifest.json'
        if source.resolve() != output.resolve():
            shutil.copyfile(source, output)
    target = destination/'cjk.sqlite3'
    expected = manifest['built_files']['cjk.sqlite3']
    if isinstance(expected, dict):
        expected = expected['sha256']
    marker = destination/'bundled-dictionary-version.json'
    try:
        saved = json.loads(marker.read_text(encoding='utf8'))
        ready = saved.get('sha256') == expected and saved.get('bytes') == target.stat().st_size
        if ready:
            with target.open('rb') as stream:
                ready = stream.read(16) == b'SQLite format 3\0'
        if ready:
            copy_manifest()
            return target
    except (OSError, ValueError):
        pass
    compressed = bundle/'data/cjk.sqlite3.xz'
    raw = bundle/'data/cjk.sqlite3'
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination, prefix='.dictionary-', delete=False) as output:
            temporary = Path(output.name)
            digest = hashlib.sha256()
            source = lzma.open(compressed, 'rb') if compressed.exists() else raw.open('rb')
            with source:
                for block in iter(lambda: source.read(1024**2), b''):
                    output.write(block)
                    digest.update(block)
        if digest.hexdigest() != expected:
            raise ValueError('Bundled dictionary checksum failed. Download the application again.')
        os.replace(temporary, target)
        temporary = None
        copy_manifest()
        marker.write_text(json.dumps({'sha256': expected, 'bytes': target.stat().st_size}), encoding='utf8')
        return target
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
