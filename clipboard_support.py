"""Write persistent Unicode text to the native Windows clipboard."""
from __future__ import annotations
import ctypes
import os
import time


def set_clipboard_text(text, owner=0):
    if os.name != 'nt':
        if not isinstance(text, str) or not text or '\0' in text:
            raise ValueError('Clipboard text must be nonempty Unicode text without NUL characters.')
        import sys
        if sys.platform == 'darwin':
            import subprocess
            subprocess.run(['/usr/bin/pbcopy'], input=text, text=True, encoding='utf-8', check=True)
        else:
            import tkinter as tk
            root = tk._default_root
            if root is None:
                raise OSError('Open the application window before copying text.')
            root.clipboard_clear()
            root.clipboard_append(text)
            root.update_idletasks()
        return
    if not isinstance(text, str) or not text or '\0' in text:
        raise ValueError('Clipboard text must be nonempty Unicode text without NUL characters.')
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user.OpenClipboard.argtypes = [wintypes.HWND]
    user.OpenClipboard.restype = wintypes.BOOL
    user.EmptyClipboard.restype = wintypes.BOOL
    user.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user.SetClipboardData.restype = wintypes.HANDLE
    user.CloseClipboard.restype = wintypes.BOOL
    kernel.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel.GlobalAlloc.restype = wintypes.HANDLE
    kernel.GlobalLock.argtypes = [wintypes.HANDLE]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = [wintypes.HANDLE]
    kernel.GlobalFree.argtypes = [wintypes.HANDLE]
    kernel.GlobalFree.restype = wintypes.HANDLE
    payload = text.encode('utf-16-le') + b'\0\0'
    memory = kernel.GlobalAlloc(0x0002, len(payload))
    if not memory:
        raise ctypes.WinError(ctypes.get_last_error())
    opened = False
    try:
        pointer = kernel.GlobalLock(memory)
        if not pointer:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(pointer, payload, len(payload))
        finally:
            kernel.GlobalUnlock(memory)
        for attempt in range(6):
            if user.OpenClipboard(owner):
                opened = True
                break
            if attempt < 5:
                time.sleep(0.01)
        if not opened:
            raise ctypes.WinError(ctypes.get_last_error())
        if not user.EmptyClipboard() or not user.SetClipboardData(13, memory):
            raise ctypes.WinError(ctypes.get_last_error())
        memory = None  # Windows owns the movable allocation after SetClipboardData.
    finally:
        if opened:
            user.CloseClipboard()
        if memory:
            kernel.GlobalFree(memory)
