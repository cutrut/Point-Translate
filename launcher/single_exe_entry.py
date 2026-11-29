"""Run the original application inside its native Windows GUI host."""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    os.chdir(root)
    os.environ.setdefault('PYTHONUTF8', '1')
    worker_python = os.environ.get('POINT_TRANSLATE_PYTHON_EXE')
    if worker_python:
        # Guardian workers must use the installed interpreter, not restart the GUI host.
        sys.executable = worker_python
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    # The native launcher redirects these handles. Keep manual pythonw runs usable too.
    for name in ('stdout', 'stderr'):
        stream = getattr(sys, name)
        if stream is None:
            setattr(sys, name, open(root.parent / 'startup.log', 'a', encoding='utf-8', errors='backslashreplace', buffering=1))
        elif hasattr(stream, 'reconfigure'):
            # A Windows GUI host can initialize these as CP1252 even after the
            # OS environment was changed. Configure the actual streams directly.
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')
    if sys.stdin is None:
        sys.stdin = open(os.devnull, encoding='utf-8')
    try:
        from windows_identity import configure
        configure()
        from desktop_launcher import main as start_original_app
        return start_original_app() or 0
    except SystemExit as error:
        if error.code is None:
            return 0
        if isinstance(error.code, int):
            return error.code
        print(error.code, file=sys.stderr)
        return 1
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    status = main()
    if os.environ.get('POINT_TRANSLATE_EMBEDDED') == '1':
        # SystemExit is handled by PyErr_Print through Py_Exit, which terminates
        # the entire C host. Publish the status and let Py_Main return normally.
        os.environ['POINT_TRANSLATE_EXIT_CODE'] = str(status)
    else:
        raise SystemExit(status)
