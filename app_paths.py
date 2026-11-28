"""Immutable bundled resources and writable per-user application state."""
from __future__ import annotations
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, 'frozen', False))
BUNDLE_ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
STATE_ROOT = (Path(os.environ.get('LOCALAPPDATA', str(Path.home()/'AppData'/'Local'))) / 'PointTranslate' / 'app') if FROZEN else BUNDLE_ROOT
DATA_DIR = STATE_ROOT / 'data'
BROWSER_PROFILE = STATE_ROOT / 'BotChromeProfile'


def prepare_state():
    STATE_ROOT.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
