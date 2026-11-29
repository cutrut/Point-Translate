"""Run the packaged ELF, exercise OCR, hotkeys, clipboard and first-use setup."""
import argparse
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('application',type=Path)
    parser.add_argument('--xvfb',type=Path,required=True)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--window-manager',type=Path,required=True)
    parser.add_argument('--wm-library-path')
    parser.add_argument('--wm-config',type=Path)
    parser.add_argument('--wm-data-dirs')
    args=parser.parse_args()
    workspace=args.workspace.resolve();workspace.mkdir(parents=True,exist_ok=True)
    temporary=workspace/'temporary';temporary.mkdir(exist_ok=True)
    env=dict(os.environ, XDG_DATA_HOME=str(workspace/'state'), TMPDIR=str(temporary),
             PATH='/nonexistent', PYTHONPATH='', XDG_SESSION_TYPE='x11')
    from PIL import Image,ImageDraw,ImageFont
    fixture=workspace/'ocr-fixture.png'
    image=Image.new('RGB',(750,180),'white')
    ImageDraw.Draw(image).text((24,55),'Point Translate 123',font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',48),fill='black')
    image.save(fixture)
    binary=str(args.application.resolve())
    profile_was_new=not (workspace/'state/point-translate/data/bundled-dictionary-version.json').exists()
    started=time.monotonic()
    check=subprocess.run([binary,'--self-check','--ocr-image',str(fixture)],env=env,capture_output=True,text=True,timeout=90)
    if check.returncode: raise RuntimeError(check.stdout+'\n'+check.stderr)
    first=json.loads(check.stdout.strip().splitlines()[-1])
    assert 'Point Translate 123' in first['ocr']['text'],first
    marker=workspace/'state/point-translate/data/bundled-dictionary-version.json'
    installed_at=marker.stat().st_mtime_ns
    second=subprocess.run([binary,'--self-check'],env=env,capture_output=True,text=True,timeout=30)
    assert second.returncode==0,second.stderr
    assert marker.stat().st_mtime_ns==installed_at,'Dictionary setup repeated'
    result={'profile_was_new':profile_was_new,'standalone_self_check':True,'native_ocr_image':first['ocr']['text'],
            'dictionary_installed_once':True,'self_check_seconds':round(time.monotonic()-started,2)}
    display='127.0.0.1:109.0'
    server=subprocess.Popen([str(args.xvfb),':109','-screen','0','1280x900x24',
        '-nolisten','unix','-nolisten','local','-listen','tcp','-ac'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    app=None
    try:
        time.sleep(.6)
        os.environ['DISPLAY']=display
        env['DISPLAY']=display
        manager_log=(workspace/'window-manager.log').open('w')
        manager_command=[str(args.window_manager),'--sm-disable']
        if args.wm_config:manager_command.extend(['--config-file',str(args.wm_config)])
        manager_env=dict(os.environ,DISPLAY=display)
        if args.wm_library_path:manager_env['LD_LIBRARY_PATH']=args.wm_library_path
        if args.wm_data_dirs:manager_env['XDG_DATA_DIRS']=args.wm_data_dirs
        manager=subprocess.Popen(manager_command,env=manager_env,stdout=manager_log,stderr=manager_log)
        time.sleep(.8)
        assert manager.poll() is None,'Window manager failed to start'
        import tkinter as tk
        from Xlib import X
        from Xlib.display import Display
        from pynput import keyboard,mouse
        connection=Display()
        fixture_ui=tk.Tk(className='OcrFixture');fixture_ui.title('OCR test fixture')
        fixture_ui.geometry('380x180+880+100');fixture_ui.configure(bg='white')
        from PIL import ImageTk
        photo=ImageTk.PhotoImage(image)
        canvas=tk.Canvas(fixture_ui,width=380,height=180,bg='white',highlightthickness=0)
        canvas.pack(fill='both',expand=True);canvas.create_image(0,0,image=photo,anchor='nw')
        fixture_ui.update()
        mouse.Controller().position=(canvas.winfo_rootx()+60,canvas.winfo_rooty()+80)
        app=subprocess.Popen([binary],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        def windows():
            answer=[]
            def visit(window,depth):
                if depth>3:return
                for child in window.query_tree().children:
                    try:
                        name=child.get_wm_name()
                        if name:answer.append((str(name),child))
                        visit(child,depth+1)
                    except Exception:pass
            visit(connection.screen().root,0)
            return answer
        def wait_for(predicate,timeout=20):
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                fixture_ui.update()
                if app.poll() is not None:raise RuntimeError('GUI exited: '+app.communicate()[1])
                answer=predicate()
                if answer:return answer
                time.sleep(.005)
            raise AssertionError('Timed out waiting for GUI condition')
        main_window=wait_for(lambda:next((w for name,w in windows() if name.startswith('Point & Translate')),None))
        fixture_ui.lift();fixture_ui.focus_force();fixture_ui.update()
        try:
            highlight=wait_for(lambda:next((w for name,w in windows() if name=='PointTranslate.Highlight' and w.get_attributes().map_state==X.IsViewable),None),25)
        except Exception:
            import mss
            from PIL import Image
            with mss.mss() as screen:
                shot=screen.grab(screen.monitors[0])
                captured=Image.frombytes('RGB',shot.size,shot.rgb)
                captured.save(workspace/'gui-diagnostic.png')
            print('Windows',[(n,w.get_attributes().map_state) for n,w in windows()],flush=True)
            print('Pointer',mouse.Controller().position,flush=True)
            from portable_ocr import TesseractEngine
            print('Actual OCR',TesseractEngine().recognize_pil(captured)['text'],flush=True)
            raise
        result['native_gui_ocr_highlight']=True
        import mss
        with mss.MSS() as visible_screen:
            def highlighted_pixels():
                shot=visible_screen.grab(visible_screen.monitors[0])
                picture=Image.frombytes('RGB',shot.size,shot.rgb)
                crop=picture.crop((canvas.winfo_rootx(),canvas.winfo_rooty(),canvas.winfo_rootx()+380,canvas.winfo_rooty()+180))
                return sum(r>220 and g>140 and b<80 for r,g,b in crop.get_flattened_data())>8
            assert wait_for(highlighted_pixels,5),'Mapped overlay was not visible over fixture'
        result['native_highlight_visible_pixels']=True
        fixture_ui.lift();fixture_ui.update()
        mouse_input=mouse.Controller();mouse_input.position=(canvas.winfo_rootx()+60,canvas.winfo_rooty()+80);mouse_input.click(mouse.Button.left)
        for redraw in range(40):
            fixture_ui.update();time.sleep(.01)
        fixture_ui.update()
        active=connection.screen().root.get_full_property(connection.intern_atom('_NET_ACTIVE_WINDOW'),X.AnyPropertyType)
        focus=connection.get_input_focus().focus
        print('Before Ctrl+C: active',list(active.value) if active else None,'focus',getattr(focus,'id',None),'fixture',fixture_ui.winfo_id(),flush=True)
        print('Canvas',canvas.winfo_rootx(),canvas.winfo_rooty(),'Pointer',mouse.Controller().position,flush=True)
        for redraw in range(25):
            fixture_ui.update();time.sleep(.005)
        with mss.MSS() as debug_screen:
            debug_shot=debug_screen.grab(debug_screen.monitors[0]);Image.frombytes('RGB',debug_shot.size,debug_shot.rgb).save(workspace/'before-copy.png')
        keys=keyboard.Controller()
        with keys.pressed(keyboard.Key.ctrl):keys.tap(keyboard.KeyCode.from_vk(ord('c')))
        copied=wait_for(lambda:clipboard_text(fixture_ui),5)
        assert copied.lower()=='point',copied
        result['native_global_copy_hotkey']=copied
        keys.tap(keyboard.Key.f8)
        wait_for(lambda:next((w for name,w in windows() if name=='PointTranslate.Pointer' and w.get_attributes().map_state==X.IsViewable),None),5)
        result['native_virtual_pointer_hotkey']=True
        fixture_ui.clipboard_clear();fixture_ui.clipboard_append('WAITING_FOR_VIRTUAL_COPY')
        for redraw in range(25):fixture_ui.update();time.sleep(.005)
        with keys.pressed(keyboard.Key.ctrl):keys.tap(keyboard.KeyCode.from_vk(ord('c')))
        copied_again=wait_for(lambda:(text if (text:=clipboard_text(fixture_ui))!='WAITING_FOR_VIRTUAL_COPY' else ''),5)
        assert copied_again.lower()=='point',copied_again
        result['copy_while_virtual_pointer_enabled']=True
        # Capture the actual packaged application and fixture after the hotkey checks.
        import mss
        with mss.MSS() as proof_screen:
            proof=None
            for attempt in range(100):
                fixture_ui.update();time.sleep(.005)
                shot=proof_screen.grab(proof_screen.monitors[0])
                picture=Image.frombytes('RGB',shot.size,shot.rgb)
                cx,cy=canvas.winfo_rootx(),canvas.winfo_rooty()
                glyphs=picture.crop((cx+29,cy+64,cx+142,cy+101))
                overlay=picture.crop((cx,cy,cx+380,cy+180))
                black=sum(max(pixel)<80 for pixel in glyphs.get_flattened_data())
                yellow=sum(r>220 and g>140 and b<80 for r,g,b in overlay.get_flattened_data())
                reference=image.crop((29,64,142,101))
                mismatch=sum(max(abs(a-b) for a,b in zip(actual,expected))>40 for actual,expected in zip(glyphs.get_flattened_data(),reference.get_flattened_data()))
                if black>200 and yellow>8 and mismatch<glyphs.width*glyphs.height*.12:
                    proof=picture;break
            assert proof is not None,'Could not capture visible text and overlay together'
            proof.save(workspace/'linux-app-running.png')
        result['text_and_overlay_visible_together']=True
        keys.tap(keyboard.Key.esc)
        app.wait(timeout=8)
        assert app.returncode==0,app.communicate()
        stdout,stderr=app.communicate()
        assert 'Traceback' not in stderr,stderr
        log=(workspace/'state/point-translate/startup.log').read_text()
        assert 'Traceback' not in log,log
        result['native_gui_clean_exit']=True
        launcher=workspace/'state/applications/point-translate.desktop'
        assert launcher.exists()
        result['desktop_entry_created']=True
        result['window_manager']='Openbox 3.6.1 (X11)' 


        del keys
        fixture_ui.destroy();connection.close()
    finally:
        if app is not None and app.poll() is None:app.terminate();app.wait(timeout=5)
        if 'manager' in locals() and manager.poll() is None:manager.terminate();manager.wait(timeout=5)
        server.terminate();server.wait(timeout=5)
    (workspace/'result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


def clipboard_text(root):
    try:return root.clipboard_get()
    except Exception:return ''


if __name__=='__main__':main()
