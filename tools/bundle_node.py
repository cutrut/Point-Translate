"""Download the pinned portable Windows runtime; verify its official SHA256."""
import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = 'v24.22.3'
FILENAME = f'node-{VERSION}-win-x64.zip'
BASE = f'https://nodejs.org/dist/{VERSION}/'


def main():
    runtime = ROOT / 'runtime'
    runtime.mkdir(exist_ok=True)
    sums = urllib.request.urlopen(BASE + 'SHASUMS256.txt', timeout=60).read().decode()
    expected = next(line.split()[0] for line in sums.splitlines() if line.split()[-1] == FILENAME)
    archive = runtime / FILENAME
    with urllib.request.urlopen(BASE + FILENAME, timeout=90) as response, archive.open('wb') as out:
        import shutil
        shutil.copyfileobj(response, out)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError('Official Node.js archive checksum mismatch')
    hashes = {}
    with zipfile.ZipFile(archive) as z:
        for filename, target in (('node.exe', runtime / 'node.exe'),
                                 ('LICENSE', ROOT / 'licenses/Node-LICENSE.txt')):
            data = z.read(f'node-{VERSION}-win-x64/{filename}')
            target.write_bytes(data)
            hashes[filename] = hashlib.sha256(data).hexdigest()
    (runtime / 'SOURCE.json').write_text(json.dumps({
        'version': VERSION, 'url': BASE + FILENAME, 'archive_sha256': digest,
        'files': hashes,
    }, indent=2) + '\n')
    archive.unlink()
    print('Bundled', VERSION, digest, flush=True)


if __name__ == '__main__':
    main()
