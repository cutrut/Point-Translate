"""Open the dedicated Chrome session before entering the normal application."""
from __future__ import annotations
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
import point_and_translate as app
from app_paths import BROWSER_PROFILE


def browser_ready():
    try:
        with urllib.request.urlopen('http://127.0.0.1:9222/json/version', timeout=0.5) as response:
            return bool(json.load(response).get('webSocketDebuggerUrl'))
    except (OSError, ValueError):
        return False


def ensure_browser():
    if app.TRANSLATE_BACKEND != 'deepl_web' or app.DEEPL_WEB_CDP_URL.rstrip('/') != 'http://127.0.0.1:9222':
        return True  # A user-configured remote/desktop backend owns its startup.
    if browser_ready():
        return True
    chrome = app._chrome_path()
    if not chrome:
        return False
    profile = str(BROWSER_PROFILE)
    subprocess.Popen([chrome, '--remote-debugging-port=9222', '--user-data-dir=' + profile,
                      'https://www.deepl.com/en/translator'], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for _ in range(30):
        if browser_ready():
            return True
        time.sleep(0.25)
    return False


def main():
    if '--settings' not in sys.argv and not ensure_browser():
        print('DeepL Chrome is not ready yet. Check the browser window before translating.')
    return app.main()


if __name__ == '__main__':
    raise SystemExit(main())
