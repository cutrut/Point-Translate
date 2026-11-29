# macOS / Linux

This source includes Jitendex, KRDICT EN (Korean–English) and CC-CEDICT. Existing native archives from earlier releases keep their original dictionaries. Offline lookup uses local dictionaries; DeepL needs Chrome/Chromium and internet. Keys and usage: [README.md](README.md).

- **macOS 13+:** choose arm64 for Apple Silicon or x86_64 for Intel. Extract the ZIP, move `.app` to Applications, then open it. Allow Screen Recording and Accessibility/Input Monitoring, then restart. The packages are ad-hoc signed, not Apple-notarised; review the app and use **Open Anyway** if blocked. macOS runtime testing has not been performed here.
- **Linux x86_64:** requires **X11/Xorg and glibc 2.38+**. Extract the tar.gz and run `Point-Translate`. The executable bit is preserved; enable it in file properties if needed. The first GUI launch creates an application-menu entry for pinning. Keep the executable in a permanent location. Wayland and ARM Linux are not included.
- Python/Node are bundled in the native packages. OCR uses Apple Vision on Mac and bundled Tesseract on Linux, so recognition can differ from Windows. Install a CJK font if characters appear as boxes. Portable virtual-pointer movement uses its configured keys; Windows Raw Input mouse movement is unavailable. Hotkeys can also reach the foreground application.
- The first launch prepares the offline database; later launches reuse it. Keep about **2 GB free**. Linux's one-file runtime is extracted temporarily on each launch.
- Data/logs: Mac `~/Library/Application Support/PointTranslate/`; Linux `$XDG_DATA_HOME/point-translate/` or `~/.local/share/point-translate/`.

Build inputs and scripts are in `build_tools/`; Python dependencies are in `requirements-portable.txt`. Linux uses `python -m PyInstaller build_tools/linux.spec`; macOS assembly uses `build_tools/build_macos.py --help`. See `PORTABLE-VALIDATION.json` for the scope of earlier runtime tests; a rebuilt package needs its own launch check.
