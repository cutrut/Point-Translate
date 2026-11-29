"""Optional native smoke check; suspends only a disposable process it creates.

Run from the app folder: py -3.12 tools/windows_pause_smoke.py
This verifies process pause/recovery, not game/anti-cheat compatibility.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from process_pause import GuardianSession


def wait_until(check, timeout=6):
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(.03)
    raise AssertionError('Native process check timed out')


def main():
    if os.name != 'nt':
        print('Run this optional check on Windows / Python 3.12 x64.')
        return 1
    heartbeat = "import sys,time; f=open(sys.argv[1],'ab',buffering=0)\nwhile True:\n f.write(b'.'); time.sleep(.03)"
    with tempfile.TemporaryDirectory(prefix='point-translate-pause-') as directory:
        path = Path(directory)/'heartbeat'
        child = subprocess.Popen([sys.executable, '-u', '-c', heartbeat, str(path)])
        session = None
        try:
            wait_until(lambda: path.exists() and path.stat().st_size > 2)
            session = GuardianSession(child.pid)
            before = path.stat().st_size
            time.sleep(.3)
            assert path.stat().st_size == before, 'Target continued executing while paused'
            session.resume()
            session = None
            wait_until(lambda: path.stat().st_size > before)
            print('PASS: target heartbeat stops and resumes.')

            # A new owner exits without cleanup. Its independent guardian must
            # restore this same disposable target after the owner's process exit.
            owner_code = (
                'import os,sys; from process_pause import GuardianSession; '
                's=GuardianSession(int(sys.argv[1])); print("paused",flush=True); os._exit(0)')
            before = path.stat().st_size
            owner = subprocess.run([sys.executable, '-u', '-c', owner_code, str(child.pid)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=15)
            if owner.returncode or 'paused' not in owner.stdout:
                raise AssertionError(owner.stderr or 'Guardian owner did not pause successfully')
            wait_until(lambda: path.stat().st_size > before+2)
            print('PASS: guardian restores target after owner exits without cleanup.')
        finally:
            if session is not None:
                session.resume()
            child.terminate()
            child.wait(timeout=5)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
