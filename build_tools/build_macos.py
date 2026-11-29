"""Assemble native .app bundles from official Python framework and macOS wheels.

May run on Linux: no Linux executable is placed inside either macOS app.
Requires lief and the rcodesign executable for ad-hoc signatures.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import zipfile

MACH_MAGICS = {b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'}


def copy_app(source, target, platform):
    target.mkdir(parents=True, exist_ok=True)
    if (source/'split-assets.json').is_file():
        shutil.copy2(source/'split-assets.json', target/'split-assets.json')
    for path in source.glob('*.py'):
        shutil.copy2(path, target/path.name)
    for pattern in ('*.mjs',):
        for path in source.glob(pattern):
            shutil.copy2(path, target/path.name)
    for folder in ('data', 'vendor', 'locales'):
        shutil.copytree(source/folder, target/folder, ignore=shutil.ignore_patterns('cjk.sqlite3', 'cjk.marisa', '__pycache__'))
    runtime = target/'runtime'
    runtime.mkdir()
    shutil.copy2(source/'runtime'/platform/'node', runtime/'node')
    for name in ('point-translate.png', 'NODE-LICENSE', 'NODE-SOURCE.json'):
        shutil.copy2(source/'runtime'/name, runtime/name)
    shutil.copytree(source/'runtime/licenses', runtime/'licenses')
    for name in ('LICENSE', 'THIRD_PARTY.md', 'PORTABLE.md'):
        if (source/name).exists(): shutil.copy2(source/name, target/name)


def build(source, output, framework_source, wheels, stub_wheel, arch, codesign):
    import lief
    app = output/f'Point-Translate-macOS-{arch}'/'Point & Translate.app'
    if app.exists(): shutil.rmtree(app)
    contents = app/'Contents'
    resources = contents/'Resources'
    macos = contents/'MacOS'
    resources.mkdir(parents=True)
    macos.mkdir()
    framework = contents/'Frameworks/Python.framework'
    version = framework/'Versions/3.12'
    version.mkdir(parents=True)
    shutil.copy2(framework_source/'Versions/3.12/Python', version/'Python')
    original = framework_source/'Versions/3.12'
    for path in (original/'lib').iterdir():
        if path.name in ('python3.12', 'pkgconfig') or path.suffix == '.a' or path.is_symlink(): continue
        if path.is_dir(): shutil.copytree(path, version/'lib'/path.name, ignore=shutil.ignore_patterns('*.a','*.h','*.c','*.sh'))
        else:
            (version/'lib').mkdir(exist_ok=True)
            shutil.copy2(path, version/'lib'/path.name)
    # Preserve relative dylib aliases used by the official framework.
    for path in (original/'lib').iterdir():
        if path.is_symlink() and path.suffix == '.dylib':
            destination = version/'lib'/path.name
            link = os.readlink(path)
            if link.startswith('/'): continue
            destination.symlink_to(link)
    shutil.copytree(original/'Resources', version/'Resources', ignore=shutil.ignore_patterns('Python.app', '__pycache__'))
    (framework/'Versions/Current').symlink_to('3.12')
    (framework/'Python').symlink_to('Versions/Current/Python')
    (framework/'Resources').symlink_to('Versions/Current/Resources')
    stdlib = resources/'lib/python3.12'
    shutil.copytree(original/'lib/python3.12', stdlib,
        ignore=shutil.ignore_patterns('site-packages', 'test', 'tests', 'idlelib', 'ensurepip', 'turtledemo', '__pycache__', 'config-*'))
    packages = stdlib/'site-packages'
    packages.mkdir()
    for wheel in sorted(wheels.glob('*.whl')):
        with zipfile.ZipFile(wheel) as archive:
            for item in archive.infolist():
                if item.filename.endswith('/') or '/tests/' in item.filename or item.filename == 'playwright/driver/node': continue
                destination = packages/item.filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(item))
                if item.external_attr >> 16 & 0o111:
                    destination.chmod(0o755)
    with zipfile.ZipFile(stub_wheel) as archive:
        (macos/'PointTranslate').write_bytes(archive.read(f'py2app/apptemplate/prebuilt/main-{arch}'))
    (macos/'PointTranslate').chmod(0o755)
    shutil.copy2(original/'bin/python3.12', macos/'python')
    shutil.copy2(source/'build_tools/macos_bootstrap.py', resources/'portable_bootstrap.py')
    shutil.copy2(source/'runtime/point-translate.icns', resources/'PointTranslate.icns')
    copy_app(source, resources/'app', 'darwin-'+('arm64' if arch=='arm64' else 'x64'))
    info = dict(CFBundleExecutable='PointTranslate', CFBundleName='Point & Translate',
        CFBundleDisplayName='Point & Translate', CFBundleIdentifier='app.pointtranslate.desktop',
        CFBundleVersion='5.11.1', CFBundleShortVersionString='5.11.1', CFBundlePackageType='APPL',
        CFBundleSignature='PTra', CFBundleIconFile='PointTranslate.icns', LSMinimumSystemVersion='13.0',
        NSHighResolutionCapable=True, NSPrincipalClass='NSApplication',
        NSScreenCaptureUsageDescription='Read the word under your pointer for translation.',
        NSInputMonitoringUsageDescription='Use your configured global lookup and selection keys.',
        NSAccessibilityUsageDescription='Use global keys while reading another application.',
        PyRuntimeLocations=['@executable_path/../Frameworks/Python.framework/Versions/3.12/Python'],
        PyMainFileNames=['portable_bootstrap'], PyExecutableName='python',
        PyResourcePackages=['lib/python3.12', 'lib/python3.12/lib-dynload', 'lib/python3.12/site-packages'],
        PyOptions={'use_pythonpath':False, 'optimize':0})
    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
    (contents/'PkgInfo').write_bytes(b'APPLPTra')
    # Strip unused architecture; relocate official framework references.
    count, library_refs = 0, []
    cpu = lief.MachO.Header.CPU_TYPE.ARM64 if arch == 'arm64' else lief.MachO.Header.CPU_TYPE.X86_64
    for path in sorted(contents.rglob('*')):
        if not path.is_file() or path.is_symlink(): continue
        with path.open('rb') as stream: magic = stream.read(4)
        if magic not in MACH_MAGICS: continue
        parsed = lief.MachO.parse(str(path))
        binary = next((b for b in parsed if b.header.cpu_type == cpu), None)
        if binary is None: raise RuntimeError(f'{path}: missing {arch} code')
        for lib in binary.libraries:
            name = lib.name
            prefix = '/Library/Frameworks/Python.framework/'
            if lib.command == lief.MachO.LoadCommand.TYPE.ID_DYLIB:
                lib.name = '@loader_path/'+path.name
            elif name.startswith(prefix):
                target = framework/name[len(prefix):]
                if not target.exists(): raise RuntimeError(f'Missing framework library: {target}')
                lib.name = '@loader_path/'+os.path.relpath(target, path.parent)
            elif name.startswith('/') and not name.startswith(('/System/Library/', '/usr/lib/')):
                raise RuntimeError(f'Unbundled library: {path}: {name}')
            library_refs.append({'file':str(path.relative_to(contents)), 'library':lib.name})
        if binary.has_code_signature: binary.remove_signature()
        mode = path.stat().st_mode
        rebuilt = Path(str(path)+'.rebuilt')
        binary.write(str(rebuilt))
        if not rebuilt.is_file(): raise RuntimeError(f'Cannot rebuild Mach-O: {path}')
        os.replace(rebuilt, path)
        path.chmod(mode | stat.S_IWUSR)
        count += 1
    report = {'architecture':arch,'macho_files':count,'libraries':library_refs,
              'python':'3.12.10','runtime_launch_test':'requires macOS; not performed on Linux'}
    (resources/'app/runtime/MACOS-BUNDLE.json').write_text(json.dumps(report, indent=2))
    subprocess.run([str(codesign), 'sign', '--binary-identifier', 'app.pointtranslate.desktop', str(app)], check=True)
    print('Built', app, count, 'native binaries', flush=True)
    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=Path(__file__).resolve().parent.parent)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--framework',type=Path,required=True)
    parser.add_argument('--wheels',type=Path,required=True)
    parser.add_argument('--stub-wheel',type=Path,required=True)
    parser.add_argument('--arch',choices=['arm64','x86_64'],required=True)
    parser.add_argument('--codesign',type=Path,required=True)
    a=parser.parse_args()
    build(a.source,a.output,a.framework,a.wheels,a.stub_wheel,a.arch,a.codesign)
