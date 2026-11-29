"""Loaded by the native py2app application launcher."""
import os
from pathlib import Path
import sys

resources = Path(os.environ['RESOURCEPATH'])
framework = resources.parent/'Frameworks/Python.framework/Versions/3.12'
os.environ['TCL_LIBRARY'] = str(framework/'lib/tcl8.6')
os.environ['TK_LIBRARY'] = str(framework/'lib/tk8.6')
os.environ['PLAYWRIGHT_NODEJS_PATH'] = str(resources/'app/runtime/node')
os.environ['POINT_TRANSLATE_BUNDLED'] = '1'
sys.frozen = True
sys.executable = str(resources.parent/'MacOS/PointTranslate')
sys.path.insert(0, str(resources/'app'))
sys.path.insert(1, str(resources/'lib/python3.12/site-packages'))
os.chdir(Path.home())
from portable_entry import main
result = main()
if result:
    raise RuntimeError('Point & Translate could not start. Check its startup.log in ~/Library/Application Support/PointTranslate.')
