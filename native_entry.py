"""PyInstaller application entry: embedded runtime, real GUI, no installer wrapper."""
from __future__ import annotations
import os
import sys
from pathlib import Path


def _stdio():
    # The windowed EXE normally has no console. Guardian workers use explicit pipes.
    if os.name == 'nt':
        import ctypes
        import msvcrt
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.GetStdHandle.argtypes = [wintypes.DWORD]
        kernel.GetStdHandle.restype = wintypes.HANDLE
        for name, number, mode, flags in [('stdin',-10,'r',os.O_RDONLY),('stdout',-11,'w',os.O_WRONLY),('stderr',-12,'w',os.O_WRONLY)]:
            if getattr(sys,name) is not None:
                continue
            try:
                handle = kernel.GetStdHandle(number)
                if not handle or handle == ctypes.c_void_p(-1).value:
                    raise OSError('No redirected stream')
                descriptor = msvcrt.open_osfhandle(handle,flags|os.O_BINARY)
                stream = os.fdopen(descriptor,mode,encoding='utf8',errors='replace',buffering=1)
            except OSError:
                stream = open(os.devnull,mode,encoding='utf8')
            # OneOCR also writes via C file descriptors (os.dup(2)).
            os.dup2(stream.fileno(), {'stdin':0,'stdout':1,'stderr':2}[name])
            setattr(sys,name,stream)


def _runtime_environment():
    from app_paths import BUNDLE_ROOT, prepare_state
    from split_assets import resolve_node
    prepare_state()
    os.environ['PLAYWRIGHT_NODEJS_PATH'] = str(resolve_node())
    os.environ['TCL_LIBRARY'] = str(BUNDLE_ROOT/'_tcl_data')
    os.environ['TK_LIBRARY'] = str(BUNDLE_ROOT/'_tk_data')


def _local_ocr_files(app):
    destination = Path.home()/'.config/oneocr'
    if all((destination/name).is_file() and (destination/name).stat().st_size for name in app.ENGINE_FILES):
        return True
    # Reuse the user's installed Windows component; never install Python or pip.
    from app_paths import BUNDLE_ROOT
    candidates = [BUNDLE_ROOT, BUNDLE_ROOT/'ocr']
    for location in app._snipping_tool_locations():
        candidates.extend((location/'SnippingTool',location))
    for source in candidates:
        try:
            if app._copy_engine_files(source,destination):
                return True
        except OSError:
            continue
    return False


def run_gui():
    import queue
    import threading
    import tkinter as tk
    from tkinter import ttk, messagebox
    from bundled_data import ensure_dictionary
    from app_paths import FROZEN, STATE_ROOT
    from ui_i18n import tr
    import point_and_translate as app

    # Set DPI before creating any HWND, including the preparation window.
    import ctypes
    try:ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:ctypes.windll.user32.SetProcessDPIAware()

    splash = tk.Tk()
    splash.title(app.APP_NAME)
    splash.geometry('490x150')
    splash.resizable(False,False)
    ttk.Label(splash,text=app.APP_NAME,font=('Segoe UI',16,'bold')).pack(pady=(20,8))
    ttk.Label(splash,text=tr('native_preparing')).pack()
    bar=ttk.Progressbar(splash,mode='indeterminate',length=430)
    bar.pack(pady=14);bar.start(12)
    events=queue.SimpleQueue()
    def prepare():
        try:
            if FROZEN:
                ensure_dictionary()
            app._reading_language=app._load_reading_language()
            try:app.KEY_BINDINGS=app.load_bindings()
            except (OSError,ValueError):app.KEY_BINDINGS=app.DEFAULT_BINDINGS.copy()
            app._word_dictionary=app.WordDictionary()
            events.put(None)
        except Exception as error:events.put(error)
    threading.Thread(target=prepare,daemon=True).start()
    ready=[False]
    def poll():
        try:error=events.get_nowait()
        except queue.Empty:splash.after(60,poll);return
        if error is not None:
            messagebox.showerror(app.APP_NAME,str(error),parent=splash)
        else:ready[0]=True
        splash.destroy()
    splash.after(60,poll)
    splash.mainloop()
    if not ready[0]:return 1

    import importlib
    app.mss=importlib.import_module('mss')
    app.np=importlib.import_module('numpy')
    app.keyboard=importlib.import_module('pynput.keyboard')
    app._pause_controller=app.PauseController()
    root=app.App()
    root.title(app.APP_NAME+' '+app.APP_VERSION)
    tabs=root.controls.tabs
    status_page=ttk.Frame(tabs,padding=12)
    tabs.add(status_page)
    i18n=root.controls.i18n
    i18n.add(lambda:tabs.tab(status_page,text=tr('native_runtime')))
    status=i18n.variable('native_loading_ocr')
    ttk.Label(status_page,textvariable=status,wraplength=720,justify='left').pack(anchor='w',pady=(0,14))
    ocr_events=queue.SimpleQueue()
    busy=threading.Event()
    running=[False]
    def retry():
        if busy.is_set() or running[0]:return
        busy.set();status.message('native_loading_ocr')
        def work():
            try:
                if not _local_ocr_files(app):raise RuntimeError(tr('native_missing_ocr'))
                app._get_ocr()
                ocr_events.put(None)
            except Exception as error:ocr_events.put(error)
        threading.Thread(target=work,daemon=True).start()
    i18n.text(ttk.Button(status_page,command=retry),'native_retry').pack(anchor='w',pady=5)
    i18n.text(ttk.Button(status_page,command=lambda:os.startfile('ms-windows-store://pdp/?ProductId=9MZ95KL8MR0L')),'native_snipping').pack(anchor='w',pady=5)
    def poll_ocr():
        while not ocr_events.empty():
            error=ocr_events.get();busy.clear()
            if error is None:
                running[0]=True;status.message('native_ocr_ready')
                root.controls.status.message('native_ocr_ready')
                threading.Thread(target=app._ocr_loop,daemon=True).start()
            else:
                status.set(str(error));root.controls.status.message('native_ocr_unavailable')
                tabs.select(status_page)
        root.after(100,poll_ocr)
    root.after(100,poll_ocr)
    root.after(150,retry)
    def browser():
        try:
            from desktop_launcher import ensure_browser
            ensure_browser()
            if app.TRANSLATE_BACKEND=='deepl_web':app._deepl_web_ensure_worker_started(wait=False)
        except Exception:
            pass  # Offline dictionaries and copy remain usable if the browser is absent.
    threading.Thread(target=browser,daemon=True).start()
    listener=app._make_keyboard_listener()
    listener.daemon=True;listener.start()
    try:root.mainloop()
    finally:
        app._exit_requested.set();app._ocr_wakeup.set();app._key_capture.cancel()
        listener.stop();app._pause_controller.close();app._word_dictionary.close()
    return 0


def main():
    try:
        _stdio()
        if len(sys.argv)==5 and sys.argv[1]=='--pause-guardian':
            from process_pause import run_guardian
            run_guardian(*(int(value) for value in sys.argv[2:]))
            return 0
        _runtime_environment()
        return run_gui()
    except Exception as error:
        import traceback
        from app_paths import STATE_ROOT
        report=STATE_ROOT/'startup-error.log'
        try:
            report.parent.mkdir(parents=True,exist_ok=True)
            report.write_text(traceback.format_exc(),encoding='utf8')
            details='Details: '+str(report)
        except OSError:
            details='Could not write the startup log.'
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,'Application startup failed:\n'+str(error)+'\n\n'+details,
                                        'Point & Translate',0x10)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
