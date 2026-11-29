"""Native packaged entry for macOS and Linux (no Windows DLLs)."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import queue
import sys
import threading
import traceback


def run_gui(app, settings=False):
    import tkinter as tk
    from tkinter import ttk, messagebox
    from app_paths import prepare_state, STATE_ROOT
    from bundled_data import ensure_dictionary
    import mss
    import numpy
    prepare_state()
    if sys.platform.startswith('linux') and os.environ.get('XDG_SESSION_TYPE') == 'wayland':
        messagebox.showerror(app.APP_NAME, 'This Linux build requires an X11/Xorg session for global hotkeys and screen OCR. Select an Xorg session on the login screen.')
        return 1
    from pynput import keyboard
    app.mss, app.np, app.keyboard = mss, numpy, keyboard
    app.CAPTURE_FPS = min(app.CAPTURE_FPS, 8)
    app._reading_language = app._load_reading_language()
    app.KEY_BINDINGS = app.load_bindings()
    app._pause_controller = app.PauseController()
    root = app.App()
    root.title('Point & Translate ' + app.APP_VERSION)
    if sys.platform.startswith('linux'):
        try:
            from app_paths import BUNDLE_ROOT
            icon = tk.PhotoImage(file=str(BUNDLE_ROOT/'runtime/point-translate.png'))
            root.iconphoto(True, icon)
            root._application_icon = icon
        except tk.TclError:
            pass
        from portable_platform import desktop_entry
        desktop_entry(root)
    from portable_platform import CaptureCoordinator
    capture = CaptureCoordinator(root)
    app._portable_capture = capture.grab
    page = ttk.Frame(root.controls.tabs, padding=12)
    root.controls.tabs.add(page, text='Application')
    status = tk.StringVar(value='Preparing dictionaries and OCR…')
    ttk.Label(page, textvariable=status, wraplength=700, justify='left').pack(anchor='w', pady=(4,12))
    messages = queue.SimpleQueue()
    busy = threading.Event()
    listener = [None]
    running = [False]
    def start():
        if busy.is_set() or running[0]:
            return
        busy.set()
        status.set('Preparing dictionaries and OCR…')
        def prepare():
            try:
                ensure_dictionary()
                if app._word_dictionary is None:
                    app._word_dictionary = app.WordDictionary()
                if not settings:
                    app._get_ocr()
                    if sys.platform == 'darwin':
                        import Quartz
                        if not Quartz.CGPreflightScreenCaptureAccess():
                            Quartz.CGRequestScreenCaptureAccess()
                            raise RuntimeError('Allow Screen Recording for Point & Translate in System Settings → Privacy & Security, then restart the app. Global keys also need Accessibility/Input Monitoring permission.')
                        import HIServices
                        if not HIServices.AXIsProcessTrustedWithOptions({HIServices.kAXTrustedCheckOptionPrompt:True}):
                            raise RuntimeError('Allow Accessibility / Input Monitoring for Point & Translate in System Settings → Privacy & Security, then restart the app to enable global keys.')
                messages.put(None)
            except Exception as error:
                traceback.print_exc()
                messages.put(error)
        threading.Thread(target=prepare, daemon=True).start()
    ttk.Button(page, text='Retry', command=start).pack(anchor='w', pady=4)
    ttk.Button(page, text='Open data folder', command=lambda:open_folder(STATE_ROOT)).pack(anchor='w', pady=4)
    if sys.platform == 'darwin':
        ttk.Button(page, text='Screen Recording / Accessibility permissions', command=lambda:open_folder('x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture')).pack(anchor='w', pady=4)
    def poll():
        while not messages.empty():
            error = messages.get()
            busy.clear()
            if error is not None:
                status.set(str(error))
                root.controls.tabs.select(page)
                continue
            running[0] = True
            status.set('Ready. Point at a word and press your lookup key.')
            try:
                listener[0] = app._make_keyboard_listener(handle_actions=not settings)
                listener[0].daemon = True
                listener[0].start()
            except Exception as error:
                running[0] = False
                status.set('Cannot enable global keys: ' + str(error))
                root.controls.tabs.select(page)
                continue
            if not settings:
                threading.Thread(target=app._ocr_loop, daemon=True).start()
                def browser():
                    try:
                        from desktop_launcher import ensure_browser
                        if ensure_browser() and app.TRANSLATE_BACKEND == 'deepl_web':
                            app._deepl_web_ensure_worker_started(wait=False)
                        elif app.TRANSLATE_BACKEND == 'deepl_web':
                            messages.put('Offline lookup is ready. Install Google Chrome to use DeepL sentence translation, then restart the app.')
                    except Exception:
                        traceback.print_exc()
                threading.Thread(target=browser, daemon=True).start()
        root.after(100, poll)
    root.after(100, poll)
    root.after(150, start)
    try:
        root.mainloop()
    finally:
        capture.close()
        app._exit_requested.set()
        app._ocr_wakeup.set()
        app._key_capture.cancel()
        if listener[0] is not None:
            listener[0].stop()
            if listener[0].is_alive():
                listener[0].join(timeout=1)
        app._pause_controller.close()
        if app._word_dictionary is not None:
            app._word_dictionary.close()
    return 0


def open_folder(path):
    import subprocess
    subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)])


def main():
    from app_paths import BUNDLE_ROOT
    if len(sys.argv) == 5 and sys.argv[1] == '--pause-guardian':
        from process_pause import run_guardian
        run_guardian(*(int(value) for value in sys.argv[2:]))
        return 0
    from split_assets import resolve_node
    os.environ['PLAYWRIGHT_NODEJS_PATH'] = str(resolve_node())
    parser = argparse.ArgumentParser(description='Point & Translate for macOS and X11 Linux')
    parser.add_argument('--settings', action='store_true')
    parser.add_argument('--self-check', action='store_true')
    parser.add_argument('--ocr-image')
    args = parser.parse_args()
    from app_paths import prepare_state, STATE_ROOT
    prepare_state()
    if args.self_check or args.ocr_image:
        from bundled_data import ensure_dictionary
        ensure_dictionary()
        from cjk_words import WordDictionary
        dictionary = WordDictionary()
        result = {'platform':sys.platform, 'python':sys.version.split()[0], 'dictionary':'ready', 'state':str(STATE_ROOT)}
        dictionary.pronounce('かな')
        dictionary.close()
        if args.ocr_image:
            from portable_ocr import create_engine
            from PIL import Image
            result['ocr'] = create_engine(lambda:'en').recognize_pil(Image.open(args.ocr_image))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    log = open(STATE_ROOT/'startup.log', 'a', encoding='utf-8', errors='backslashreplace', buffering=1)
    sys.stdout = sys.stderr = log
    try:
        import point_and_translate as app
        return run_gui(app, settings=args.settings)
    except Exception as error:
        traceback.print_exc()
        try:
            import tkinter.messagebox
            tkinter.messagebox.showerror('Point & Translate', str(error)+'\n\nLog: '+str(STATE_ROOT/'startup.log'))
        except Exception:
            pass
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
