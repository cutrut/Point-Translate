import ctypes
import types
import unittest
from unittest import mock
import clipboard_support as clipboard


class NativeClipboardTests(unittest.TestCase):
    def test_windows_owns_utf16_memory_after_success_and_survives_app_exit(self):
        payload={}
        def allocate(flags,size):
            payload['buffer']=ctypes.create_string_buffer(size)
            return 123
        kernel=types.SimpleNamespace(GlobalAlloc=mock.Mock(side_effect=allocate),
            GlobalLock=mock.Mock(side_effect=lambda handle:ctypes.addressof(payload['buffer'])),
            GlobalUnlock=mock.Mock(),GlobalFree=mock.Mock())
        user=types.SimpleNamespace(OpenClipboard=mock.Mock(return_value=True),EmptyClipboard=mock.Mock(return_value=True),
            SetClipboardData=mock.Mock(return_value=123),CloseClipboard=mock.Mock())
        with mock.patch.object(clipboard.os,'name','nt'), \
             mock.patch.object(clipboard.ctypes,'WinDLL',side_effect=lambda name,**kw:user if name=='user32' else kernel,create=True):
            clipboard.set_clipboard_text('学校 한국어 học sinh 😀',owner=42)
        self.assertEqual(payload['buffer'].raw,'学校 한국어 học sinh 😀'.encode('utf-16-le')+b'\0\0')
        user.OpenClipboard.assert_called_once_with(42)
        user.SetClipboardData.assert_called_once_with(13,123)
        user.CloseClipboard.assert_called_once()
        kernel.GlobalFree.assert_not_called()

    def test_busy_clipboard_releases_allocation_and_does_not_clear_existing_data(self):
        buffer=ctypes.create_string_buffer(32)
        kernel=types.SimpleNamespace(GlobalAlloc=mock.Mock(return_value=123),
            GlobalLock=mock.Mock(return_value=ctypes.addressof(buffer)),GlobalUnlock=mock.Mock(),GlobalFree=mock.Mock())
        user=types.SimpleNamespace(OpenClipboard=mock.Mock(return_value=False),EmptyClipboard=mock.Mock(),
            SetClipboardData=mock.Mock(),CloseClipboard=mock.Mock())
        with mock.patch.object(clipboard.os,'name','nt'), \
             mock.patch.object(clipboard.ctypes,'WinDLL',side_effect=lambda name,**kw:user if name=='user32' else kernel,create=True), \
             mock.patch.object(clipboard.ctypes,'get_last_error',return_value=5,create=True), \
             mock.patch.object(clipboard.ctypes,'WinError',return_value=OSError('Clipboard busy'),create=True), \
             mock.patch.object(clipboard.time,'sleep'):
            with self.assertRaises(OSError):clipboard.set_clipboard_text('text',owner=42)
        self.assertEqual(user.OpenClipboard.call_count,6)
        user.EmptyClipboard.assert_not_called()
        user.CloseClipboard.assert_not_called()
        kernel.GlobalFree.assert_called_once_with(123)
