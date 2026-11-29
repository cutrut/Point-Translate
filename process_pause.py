"""Suspend/resume one foreground Windows process with an independent guardian.

Only the guardian changes the suspend count. It retains real process handles,
resumes on pipe EOF / owner exit, and never follows a recycled PID.
There is no DLL injection, debugging attachment, or anti-cheat bypass.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path


def foreground_pid():
    if os.name != 'nt':
        from posix_pause import foreground_pid as native_foreground_pid
        return native_foreground_pid()
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid = wintypes.DWORD()
    hwnd = user.GetForegroundWindow()
    if hwnd:
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def process_name(pid):
    api = _process_api()
    handle = api.open(pid)
    try:
        return api.name(handle)
    finally:
        api.close(handle)


class WindowsProcesses:
    def __init__(self):
        if os.name != 'nt':
            raise OSError('Process pause requires Windows.')
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        self.wt = wintypes
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.ntdll = ctypes.WinDLL('ntdll', use_last_error=True)
        self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel.CloseHandle.restype = wintypes.BOOL
        self.kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.kernel.WaitForSingleObject.restype = wintypes.DWORD
        self.kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                        wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self.kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self.kernel.GetProcessTimes.argtypes = [wintypes.HANDLE]+[ctypes.POINTER(wintypes.FILETIME)]*4
        self.kernel.GetProcessTimes.restype = wintypes.BOOL
        self.kernel.IsProcessCritical.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        self.kernel.IsProcessCritical.restype = wintypes.BOOL
        for name in ('NtSuspendProcess', 'NtResumeProcess'):
            func = getattr(self.ntdll, name)
            func.argtypes = [wintypes.HANDLE]
            func.restype = ctypes.c_long
        self.ntdll.RtlNtStatusToDosError.argtypes = [ctypes.c_long]
        self.ntdll.RtlNtStatusToDosError.restype = wintypes.ULONG

    def close(self, handle):
        if handle:
            self.kernel.CloseHandle(handle)

    def open(self, pid, *, suspend=False):
        # QUERY_LIMITED_INFORMATION | SYNCHRONIZE, plus SUSPEND_RESUME only for target.
        handle = self.kernel.OpenProcess(0x101000 | (0x0800 if suspend else 0), False, pid)
        if not handle:
            raise self.ct.WinError(self.ct.get_last_error())
        return handle

    def alive(self, handle):
        return self.kernel.WaitForSingleObject(handle, 0) == 0x102

    def started(self, handle):
        values = [self.wt.FILETIME() for _ in range(4)]
        if not self.kernel.GetProcessTimes(handle, *(self.ct.byref(v) for v in values)):
            raise self.ct.WinError(self.ct.get_last_error())
        return values[0].dwHighDateTime << 32 | values[0].dwLowDateTime

    def name(self, handle):
        buffer = self.ct.create_unicode_buffer(32768)
        size = self.wt.DWORD(len(buffer))
        if not self.kernel.QueryFullProcessImageNameW(handle, 0, buffer, self.ct.byref(size)):
            raise self.ct.WinError(self.ct.get_last_error())
        return Path(buffer.value).name

    def check_target(self, pid, handle):
        if pid in (0, 4, os.getpid(), os.getppid()):
            raise OSError('Select the game or reading application first.')
        critical = self.wt.BOOL()
        if not self.kernel.IsProcessCritical(handle, self.ct.byref(critical)):
            raise self.ct.WinError(self.ct.get_last_error())
        blocked = {'csrss.exe', 'smss.exe', 'wininit.exe', 'services.exe', 'lsass.exe',
                   'winlogon.exe', 'dwm.exe', 'explorer.exe', 'fontdrvhost.exe'}
        name = self.name(handle)
        if critical.value or name.lower() in blocked:
            raise OSError('Select the game or reading application first.')
        return name

    def suspend(self, handle):
        status = self.ntdll.NtSuspendProcess(handle)
        if status < 0:
            raise self.ct.WinError(self.ntdll.RtlNtStatusToDosError(status))

    def resume(self, handle):
        status = self.ntdll.NtResumeProcess(handle)
        if status < 0:
            raise self.ct.WinError(self.ntdll.RtlNtStatusToDosError(status))


def _process_api():
    if os.name == 'nt':
        return WindowsProcesses()
    from posix_pause import PosixProcesses
    return PosixProcesses()


def _read_lines(stream, messages):
    try:
        for line in stream:
            messages.put(line)
    finally:
        messages.put(None)


def _emit(event, **fields):
    print(json.dumps({'event': event, **fields}), flush=True)


def run_guardian(owner_pid, target_pid, expected_start, api=None, commands=None, emit=_emit):
    """The separate process owns exactly one successful suspend/resume pair."""
    api = api or _process_api()
    owner = target = None
    suspended = False
    try:
        owner = api.open(owner_pid)
        target = api.open(target_pid, suspend=True)
        if not api.alive(owner) or not api.alive(target) or api.started(target) != expected_start:
            raise OSError('The selected process has exited.')
        name = api.check_target(target_pid, target)
        if commands is None:
            commands = queue.Queue()
            threading.Thread(target=_read_lines, args=(sys.stdin, commands), daemon=True).start()
        emit('ready', name=name)
        while api.alive(owner) and api.alive(target):
            try:
                command = commands.get(timeout=0.10)
            except queue.Empty:
                continue
            if command is None:
                break
            command = command.strip()
            if command == 'suspend' and not suspended:
                # Parent may have died between receiving a command and this call.
                if not api.alive(owner):
                    break
                api.suspend(target)
                suspended = True
                emit('paused', name=name)
            elif command == 'resume':
                if suspended:
                    api.resume(target)
                    suspended = False
                emit('resumed', name=name)
                return
    except Exception as error:
        emit('error', message=str(error))
    finally:
        try:
            if suspended and target and api.alive(target):
                api.resume(target)
                emit('resumed', reason='owner closed')
        finally:
            api.close(target)
            api.close(owner)


class GuardianSession:
    def __init__(self, pid):
        api = _process_api()
        target = api.open(pid, suspend=True)
        self.process = None
        self.responses = queue.Queue()
        try:
            self.name = api.check_target(pid, target)
            self.pid = pid
            started = api.started(target)
            command = ([sys.executable, '--pause-guardian'] if getattr(sys, 'frozen', False)
                       else [sys.executable, '-u', str(Path(__file__).resolve()), '--guardian'])
            self.process = subprocess.Popen(
                command + [str(os.getpid()), str(pid), str(started)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding='utf8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            threading.Thread(target=_read_lines, args=(self.process.stdout, self.responses), daemon=True).start()
            self._receive('ready')
            self._send('suspend')
            self._receive('paused')
        except Exception:
            # Closing the control pipe tells the guardian to restore before exit,
            # even when the acknowledgement was lost. Never kill the guardian.
            self._release_pipe()
            if self.process is not None:
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            raise
        finally:
            api.close(target)

    def _send(self, command):
        self.process.stdin.write(command+'\n')
        self.process.stdin.flush()

    def _receive(self, expected):
        try:
            line = self.responses.get(timeout=5)
        except queue.Empty:
            raise OSError('The pause guardian did not respond.') from None
        if line is None:
            raise OSError('The selected process or pause guardian has exited.')
        message = json.loads(line)
        if message['event'] == 'error':
            raise OSError(message['message'])
        if message['event'] != expected:
            raise OSError(f'Unexpected pause response: {message["event"]}')

    def _release_pipe(self):
        if self.process is not None and self.process.stdin is not None:
            try:
                self.process.stdin.close()
            except OSError:
                pass

    def alive(self):
        return self.process.poll() is None

    def resume(self):
        try:
            if self.alive():
                self._send('resume')
                self._receive('resumed')
        finally:
            self._release_pipe()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            raise OSError('The pause guardian is still restoring the selected process.') from None


@dataclass(frozen=True)
class PauseStatus:
    paused: bool = False
    name: str = ''
    message: str = 'Use the pause key while the game is in front; press it again to resume.'
    message_key: str = 'pause_idle'
    message_values: tuple = ()


class PauseController:
    """Serialize process operations away from Tk and the low-level keyboard hook."""
    def __init__(self, session_factory=GuardianSession):
        self._factory = session_factory
        self._queue = queue.Queue()
        self._lock = threading.Lock()
        self._status = PauseStatus()
        self._session = None
        self._closed = False
        self._worker = threading.Thread(target=self._run, name='process-pause', daemon=True)
        self._worker.start()

    @property
    def status(self):
        with self._lock:
            return self._status

    def _publish(self, status):
        with self._lock:
            self._status = status
        print('[Pause]', status.message, flush=True)

    def toggle(self, pid=None):
        if not self._closed:
            # Capture the target when the key is pressed, before a worker delay
            # or Alt-Tab can change Windows' foreground window.
            self._queue.put(('toggle', pid if pid is not None else foreground_pid()))

    def _resume(self):
        session = self._session
        if session is not None:
            session.resume()
            self._session = None
            self._publish(PauseStatus(message=f'Running: {session.name}', message_key='running_status',
                                      message_values=(('name', session.name),)))

    def _run(self):
        try:
            while True:
                try:
                    action, pid = self._queue.get(timeout=0.2)
                except queue.Empty:
                    if self._session is not None and not self._session.alive():
                        self._session = None
                        self._publish(PauseStatus(message='The paused application has exited.', message_key='paused_exited'))
                    continue
                if action == 'close':
                    return
                try:
                    if self._session is not None:
                        self._resume()
                    elif pid is None or pid == os.getpid():
                        raise OSError('Select the game first, then press the pause key.')
                    else:
                        self._session = self._factory(pid)
                        self._publish(PauseStatus(True, self._session.name,
                                                 f'Paused: {self._session.name}. Press the pause key again to resume.',
                                                 'paused_status', (('name', self._session.name),)))
                except Exception as error:
                    self._publish(PauseStatus(self._session is not None,
                                             self._session.name if self._session else '',
                                             f'Cannot change pause state: {error}', 'pause_error', (('error', str(error)),)))
                finally:
                    self._queue.task_done()
        finally:
            try:
                self._resume()
            except Exception as error:
                print('[Pause] Guardian will restore the application:', error, flush=True)

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._queue.put(('close', None))
        self._worker.join(timeout=6)


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == '--guardian':
        run_guardian(*(int(value) for value in sys.argv[2:]))
    else:
        print('Start Point & Translate to use the pause control.')
