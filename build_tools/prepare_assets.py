"""Prepare the original database and verified native Node runtimes for rebuilding."""
import argparse
import hashlib
import io
import json
import lzma
from pathlib import Path
import sys
import tarfile
import urllib.request
import zipfile


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--original',type=Path,help='Fallback original ZIP when this source tree has no dictionary assets')
    p.add_argument('--source',type=Path,default=Path(__file__).resolve().parent.parent)
    args=p.parse_args();root=args.source.resolve()
    sys.path.insert(0, str(root))
    from split_assets import has_asset, iter_asset
    target=root/'data/cjk.sqlite3.xz'
    if not target.exists():
        temporary = target.with_suffix(target.suffix + '.tmp')
        try:
            if has_asset('data/cjk.sqlite3', root):
                with lzma.open(temporary, 'wb', preset=4) as output:
                    for block in iter_asset('data/cjk.sqlite3', root):
                        output.write(block)
            elif args.original:
                with zipfile.ZipFile(args.original) as archive:
                    name=next(n for n in archive.namelist() if n.endswith('/data/cjk.sqlite3'))
                    with archive.open(name) as source,lzma.open(temporary,'wb',preset=4) as output:
                        for block in iter(lambda:source.read(1024**2),b''):output.write(block)
            else:
                p.error('Keep the dictionary parts in the source tree or supply --original with a raw dictionary ZIP.')
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    metadata=json.loads((root/'runtime/NODE-SOURCE.json').read_text())
    for platform,record in metadata['archives'].items():
        target=root/'runtime'/('node' if platform=='linux-x64' else platform+'/node')
        if target.exists():continue
        print('Downloading',record['file'],flush=True)
        raw=urllib.request.urlopen(metadata['source']+record['file']).read()
        if hashlib.sha256(raw).hexdigest()!=record['sha256']:raise RuntimeError('Node archive checksum mismatch')
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            name=next(n for n in archive.getnames() if n.endswith('/bin/node'))
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.extractfile(name).read());target.chmod(0o755)
    print('Assets ready')


if __name__=='__main__':main()
