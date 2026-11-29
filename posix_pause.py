"""POSIX process handles validated by identity, used by the existing guardian."""
from __future__ import annotations
import os
import sys


class PosixProcesses:
    def open(self, pid, *, suspend=False):
        import psutil
        process = psutil.Process(pid)
        return process, int(process.create_time() * 1_000_000)

    def close(self, handle):
        pass

    def alive(self, handle):
        try:
            process, identity = handle
            return process.is_running() and int(process.create_time()*1_000_000) == identity and process.status() != 'zombie'
        except Exception:
            return False

    def started(self, handle):
        return handle[1]

    def name(self, handle):
        return handle[0].name()

    def check_target(self, pid, handle):
        if pid in (0,1,os.getpid(),os.getppid()):
            raise OSError('Select the game or reading application first.')
        process = handle[0]
        if process.uids().real != os.geteuid():
            raise PermissionError('Only applications belonging to the current user can be paused.')
        name = process.name()
        blocked = {'systemd','dbus-daemon','dbus-broker','Xorg','Xwayland','gnome-shell',
                   'kwin_wayland','kwin_x11','plasmashell','cinnamon','WindowServer',
                   'loginwindow','launchd','Dock','Finder'}
        if name in blocked:
            raise OSError('Select the game or reading application first.')
        return name

    def suspend(self, handle):
        if not self.alive(handle):
            raise OSError('The selected application has exited.')
        handle[0].suspend()

    def resume(self, handle):
        if self.alive(handle):
            handle[0].resume()


def foreground_pid():
    if sys.platform == 'darwin':
        from AppKit import NSWorkspace
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        return int(front.processIdentifier()) if front else None
    from Xlib import X, display
    connection = display.Display()
    try:
        root = connection.screen().root
        active = root.get_full_property(connection.intern_atom('_NET_ACTIVE_WINDOW'), X.AnyPropertyType)
        window_id = int(active.value[0]) if active and len(active.value) else 0
        if not window_id:
            focus = connection.get_input_focus().focus
            window_id = getattr(focus, 'id', 0)
        for _ in range(12):
            if not window_id:
                return None
            window = connection.create_resource_object('window', window_id)
            prop = window.get_full_property(connection.intern_atom('_NET_WM_PID'), X.AnyPropertyType)
            if prop is not None and len(prop.value):
                return int(prop.value[0])
            parent = window.query_tree().parent
            if parent.id == window_id or parent.id == root.id:
                return None
            window_id = parent.id
    finally:
        connection.close()
