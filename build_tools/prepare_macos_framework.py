"""Extract the framework payload from the official Python 3.12.10 macOS installer.

Requires libarchive-c and system libarchive. Does not execute the installer.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import urllib.request
import xml.etree.ElementTree as ET
import zlib


def main():
    p=argparse.ArgumentParser()
    p.add_argument('output',type=Path)
    p.add_argument('--installer',type=Path)
    args=p.parse_args()
    if args.installer: data=args.installer.read_bytes()
    else: data=urllib.request.urlopen('https://www.python.org/ftp/python/3.12.10/python-3.12.10-macos11.pkg').read()
    magic,size,version,compressed,uncompressed,checksum=struct.unpack('>IHHQQI',data[:28])
    if magic!=0x78617221:raise ValueError('Expected XAR installer')
    toc=ET.fromstring(zlib.decompress(data[size:size+compressed]));heap=size+compressed
    folder=next(f for f in toc.iter('file') if f.findtext('name')=='Python_Framework.pkg')
    record=next(f for f in folder.findall('file') if f.findtext('name')=='Payload').find('data')
    offset=heap+int(record.findtext('offset'));payload=data[offset:offset+int(record.findtext('length'))]
    if hashlib.sha1(payload).hexdigest()!=record.findtext('archived-checksum'):raise ValueError('XAR payload checksum mismatch')
    import libarchive
    import tempfile
    import os
    with tempfile.NamedTemporaryFile() as file:
        file.write(payload);file.flush()
        with libarchive.file_reader(file.name) as archive:
            for item in archive:
                relative=Path(item.pathname)
                if relative.is_absolute() or '..' in relative.parts:raise ValueError(relative)
                path=args.output/relative
                if item.isdir:path.mkdir(parents=True,exist_ok=True)
                elif item.issym:
                    path.parent.mkdir(parents=True,exist_ok=True);path.symlink_to(item.linkpath)
                elif item.isfile:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('wb') as output:
                        for block in item.get_blocks():output.write(block)
                    path.chmod(item.mode&0o777)
    print(args.output)


if __name__=='__main__':main()
