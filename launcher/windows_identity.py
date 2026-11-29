"""Give the original Tk windows the installed application's icon and activation tag.

The native host and Start-menu shortcut share PointTranslate.Desktop. They own
taskbar grouping/pinning; Tk only needs its window icon and restore marker.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import functools
import os
from pathlib import Path

APP_ID = 'PointTranslate.Desktop'


def install_window_hooks(tk, icon_path, user32, on_ready=None):
    original_init = tk.Tk.__init__
    if getattr(original_init, '_point_translate_identity', False):
        return

    @functools.wraps(original_init)
    def initialize(window, *args, **kwargs):
        original_init(window, *args, **kwargs)
        window.iconbitmap(str(icon_path))
        window.iconbitmap(default=str(icon_path))
        tagged = set()

        def mapped(event):
            if event.widget is not window:
                return
            # winfo_id identifies Tk's client child. GA_ROOT obtains the actual taskbar HWND.
            hwnd = user32.GetAncestor(window.winfo_id(), 2)
            if hwnd:
                user32.SetPropW(hwnd, 'PointTranslate.MainWindow', ctypes.c_void_p(1))
                tagged.add(hwnd)
                if on_ready is not None:
                    on_ready()

        def destroyed(event):
            if event.widget is window:
                for hwnd in tagged:
                    user32.RemovePropW(hwnd, 'PointTranslate.MainWindow')
                tagged.clear()

        window.bind('<Map>', mapped, add='+')
        window.bind('<Destroy>', destroyed, add='+')

    initialize._point_translate_identity = True
    tk.Tk.__init__ = initialize


def configure():
    if os.name != 'nt' or not os.environ.get('POINT_TRANSLATE_APP_EXE'):
        return
    import tkinter as tk
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.SetPropW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE]
    user32.SetPropW.restype = wintypes.BOOL
    user32.RemovePropW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    user32.RemovePropW.restype = wintypes.HANDLE
    root = Path(os.environ['POINT_TRANSLATE_APP_ROOT'])
    event_name = os.environ.get('POINT_TRANSLATE_READY_EVENT')
    def notify_ready():
        if not event_name:
            return
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.OpenEventW.restype = wintypes.HANDLE
        kernel.SetEvent.argtypes = [wintypes.HANDLE]
        kernel.SetEvent.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        event = kernel.OpenEventW(0x0002, False, event_name)
        if event:
            try:
                kernel.SetEvent(event)
            finally:
                kernel.CloseHandle(event)
    install_window_hooks(tk, root / 'point-translate.ico', user32, notify_ready)
