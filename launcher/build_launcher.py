"""Build a Windows x64 application host with the original ZIP as an overlay.

Requires Python 3, Pillow, pefile and Zig 0.13.0. There is no Windows runtime
or dictionary conversion: the input ZIP's bytes are copied without changes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import struct
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
MAGIC = b'POINTTRANSLATE1\0'
FOOTER = struct.Struct('<16sQQ32s')


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def validate_archive(path):
    with zipfile.ZipFile(path) as archive:
        names = []
        for info in archive.infolist():
            name = info.filename
            parts = PurePosixPath(name).parts
            if (not parts or parts[0] != 'Point-Translate-main' or '..' in parts
                    or '\\' in name or ':' in name or name.startswith('/')):
                raise ValueError('Unsafe/unexpected archive path: ' + name)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Unexpected symlink: ' + name)
            names.append(name)
        if len(set(names)) != len(names):
            raise ValueError('Duplicate archive entries')
        if 'Point-Translate-main/point_and_translate.py' not in names:
            raise ValueError('Application entry point is missing')
        failure = archive.testzip()
        if failure:
            raise ValueError('ZIP CRC failed: ' + failure)
        return {'entries': len(names), 'uncompressed_bytes': sum(i.file_size for i in archive.infolist())}


def make_icon():
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new('RGBA', (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((5, 5, 251, 251), radius=54, fill='#142633')
    draw.rounded_rectangle((29, 35, 225, 213), radius=22, fill='#173e4a', outline='#4dd6be', width=9)
    try:
        font = ImageFont.truetype('DejaVuSans-Bold.ttf', 92)
    except OSError:
        font = ImageFont.load_default(size=92)
    draw.text((128, 126), 'PT', anchor='mm', font=font, fill='white')
    draw.polygon([(184, 173), (184, 240), (203, 220), (220, 244), (234, 235), (218, 211), (245, 206)], fill='#ffe197', outline='#142633', width=4)
    image.save(HERE / 'point-translate.ico', sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def build(source, output, zig, work):
    source, output, work = source.resolve(), output.resolve(), work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    inventory = validate_archive(source)
    sha = digest(source)
    install_id = '5.11.3-' + sha[:12] + '-onefile1'
    entry = (HERE / 'single_exe_entry.py').read_text(encoding='utf-8')
    identity = (HERE / 'windows_identity.py').read_bytes()
    bootstrap = (HERE / 'bootstrap.ps1').read_text(encoding='utf-8')
    if bootstrap.count('@@SINGLE_EXE_ENTRY@@') != 1:
        raise ValueError('Bootstrap template must contain one Python helper placeholder')
    bootstrap = bootstrap.replace('@@SINGLE_EXE_ENTRY@@', entry.rstrip())
    # Windows PowerShell 5.1 defaults to ANSI without a BOM.
    bootstrap_bytes = b'\xef\xbb\xbf' + bootstrap.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8')
    (work / 'bootstrap.ps1').write_bytes(bootstrap_bytes)
    make_icon()
    build_id = hashlib.sha256()
    for name in ('launcher.c', 'single_exe_entry.py', 'windows_identity.py',
                 'bootstrap.ps1', 'launcher.rc', 'launcher.manifest', 'point-translate.ico', 'build_launcher.py'):
        build_id.update(name.encode() + b'\0' + (HERE / name).read_bytes())
    build_id.update(sha.encode())
    data = ','.join(str(b) for b in bootstrap_bytes)
    header = ('#define PAYLOAD_SHA256_W L"' + sha + '"\n'
              '#define PAYLOAD_LENGTH_W L"' + str(source.stat().st_size) + '"\n'
              '#define INSTALL_ID_W L"' + install_id + '"\n'
              '#define LAUNCHER_BUILD_A "' + build_id.hexdigest() + '"\n'
              'static const unsigned char bootstrap_ps1[] = {' + data + '};\n')
    for name, content in [('entry_py', entry.encode('utf-8')), ('identity_py', identity),
                          ('application_ico', (HERE / 'point-translate.ico').read_bytes())]:
        header += 'static const unsigned char ' + name + '[] = {' + ','.join(str(b) for b in content) + '};\n'
    (work / 'resources.h').write_text(header, encoding='ascii')
    sdk = zig.resolve().parent / 'lib/libc/include/any-windows-any'
    resource = work / 'launcher.res'
    subprocess.run([str(zig), 'rc', '/I', str(sdk), '/fo', str(resource), 'launcher.rc'], cwd=HERE, check=True)
    stub = work / 'launcher.exe'
    subprocess.run([str(zig), 'cc', '-target', 'x86_64-windows-gnu', '-O2', '-s',
                    '-Wall', '-Wextra', '-Werror', '-municode', '-Wl,--subsystem,windows',
                    '-I', str(work), str(HERE / 'launcher.c'),
                    str(resource), '-lshell32', '-luser32', '-lole32', '-luuid', '-o', str(stub)], check=True)
    with output.open('wb') as target:
        with stub.open('rb') as stream:
            shutil.copyfileobj(stream, target, 4 * 1024 * 1024)
        offset = target.tell()
        with source.open('rb') as stream:
            shutil.copyfileobj(stream, target, 4 * 1024 * 1024)
        target.write(FOOTER.pack(MAGIC, offset, source.stat().st_size, bytes.fromhex(sha)))
    report = verify(output)
    report.update({'original_filename': source.name, 'install_id': install_id,
                   'host_build': build_id.hexdigest(), 'application_id': 'PointTranslate.Desktop',
                   'gui_runtime': 'python312.dll embedded in Point-Translate.exe', **inventory})
    (output.parent / 'BUILD-REPORT.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def verify(path):
    import pefile
    path = Path(path)
    with path.open('rb') as stream:
        stream.seek(-FOOTER.size, 2)
        magic, offset, length, expected = FOOTER.unpack(stream.read(FOOTER.size))
        if magic != MAGIC or offset + length + FOOTER.size != path.stat().st_size:
            raise ValueError('Invalid executable overlay footer')
        stream.seek(offset)
        result = hashlib.sha256()
        remaining = length
        while remaining:
            block = stream.read(min(4 * 1024 * 1024, remaining))
            if not block:
                raise ValueError('Truncated payload')
            result.update(block)
            remaining -= len(block)
        if result.digest() != expected:
            raise ValueError('Original ZIP bytes were modified')
    # Read only the small PE stub, avoiding a 480 MB heap allocation in pefile.
    with path.open('rb') as stream:
        pe = pefile.PE(data=stream.read(offset))
    try:
        if pe.FILE_HEADER.Machine != 0x8664 or pe.OPTIONAL_HEADER.Subsystem != 2:
            raise ValueError('Expected Windows x64 GUI executable')
        imports = sorted(entry.dll.decode('ascii') for entry in pe.DIRECTORY_ENTRY_IMPORT)
        allowed = {'KERNEL32.dll', 'msvcrt.dll', 'SHELL32.dll', 'USER32.dll', 'ole32.dll', 'OLE32.dll'}
        if any(name not in allowed and not name.lower().startswith('api-ms-win-crt-') for name in imports):
            raise ValueError('Unexpected runtime DLL requirements: ' + repr(imports))
        if not hasattr(pe, 'DIRECTORY_ENTRY_RESOURCE'):
            raise ValueError('Application manifest/version/icon resources are missing')
        resource_types = sorted(entry.id for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries)
        if not {3, 14, 16, 24}.issubset(resource_types):
            raise ValueError('Missing required application resources')
    finally:
        pe.close()
    return {'filename': path.name, 'bytes': path.stat().st_size,
            'sha256': digest(path), 'payload_sha256': expected.hex(),
            'payload_bytes': length, 'launcher_bytes': offset, 'imports': imports,
            'resource_types': resource_types}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--zig', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output, args.zig, args.work), indent=2))
