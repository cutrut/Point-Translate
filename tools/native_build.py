"""Assemble a Windows PyInstaller one-file bundle from official Windows inputs.

Run with CPython 3.12 and PyInstaller 6.22.3. The matching Windows CPython MSI
contents and win_amd64 wheels are inputs; Linux binaries are never collected.
This explicit archive builder does not use PyInstaller's host-dependent Analysis.
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
import lzma
import marshal
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import zipfile

SKIP_DIRS = {'__pycache__', 'tests', 'test', 'idlelib', 'turtledemo', 'ensurepip',
             'site-packages', '.git', 'node_modules'}
PACKAGES = ('oneocr', 'mss', 'pynput', 'PIL', 'numpy', 'playwright', 'greenlet',
            'pyee', 'typing_extensions', 'six', 'pyautogui', 'pyscreeze',
            'pygetwindow', 'pyrect', 'pymsgbox', 'pytweening', 'mouseinfo', 'pyperclip')
SYSTEM_DLLS = {
    'kernel32.dll','user32.dll','gdi32.dll','advapi32.dll','shell32.dll','ole32.dll',
    'oleaut32.dll','comdlg32.dll','comctl32.dll','ws2_32.dll','msvcrt.dll','ucrtbase.dll',
    'ntdll.dll','rpcrt4.dll','secur32.dll','bcrypt.dll','crypt32.dll','cryptbase.dll',
    'imm32.dll','version.dll','winmm.dll','shlwapi.dll','psapi.dll','userenv.dll',
    'netapi32.dll','iphlpapi.dll','dwmapi.dll','uxtheme.dll','wintrust.dll','normaliz.dll',
    'powrprof.dll','wtsapi32.dll','dbghelp.dll','dhcpcsvc.dll','dnsapi.dll','ncrypt.dll',
    'winhttp.dll','setupapi.dll','shcore.dll','mswsock.dll','propsys.dll','cfgmgr32.dll',
    'cabinet.dll','msi.dll','hid.dll','winspool.drv','avrt.dll','d3d11.dll','dxgi.dll','wininet.dll',
}


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()


def bytecode(source, filename):
    data=Path(source).read_bytes()
    code=compile(data,filename,'exec',dont_inherit=True,optimize=0)
    # Legacy .pyc layout permits direct SourcelessFileLoader and zipimport use.
    return importlib.util.MAGIC_NUMBER+struct.pack('<III',0,0,0)+marshal.dumps(code)


def validate_pe_dependencies(files):
    """Check every collected PE is x64 and its non-OS imports are present."""
    import pefile
    names={Path(name).name.lower() for name in files}
    errors=[];count=0
    for name,source in files.items():
        if Path(name).suffix.lower() not in ('.dll','.pyd','.exe'):continue
        pe=pefile.PE(str(source),fast_load=True)
        try:
            if pe.FILE_HEADER.Machine!=0x8664:errors.append(name+': not Windows x64')
            pe.parse_data_directories(directories=[1,13])
            count+=1
            for entry in [*getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]),*getattr(pe,'DIRECTORY_ENTRY_DELAY_IMPORT',[])]:
                library=entry.dll.decode('ascii').lower()
                if library.startswith(('api-ms-','ext-ms-')) or library in SYSTEM_DLLS or library in names:continue
                errors.append(name+': missing '+library)
        finally:pe.close()
    if errors:raise ValueError('\n'.join(sorted(set(errors))))
    return count


def build_native(root, output, release, python_root, windows_site, work):
    from PyInstaller.archive import writers
    from PyInstaller.archive.readers import CArchiveReader
    import PyInstaller
    if sys.version_info[:2]!=(3,12):raise RuntimeError('Build with CPython 3.12 to match Windows bytecode')
    if PyInstaller.__version__!='6.22.3':raise RuntimeError('PyInstaller 6.22.3 is required')
    root,output,python_root,windows_site,work=map(Path,(root,output,python_root,windows_site,work))
    sys.path.insert(0, str(root))
    from split_assets import asset_path, split_manifest
    split_records = split_manifest(root)['assets']
    split_parts = {part['path'] for record in split_records.values() for part in record['parts']}
    work.mkdir(parents=True,exist_ok=True);output.mkdir(parents=True,exist_ok=True)
    for name in ('python312.dll','python3.dll','vcruntime140.dll','vcruntime140_1.dll'):
        if not (python_root/name).is_file():raise FileNotFoundError(python_root/name)
    boot=windows_site/'PyInstaller/bootloader/Windows-64bit-intel/runw.exe'
    if not boot.is_file():raise FileNotFoundError(boot)
    for module in PACKAGES:
        if not ((windows_site/module).is_dir() or (windows_site/(module+'.py')).is_file()):raise FileNotFoundError('Windows package: '+module)
    compiled=work/'compiled';compiled.mkdir(exist_ok=True)
    files={}
    def collect(name,source,compile_python=True):
        name=Path(name).as_posix();source=Path(source)
        if name in files:raise ValueError('Duplicate bundle path: '+name)
        if source.suffix=='.py' and compile_python:
            name=name[:-3]+'.pyc';dest=compiled/name;dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(bytecode(source,name[:-1]));source=dest
        files[name]=source
    # The bootloader initializes Python using this standard library zip.
    basezip=work/'base_library.zip'
    with zipfile.ZipFile(basezip,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for source in sorted((python_root/'Lib').rglob('*.py')):
            rel=source.relative_to(python_root/'Lib')
            if any(p in SKIP_DIRS for p in rel.parts):continue
            archive.writestr(rel.with_suffix('.pyc').as_posix(),bytecode(source,rel.as_posix()))
    collect('base_library.zip',basezip)
    for source in sorted(python_root.glob('*.dll')):collect(source.name,source)
    for source in sorted((python_root/'DLLs').iterdir()):
        if source.suffix.lower() in ('.pyd','.dll'):collect(source.name,source)
    for folder,dest in [('tcl8.6','_tcl_data'),('tk8.6','_tk_data'),('tcl8','tcl8')]:
        for source in sorted((python_root/'tcl'/folder).rglob('*')):
            if source.is_file() and not any(x in ('demos','msgs') for x in source.relative_to(python_root/'tcl'/folder).parts):
                collect(Path(dest)/source.relative_to(python_root/'tcl'/folder),source,False)
    # Keep all dynamic imports, wheel metadata, native extensions and data.
    for source in sorted(windows_site.rglob('*')):
        if not source.is_file():continue
        rel=source.relative_to(windows_site)
        if rel.parts[0].lower().startswith(('pyinstaller','pip-','setuptools','wheel-')):continue
        if any(x in ('__pycache__','tests','test') for x in rel.parts) or source.suffix.lower() in ('.pyc','.ps1','.bat','.cmd','.msi','.sfx'):continue
        if rel.as_posix()=='playwright/driver/node.exe':continue
        collect(rel,source)
    for source in sorted(root.glob('*.py')):
        if source.name=='native_entry.py':continue
        collect(source.name,source)
    for folder in ('locales','vendor','runtime','licenses'):
        for source in sorted((root/folder).rglob('*')):
            if not source.is_file():continue
            rel=source.relative_to(root)
            if any(x in ('.git','node_modules','__pycache__') for x in rel.parts):continue
            if rel.as_posix() in split_parts:continue
            collect(rel,source,False)
    if 'runtime/node.exe' in split_records:
        collect('runtime/node.exe', asset_path('runtime/node.exe', root), False)
    for name in ('dictionary_worker.mjs','dictionary_database.mjs',
                 'LICENSE','THIRD_PARTY.md','README.md','README.vi.md'):
        collect(name,root/name,False)
    for name in ('dictionary-manifest.json','japanese-romaji.json','language-rules.json'):
        collect('data/'+name,root/'data'/name,False)
    # Persist a verified compressed input outside the source tree for rebuilds.
    packed=work/'cjk.sqlite3.xz';raw=asset_path('data/cjk.sqlite3', root)
    expected=digest(raw);record=work/'dictionary-sha256.txt'
    if not packed.exists() or not record.exists() or record.read_text()!=expected:
        print('Compressing bundled dictionaries…',flush=True)
        temp=packed.with_suffix('.tmp')
        with raw.open('rb') as source,lzma.open(temp,'wb',preset=4) as dest:shutil.copyfileobj(source,dest,1024*1024)
        temp.replace(packed);record.write_text(expected)
    collect('data/cjk.sqlite3.xz',packed,False)
    count=validate_pe_dependencies(files)
    inventory={name:{'bytes':source.stat().st_size,'sha256':digest(source)} for name,source in sorted(files.items())}
    metadata=work/'WINDOWS-BUNDLE.json'
    metadata.write_text(json.dumps({'application':release,'python':'3.12.10 x64','pyinstaller':PyInstaller.__version__,
        'bytecode_magic':importlib.util.MAGIC_NUMBER.hex(),'pe_files':count,'files':inventory},ensure_ascii=False,indent=2)+'\n')
    collect('runtime/WINDOWS-BUNDLE.json',metadata,False)
    # Bootloader module order is the same as the standard PyInstaller build.
    loader=Path(PyInstaller.__file__).parent/'loader'
    entries=[]
    for module in ('pyimod01_archive','pyimod02_importers','pyimod03_ctypes','pyimod04_pywin32'):
        dest=compiled/(module+'.pyc');dest.write_bytes(bytecode(loader/(module+'.py'),module+'.py'))
        entries.append((module,str(dest),True,'m'))
    entries.append(('pyiboot01_bootstrap',str(loader/'pyiboot01_bootstrap.py'),True,'s'))
    entries.append(('native_entry',str(root/'native_entry.py'),True,'s'))
    pyz=work/'PYZ.pyz';writers.ZlibArchiveWriter(str(pyz),[])
    entries.append(('PYZ.pyz',str(pyz),False,'z'))
    for name,source in sorted(files.items()):
        binary=source.suffix.lower() in ('.dll','.pyd','.exe')
        entries.append((name,str(source),source.suffix.lower() not in ('.xz','.zip','.wasm'), 'b' if binary else 'x'))
    # Only the *target* is Windows. Avoid Linux path separators in the archive.
    was_win=writers.is_win;writers.is_win=True
    package=work/'application.pkg'
    try:writers.CArchiveWriter(str(package),entries,pylib_name='python312.dll')
    finally:writers.is_win=was_win
    exe=output/'Point-Translate.exe'
    with exe.open('wb') as dest:
        for source in (boot,package):
            with source.open('rb') as stream:shutil.copyfileobj(stream,dest,1024*1024)
    archive=CArchiveReader(str(exe))
    for name in ('python312.dll','base_library.zip','native_entry','data\\cjk.sqlite3.xz','runtime\\node.exe','_tcl_data\\init.tcl'):
        if name not in archive.toc:raise ValueError('Missing native runtime entry: '+name)
    for name in archive.toc:
        if 'bootstrap.ps1' in name or '7zsd.sfx' in name.lower():raise ValueError('Installer wrapper must not be bundled')
    releasezip=output/f'Point-Translate-{release}-Windows.zip'
    with zipfile.ZipFile(releasezip,'w',zipfile.ZIP_STORED) as z:z.write(exe,exe.name)
    with zipfile.ZipFile(releasezip) as z:
        if z.namelist()!=['Point-Translate.exe'] or z.testzip():raise ValueError('Invalid single-application ZIP')
    print(json.dumps({'windows_archive':str(releasezip),'bytes':releasezip.stat().st_size,
        'runtime_entries':len(archive.toc),'pe_files':count,'sha256':digest(releasezip)}),flush=True)
    return releasezip
