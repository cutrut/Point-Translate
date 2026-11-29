"""Desktop integration for macOS and X11 Linux."""
from __future__ import annotations
import os
import shutil
import sys
from pathlib import Path


class CaptureCoordinator:
    """Capture on Tk's thread and exclude opaque overlays from OCR."""
    def __init__(self, root):
        import mss
        import queue
        self.root = root
        self.requests = queue.SimpleQueue()
        self.screen = mss.mss()
        self.closed = False
        self.pending = None
        self.capture_timer = None
        self.timer = root.after(8, self.poll)

    def grab(self, area):
        import threading
        event, result = threading.Event(), []
        if self.closed:
            raise RuntimeError('Application is closing.')
        self.requests.put((dict(area), event, result))
        if not event.wait(5):
            raise RuntimeError('Screen capture timed out.')
        if isinstance(result[0], Exception):
            raise result[0]
        return result[0]

    def poll(self):
        if not self.closed and self.pending is None and not self.requests.empty():
            area, event, result = self.requests.get()
            # Even a hollow highlight can affect OCR layout detection, so
            # exclude its contour as well as the popup and virtual pointer.
            overlays = (self.root._hl, self.root._popup, self.root._pointer)
            windows = [w for w in overlays if w.winfo_ismapped()]
            self.pending = area, event, result, windows
            try:
                for window in windows:
                    window.withdraw()
                self.root.update_idletasks()
            except Exception as error:
                result.append(error)
            # Let other X11 clients process Expose events before reading their
            # pixels. after() keeps Tk responsive while the clients repaint.
            if any(window is not self.root._hl for window in windows) and sys.platform.startswith('linux') and not result:
                self.capture_timer = self.root.after(25, self.finish_capture)
            else:
                self.finish_capture()
        if not self.closed:
            self.timer = self.root.after(8, self.poll)

    def finish_capture(self):
        self.capture_timer = None
        if self.pending is None:
            return
        area, event, result, windows = self.pending
        try:
            if not result:
                result.append(self.screen.grab(area))
        except Exception as error:
            result.append(error)
        finally:
            for window in windows:
                wanted = (self.root._popup_visible if window is self.root._popup else
                          self.root._pointer_drawn_at is not None if window is self.root._pointer else
                          self.root._highlight_visible)
                if wanted:
                    window.deiconify()
            self.pending = None
            event.set()

    def close(self):
        self.closed = True
        try:
            self.root.after_cancel(self.timer)
        except Exception:
            pass
        if self.capture_timer is not None:
            try:
                self.root.after_cancel(self.capture_timer)
            except Exception:
                pass
        if self.pending is not None:
            area, event, result, windows = self.pending
            if not result:
                result.append(RuntimeError('Application is closing.'))
            event.set()
            self.pending = None
        self.screen.close()


def desktop_entry(root):
    """Give the X11 window a stable app identity and install its per-user launcher."""
    from Xlib import Xatom
    from Xlib.display import Display
    connection = Display()
    try:
        window = connection.create_resource_object('window', root.winfo_id())
        window.set_wm_class('point-translate', 'Pointtranslate')
        window.change_property(connection.intern_atom('_NET_WM_PID'), Xatom.CARDINAL, 32, [os.getpid()])
        connection.sync()
    finally:
        connection.close()
    from app_paths import BUNDLE_ROOT, FROZEN
    if not FROZEN:
        return
    data = Path(os.environ.get('XDG_DATA_HOME', str(Path.home()/'.local/share')))
    icon = data/'icons/hicolor/256x256/apps/point-translate.png'
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BUNDLE_ROOT/'runtime/point-translate.png', icon)
    launcher = data/'applications/point-translate.desktop'
    launcher.parent.mkdir(parents=True, exist_ok=True)
    # Desktop Entry quoting is not shell quoting. Percent expands field codes.
    executable = sys.executable.replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$').replace('%', '%%')
    launcher.write_text('[Desktop Entry]\nType=Application\nName=Point & Translate\n'
        f'Exec="{executable}"\nIcon=point-translate\nTerminal=false\nStartupWMClass=Pointtranslate\nCategories=Utility;Education;\n', encoding='utf-8')


