# Build the embedded Windows application

Use Python 3.12 (the shipped interpreter is official CPython 3.12.10 x64) and
PyInstaller **6.22.3**. Target inputs must be Windows x64. `native_build.py`
constructs the documented PyInstaller archives explicitly from those inputs;
it does not run host-platform Analysis or collect host extension modules.
Host and target must share Python 3.12 bytecode magic.

1. Obtain the full Windows Python 3.12.10 distribution, including Lib, DLLs,
   Tcl/Tk, python312.dll, python3.dll, vcruntime140.dll and vcruntime140_1.dll.
   Official MSI URLs and SHA-256 values are in `runtime/WINDOWS-SOURCE.json`.
   An installed official Windows Python directory also provides these inputs.
2. Install `pyinstaller==6.22.3` and `pefile` in the build interpreter. Prepare
   a separate target directory with the Windows wheels and pure Python packages
   pinned in `requirements.txt`, plus the Windows PyInstaller 6.22.3 wheel.
   For Windows, `py -3.12 -m pip install --target C:\build\windows-site -r
   requirements.txt pyinstaller==6.22.3` prepares that directory.
   On Linux, download wheels for `win_amd64/cp312`; build the source-only pure
   Python packages as universal wheels and extract their purelib contents.
   Never use Linux NumPy, Pillow, greenlet or a Linux bootloader in the target.
3. From the project folder:

```bat
py -3.12 tools\build_release.py --windows-python C:\Python312 --windows-site C:\build\windows-site --work-dir C:\build\point-cache --output-dir C:\build\release
```

The work directory must be outside the source tree. It caches compressed
dictionary data and bytecode. The output contains the source ZIP, one-EXE
Windows ZIP and SHA256SUMS. Nothing invokes a Python installer at app startup.

The builder checks x64 PE headers and imported DLL dependencies, all recorded
dictionary/vendor hashes, embedded runtime entries, ZIP CRC and one file in the
Windows ZIP. The EXE contains `runtime/WINDOWS-BUNDLE.json` with file digests.
These structural checks do **not** replace launching it on native Windows.
Run the release in a clean Windows user profile without system Python, then
verify Controls, offline dictionary, OCR, copying, DeepL and pause/restore.

To include actual artifact checks in the test suite, set
`POINT_TRANSLATE_APPLICATION` to the generated `Point-Translate.exe` and run
`py -3.12 -m unittest discover -s tests -v` with PyInstaller installed.
