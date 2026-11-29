"""Copy the unmodified import closure of a checked-out Yomitan build.

Run `npm ci --ignore-scripts && npm run build:libs` in that checkout first.
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def vendor(checkout, revision):
    ext = (checkout / 'ext').resolve()
    destination = ROOT / 'vendor/dictionary_engine'
    seen = set()

    def visit(path):
        path = path.resolve()
        if path in seen:
            return
        if not path.is_file():
            raise FileNotFoundError(path)
        seen.add(path)
        for target in re.findall(r'''(?:\bfrom\s*|\bimport\s*)['"](\.[^'"]+)['"]''', path.read_text(encoding='utf8')):
            visit(path.parent / target)

    for name in ('js/language/translator.js', 'js/language/ja/japanese.js',
                 'js/language/ja/japanese-wanakana.js', 'js/dictionary/dictionary-database.js'):
        visit(ext / name)
    hashes = {}
    for path in sorted(seen):
        relative = path.relative_to(ext)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        hashes[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
    (destination / 'package.json').write_text('{"type":"module"}\n')
    (destination / 'SOURCE.json').write_text(json.dumps({
        'source': 'https://github.com/yomidevs/yomitan', 'revision': revision,
        'copied_without_modification': True, 'files': hashes,
        'build': 'npm ci --ignore-scripts; npm run build:libs',
        'npm_lock_sha256': hashlib.sha256((checkout / 'package-lock.json').read_bytes()).hexdigest(),
    }, indent=2) + '\n')
    shutil.copy2(checkout / 'package-lock.json', destination / 'upstream-package-lock.json')
    for package in ('hangul-js', 'kanji-processor', '@resvg/resvg-wasm'):
        package_root = checkout / 'node_modules' / package
        for name in ('LICENSE', 'LICENSE.md', 'LICENSE.txt'):
            if (package_root / name).exists():
                shutil.copy2(package_root / name, ROOT / 'licenses' / (package.replace('/', '-') + '-' + name))
    print(f'Copied {len(hashes)} unmodified files from {revision}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    vendor(args.checkout, args.revision)
