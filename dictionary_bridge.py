"""Persistent, supervised JSON-lines connection to unmodified Yomitan JS.

The bundled Windows Node runtime needs no system installation. No local HTTP
server, browser extension or online dictionary service is used.
"""
from __future__ import annotations
import atexit
import json
import os
import queue
import shutil
import subprocess
import threading
from collections import deque
from pathlib import Path

from app_paths import BUNDLE_ROOT, DATA_DIR

ROOT = BUNDLE_ROOT


class DictionaryBridge:
    def __init__(self, data=DATA_DIR, timeout=10):
        self.data = Path(data)
        self.timeout = timeout
        self._lock = threading.Lock()
        self._process = None
        self._sequence = 0
        self._closed = False
        self._errors = deque(maxlen=12)
        self._start()
        atexit.register(self.close)

    def _start(self):
        bundled_node = ROOT / ('runtime/node.exe' if os.name == 'nt' else 'runtime/node')
        node = str(bundled_node) if bundled_node.is_file() else shutil.which('node')
        if not node or not Path(node).is_file():
            raise RuntimeError('Missing runtime/node.exe. Extract the complete ZIP.')
        manifest_path = self.data / 'dictionary-manifest.json'
        if manifest_path.exists():
            payload = json.loads(manifest_path.read_text(encoding='utf8')).get('payload')
            if payload:
                target = self.data / 'cjk.sqlite3'
                installed = False
                if target.exists() and target.stat().st_size == payload['uncompressed_bytes']:
                    with target.open('rb') as handle:
                        header = handle.read(100)
                    installed = (header[:16] == b'SQLite format 3\0' and
                                 int.from_bytes(header[60:64], 'big') == 3)
                if not installed:
                    result = subprocess.run([node, str(ROOT / 'install_dictionaries.mjs'), str(self.data.resolve())],
                        cwd=ROOT, encoding='utf8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    if result.returncode:
                        raise RuntimeError('Cannot unpack offline dictionaries. See the setup console; keep all data files together.')
        messages = queue.Queue()
        self._process = subprocess.Popen(
            [node, '--disable-warning=ExperimentalWarning', str(ROOT / 'dictionary_worker.mjs'),
             str(self.data / 'cjk.sqlite3')], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, encoding='utf8', errors='replace', bufsize=1,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), cwd=ROOT)
        self._messages = messages

        def read_output(process):
            try:
                with process.stdout:
                    for line in process.stdout:
                        try:
                            messages.put(json.loads(line))
                        except ValueError:
                            self._errors.append(line.rstrip())
            finally:
                messages.put({'error': 'Dictionary worker exited', 'exited': True})

        def read_errors(process):
            with process.stderr:
                for line in process.stderr:
                    self._errors.append(line.rstrip())

        threading.Thread(target=read_output, args=(self._process,), daemon=True).start()
        threading.Thread(target=read_errors, args=(self._process,), daemon=True).start()
        try:
            message = messages.get(timeout=self.timeout)
        except queue.Empty:
            self._stop()
            raise RuntimeError('Dictionary worker startup timed out') from None
        if not message.get('ready'):
            self._stop()
            raise RuntimeError('Cannot load dictionary engine: ' + '\n'.join(self._errors))

    def _stop(self):
        process, self._process = self._process, None
        if process is not None:
            if process.stdin:
                try:
                    process.stdin.close()
                except OSError:
                    pass
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)

    def request(self, action, **values):
        with self._lock:
            if self._closed:
                raise RuntimeError('Dictionary bridge is closed')
            for attempt in range(2):
                try:
                    if self._process is None or self._process.poll() is not None:
                        self._stop()
                        self._start()
                    self._sequence += 1
                    request_id = self._sequence
                    self._process.stdin.write(json.dumps(dict(values, id=request_id, action=action), ensure_ascii=False) + '\n')
                    self._process.stdin.flush()
                    response = self._messages.get(timeout=self.timeout)
                    if response.get('exited'):
                        raise BrokenPipeError(response['error'])
                    if response.get('id') != request_id:
                        raise BrokenPipeError('Dictionary response sequence mismatch')
                    if 'error' in response:
                        raise RuntimeError(response['error'])
                    return response['result']
                except (OSError, queue.Empty):
                    self._stop()
                    if attempt:
                        raise RuntimeError('Dictionary worker failed or timed out: ' + '\n'.join(self._errors)) from None

    def close(self):
        with self._lock:
            self._closed = True
            self._stop()

    def restart(self):
        """Reload installed dictionary maps and read-only row caches in place."""
        with self._lock:
            if self._closed:
                raise RuntimeError('Dictionary bridge is closed')
            self._stop()
            self._start()