SPECIAL_KEYS = {'esc': 0x1b, 'space': 0x20, 'enter': 0x0d, 'tab': 0x09,
    'backspace': 0x08, 'delete': 0x2e, 'insert': 0x2d, 'home': 0x24, 'end': 0x23,
    'page_up': 0x21, 'page_down': 0x22, 'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27,
    'shift': 0xa0, 'shift_l': 0xa0, 'shift_r': 0xa1, 'ctrl': 0xa2, 'ctrl_l': 0xa2, 'ctrl_r': 0xa3,
    'alt': 0xa4, 'alt_l': 0xa4, 'alt_r': 0xa5, 'alt_gr': 0xa5,
    'cmd': 0x5b, 'cmd_l': 0x5b, 'cmd_r': 0x5c, 'caps_lock': 0x14, 'pause': 0x13}


def key_code(key):
    if type(key) is int:
        return key if 1 <= key <= 254 else None
    name = getattr(key, 'name', None)
    if name in SPECIAL_KEYS:
        return SPECIAL_KEYS[name]
    if name and name.startswith('f') and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        return 0x6f + int(name[1:])
    char = getattr(key, 'char', None)
    if char and len(char) == 1:
        if char.isascii() and char.isalnum():
            return ord(char.upper())
        if 1 <= ord(char) <= 26:  # Ctrl+C produces U+0003 on X11.
            return ord('A') + ord(char) - 1
        punctuation = {';': 0xba, '=': 0xbb, ',': 0xbc, '-': 0xbd, '.': 0xbe,
                       '/': 0xbf, '`': 0xc0, '[': 0xdb, '\\': 0xdc, ']': 0xdd, "'": 0xde}
        return punctuation.get(char)
    return None


def keyboard_listener(app, handle_actions=True):
    def event(key, down):
        code = key_code(key)
        if code is None:
            return
        app._key_capture.feed(code, down)
        if handle_actions:
            (app._on_key_press if down else app._on_key_release)(code)
    return app.keyboard.Listener(on_press=lambda key: event(key, True), on_release=lambda key: event(key, False))


def chrome_path():
    if sys.platform == 'darwin':
        for location in [Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
                         Path.home()/'Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                         Path('/Applications/Chromium.app/Contents/MacOS/Chromium')]:
            if location.is_file():
                return str(location)
    for executable in ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser']:
        found = shutil.which(executable)
        if found:
            return found
    return None


def pointer_position():
    from pynput.mouse import Controller
    return tuple(round(value) for value in Controller().position)


def transparent_background(window, canvas=None):
    if sys.platform == 'darwin':
        window.attributes('-transparent', True)
        window.configure(bg='systemTransparent')
        if canvas is not None:
            canvas.configure(bg='systemTransparent')


class OverlayManager:
    def __init__(self):
        self.display = None
        if sys.platform.startswith('linux'):
            from Xlib.display import Display
            self.display = Display()

    def place(self, app, window, x, y, width=0, height=0, show=False):
        size = f'{width}x{height}' if width else ''
        window.geometry(f'{size}+{x}+{y}')
        if show:
            window.deiconify()
        window.update_idletasks()
        if not window.winfo_ismapped():
            return
        if self.display is not None:
            from Xlib import X
            from Xlib.ext import shape
            client = self.display.create_resource_object('window', window.winfo_id())
            native = client
            desktop = self.display.screen().root
            # Tk may wrap its client in another X11 window even when the
            # toplevel bypasses the WM. Shape that wrapper as well, otherwise
            # its opaque background still covers the word under the border.
            while True:
                parent = native.query_tree().parent
                if parent.id == desktop.id:
                    break
                native = parent
            targets = [native] if native.id == client.id else [native, client]
            for target in targets:
                target.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])
            w, h = window.winfo_width(), window.winfo_height()
            if window is app._hl:
                rectangles = [(0,0,w,3), (0,max(0,h-3),w,3), (0,0,3,h), (max(0,w-3),0,3,h)]
                for target in targets:
                    target.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, rectangles)
                    target.shape_rectangles(shape.SO.Set, shape.SK.Clip, X.Unsorted, 0, 0, rectangles)
            elif window is app._pointer:
                rectangles = [(13,2,3,8), (13,19,3,8), (2,13,8,3), (19,13,8,3)]
                for target in targets:
                    target.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, rectangles)
                    target.shape_rectangles(shape.SO.Set, shape.SK.Clip, X.Unsorted, 0, 0, rectangles)
            self.display.flush()
        else:
            import AppKit
            for native in AppKit.NSApplication.sharedApplication().windows():
                if str(native.title()) == window.title():
                    native.setIgnoresMouseEvents_(True)
                    native.setCanHide_(False)
                    native.setSharingType_(0)
                    break

    def close(self):
        if self.display is not None:
            self.display.close()
