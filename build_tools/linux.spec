from pathlib import Path
import importlib.util
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

root = Path(SPECPATH).parent
resources = [(str(root/folder), folder) for folder in ('data','locales','vendor')]
resources += [(str(root/name),'.') for name in ('dictionary_worker.mjs','dictionary_database.mjs','LICENSE','THIRD_PARTY.md','PORTABLE.md')]
if (root/'split-assets.json').is_file():
    resources.append((str(root/'split-assets.json'), '.'))
resources += [(str(root/'runtime'/name),'runtime') for name in ('node','point-translate.png','NODE-LICENSE','NODE-SOURCE.json')]
resources += [(str(root/'runtime/tessdata'),'runtime/tessdata')]
resources += [(str(root/'runtime/licenses'),'runtime/licenses')]
resources += collect_data_files('playwright', excludes=['driver/node'])
resources += collect_data_files('mss')
import tesserocr
ocr_libs = Path(tesserocr.__file__).parent.parent/'tesserocr.libs'
binaries = [(str(p),'tesserocr.libs') for p in ocr_libs.glob('*.so*')]
hidden = collect_submodules('Xlib') + collect_submodules('mss')
hidden += ['pynput.keyboard._xorg','pynput.mouse._xorg','pynput._util.xorg','tesserocr.tesserocr',
           'playwright.sync_api','PIL.ImageTk','portable_ocr','portable_platform','posix_pause']
a = Analysis([str(root/'portable_entry.py')], pathex=[str(root)], binaries=binaries,
    datas=resources, hiddenimports=hidden,
    excludes=['oneocr','pyautogui','cv2','torch','matplotlib','pandas','scipy','IPython','pytest'],
    noarchive=False)
# Playwright's helper honors PLAYWRIGHT_NODEJS_PATH; keep one native Node runtime.
a.binaries = [item for item in a.binaries if item[0] != 'playwright/driver/node']
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='Point-Translate',
    debug=False, strip=False, upx=False, console=True)
