"""Immutable bundled resources and writable per-user application state."""
from __future__ import annotations
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, 'frozen', False) or os.environ.get('POINT_TRANSLATE_BUNDLED'))
BUNDLE_ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
SPLIT_BUNDLE = (BUNDLE_ROOT / 'split-assets.json').is_file()
if os.name == 'nt':
    USER_ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()/'AppData'/'Local'))) / 'PointTranslate'
    STATE_ROOT = USER_ROOT / 'app' if FROZEN or SPLIT_BUNDLE else BUNDLE_ROOT
    CACHE_ROOT = USER_ROOT / 'cache' / 'bundled-assets'
elif sys.platform == 'darwin':
    STATE_ROOT = Path.home() / 'Library/Application Support/PointTranslate'
    CACHE_ROOT = Path.home() / 'Library/Caches/PointTranslate/bundled-assets'
else:
    STATE_ROOT = Path(os.environ.get('XDG_DATA_HOME', str(Path.home()/'.local/share'))) / 'point-translate'
    CACHE_ROOT = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home()/'.cache'))) / 'point-translate/bundled-assets'
DATA_DIR = STATE_ROOT / 'data'
BROWSER_PROFILE = STATE_ROOT / 'BotChromeProfile'


def prepare_state():
    STATE_ROOT.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
