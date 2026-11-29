"""Create portable distribution archives, retaining macOS links and executable bits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import tarfile
import zipfile


def add_tree(archive, source, prefix):
    for path in sorted(source.rglob('*')):
        relative=Path(prefix)/path.relative_to(source)
        if path.is_symlink():
            item=zipfile.ZipInfo(str(relative));item.create_system=3
            item.external_attr=(stat.S_IFLNK|0o777)<<16
            archive.writestr(item,os.readlink(path))
        elif path.is_file():archive.write(path,str(relative))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=Path(__file__).resolve().parent.parent)
    p.add_argument('--linux',type=Path,required=True)
    p.add_argument('--macos',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--skip-macos',action='store_true',help='Keep existing macOS archives while updating Linux and source')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    records=[]
    path=a.output/'Point-Translate-Linux-x86_64.tar.gz'
    with tarfile.open(path,'w:gz',compresslevel=1) as archive:
        archive.add(a.linux,arcname='Point-Translate/Point-Translate')
        for name in ['PORTABLE.md','PORTABLE-VALIDATION.json']:
            archive.add(a.source/name,arcname='Point-Translate/'+name)
        archive.add(a.source/'runtime/licenses',arcname='Point-Translate/licenses')
    records.append(path);print(path.name,path.stat().st_size,flush=True)
    for app in ([] if a.skip_macos else sorted(a.macos.glob('*/*.app'))):
        arch=app.parent.name.removeprefix('Point-Translate-macOS-')
        path=a.output/f'Point-Translate-macOS-{arch}.zip'
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as archive:
            add_tree(archive,app,app.name)
            archive.write(a.source/'PORTABLE.md','READ-ME.md')
            archive.write(a.source/'PORTABLE-VALIDATION.json','VALIDATION.json')
        records.append(path);print(path.name,path.stat().st_size,flush=True)
    path=a.output/'Point-Translate-Portable-Source.zip'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for file in sorted(a.source.rglob('*')):
            if not file.is_file():continue
            rel=file.relative_to(a.source)
            if '__pycache__' in rel.parts or 'node_modules' in rel.parts or file.suffix in ('.pyc','.exe','.sqlite3','.xz','.marisa'):continue
            if '.sqlite3-' in file.name:continue
            if file.name=='node' or any(p.startswith('darwin-') for p in rel.parts):continue
            archive.write(file,str(Path('Point-Translate-Portable-Source')/rel))
    records.append(path);print(path.name,path.stat().st_size,flush=True)
    if a.skip_macos:
        records.extend(sorted(a.output.glob('Point-Translate-macOS-*.zip')))
    manifest={}
    for file in records:
        sha=hashlib.sha256()
        with file.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024**2),b''):sha.update(chunk)
        manifest[file.name]={'bytes':file.stat().st_size,'sha256':sha.hexdigest()}
    (a.output/'Point-Translate-Portable-Checksums.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':main()
