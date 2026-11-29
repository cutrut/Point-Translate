import json
import queue
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock
import point_and_translate as app
from cjk_words import OcrTextSource


class CopyTests(unittest.TestCase):
    def setUp(self):
        self.bindings = mock.patch.object(app, 'KEY_BINDINGS', app.DEFAULT_BINDINGS.copy())
        self.bindings.start()
        app._editing_keys.clear()
        app._reset_keyboard_state()
        app._clipboard_requests = queue.SimpleQueue()
        app._hover.token = None

    def tearDown(self):
        app._reset_keyboard_state()
        self.bindings.stop()
        app._editing_keys.clear()

    def test_ctrl_c_copies_exact_highlighted_unicode_without_translation(self):
        token = app.Token('食べました', 0, 0, 100, 20)
        app._hover.token = token
        with mock.patch.object(app, 'translate') as translate:
            app._on_key_press(0xA2)
            self.assertTrue(app._on_key_press(ord('C')))
            app._on_key_press(ord('C'))  # repeat must not queue another copy
            self.assertEqual(app._clipboard_requests.get_nowait(), (token.word, token, None))
            self.assertTrue(app._clipboard_requests.empty())
            translate.assert_not_called()
        app._on_key_release(ord('C'))
        app._on_key_release(0xA2)

    def test_normal_ctrl_c_and_editing_shortcuts_are_left_to_foreground_app(self):
        app._on_key_press(0xA2)
        self.assertFalse(app._on_key_press(ord('C')))
        self.assertTrue(app._clipboard_requests.empty())
        app._reset_keyboard_state()
        app._hover.token = app.Token('word', 0, 0, 10, 10)
        app._editing_keys.set()
        app._on_key_press(0xA2)
        self.assertFalse(app._on_key_press(ord('C')))
        self.assertTrue(app._clipboard_requests.empty())

    def test_copy_sweep_releases_to_clipboard_and_never_calls_deepl(self):
        with mock.patch.object(app, 'translate') as translate:
            app._on_key_press(app.KEY_BINDINGS['collect_copy'])
            with app._ctrl_lock:
                app._ctrl_buffer['a'] = app.Token('học', 0, 0, 20, 20)
                app._ctrl_buffer['b'] = app.Token('sinh', 30, 0, 60, 20)
            app._on_key_release(app.KEY_BINDINGS['collect'])
            self.assertTrue(app._ctrl_held)
            app._on_key_release(app.KEY_BINDINGS['collect_copy'])
            text, token, seq = app._clipboard_requests.get_nowait()
            self.assertEqual((text, token.word), ('học sinh', 'học sinh'))
            self.assertIsInstance(seq, int)
            self.assertFalse(app._ctrl_held)
            translate.assert_not_called()
            app._on_key_release(app.KEY_BINDINGS['collect_copy'])
            self.assertTrue(app._clipboard_requests.empty())

    def test_japanese_and_chinese_preserve_adjacent_text_and_overlap_once(self):
        source = OcrTextSource('我们今天', ((0,0,20,20),(20,0,40,20),(40,0,60,20),(60,0,80,20)), 'zh')
        a = app.Token('我们',0,0,40,20,language='zh',source=source,source_offset=0,source_end=2)
        b = app.Token('们今天',20,0,80,20,language='zh',source=source,source_offset=1,source_end=4)
        _, text, _ = app._collected_text([b,a])
        self.assertEqual(text, '我们今天')
        _, text, _ = app._collected_text([app.Token('学校',0,0,40,20,language='ja'),
                                         app.Token('へ',40,0,60,20,language='ja')])
        self.assertEqual(text, '学校へ')

    def test_clipboard_runs_on_ui_tick_and_reports_failure_without_translating(self):
        ui = types.SimpleNamespace(winfo_id=lambda:123, controls=types.SimpleNamespace(status=mock.Mock()), _copy_notice=None)
        token = app.Token('한국어',0,0,50,20)
        app._queue_copy(token.word,token)
        with mock.patch.object(app,'set_clipboard_text') as write, mock.patch.object(app,'translate') as translate:
            app.App._process_clipboard_requests(ui)
            write.assert_called_once_with('한국어',owner=123)
            translate.assert_not_called()
        app._queue_copy('next',token)
        with mock.patch.object(app,'set_clipboard_text',side_effect=OSError('Clipboard busy')):
            app.App._process_clipboard_requests(ui)
        ui.controls.status.message.assert_called_with('copy_failed',error='Clipboard busy')

    def test_saved_keys_keep_priority_when_new_copy_key_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'keys.json'
            path.write_text(json.dumps({'collect':'1','lookup':'3','refresh':'f7'}))
            bindings=app.load_bindings(path)
        self.assertEqual(bindings['lookup'],ord('3'))
        self.assertEqual(bindings['refresh'],app.normalize_key('f7'))
        self.assertNotEqual(bindings['collect_copy'],ord('3'))
        self.assertEqual(len(set(bindings.values())),len(bindings))
        self.assertEqual(app.DEFAULT_BINDINGS['collect_copy'],ord('3'))

    def test_low_level_hook_suppresses_copy_down_repeat_and_matching_up_only(self):
        listener=mock.Mock()
        keyboard=mock.Mock()
        keyboard.Listener.return_value=listener
        app._hover.token=app.Token('copy',0,0,50,20)
        with mock.patch.object(app,'keyboard',keyboard,create=True), mock.patch.object(app.os,'name','nt'):
            app._make_keyboard_listener()
        event_filter=keyboard.Listener.call_args.kwargs['win32_event_filter']
        def send(vk,down=True):
            event_filter(0x100 if down else 0x101,types.SimpleNamespace(vkCode=vk,scanCode=0,flags=0))
        send(0xA2);send(ord('C'));send(ord('C'));send(ord('C'),False);send(0xA2,False)
        self.assertEqual(listener.suppress_event.call_count,3)
        self.assertEqual(app._clipboard_requests.get_nowait()[0],'copy')
        self.assertTrue(app._clipboard_requests.empty())

    def test_suppression_exception_cannot_leave_plain_c_permanently_blocked(self):
        class SuppressEvent(Exception):
            pass
        listener=mock.Mock()
        listener.suppress_event.side_effect=SuppressEvent
        keyboard=mock.Mock()
        keyboard.Listener.return_value=listener
        app._hover.token=app.Token('copy',0,0,50,20)
        with mock.patch.object(app,'keyboard',keyboard,create=True), mock.patch.object(app.os,'name','nt'):
            app._make_keyboard_listener()
        event_filter=keyboard.Listener.call_args.kwargs['win32_event_filter']
        def send(vk,down=True):
            event_filter(0x100 if down else 0x101,types.SimpleNamespace(vkCode=vk,scanCode=0,flags=0))
        send(0xA2)
        with self.assertRaises(SuppressEvent):send(ord('C'))
        with self.assertRaises(SuppressEvent):send(ord('C'),False)
        send(0xA2,False)
        send(ord('C'))
        send(ord('C'),False)
        self.assertEqual(listener.suppress_event.call_count,2)
