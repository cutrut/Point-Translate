import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import point_and_translate as app
from cjk_words import WordDictionary
from test_cjk_words import rect


class FakeOutput:
    def __init__(self):
        self.text = 'OLD OUTPUT'

    def evaluate(self, script, action, **kwargs):
        if action == 'start':
            return self.text
        return {'text': self.text, 'changed': True}


class FakeInput:
    def __init__(self, output, clears=True):
        self.output = output
        self.calls = []
        self.count = 0
        self.clears = clears

    def fill(self, text, **kwargs):
        self.calls.append(text)
        if not text:
            if self.clears:
                self.output.text = ''
        else:
            self.count += 1
            self.output.text = f'FRESH RESULT {self.count}'


class FreshTranslationTests(unittest.TestCase):
    def test_same_word_is_submitted_again_with_previous_output_cleared(self):
        output = FakeOutput()
        input_box = FakeInput(output)
        with mock.patch.object(app, '_deepl_web_get_input_box', return_value=input_box), \
             mock.patch.object(app, '_deepl_web_get_output_box', return_value=output), \
             mock.patch.object(app, 'DEEPL_WEB_STABLE_READS', 1):
            a = app._deepl_web_translate_on_page(None, 'cat', lambda: False)
            b = app._deepl_web_translate_on_page(None, 'cat', lambda: False)
        self.assertEqual((a, b), ('FRESH RESULT 1', 'FRESH RESULT 2'))
        self.assertEqual(input_box.calls, ['', 'cat', '', 'cat'])

    def test_output_that_does_not_clear_is_never_reused(self):
        output = FakeOutput()
        input_box = FakeInput(output, clears=False)
        with mock.patch.object(app, '_deepl_web_get_input_box', return_value=input_box), \
             mock.patch.object(app, '_deepl_web_get_output_box', return_value=output), \
             mock.patch.object(app.time, 'monotonic', side_effect=itertools.count().__next__), \
             mock.patch.object(app.time, 'sleep'):
            value = app._deepl_web_translate_on_page(None, 'cat', lambda: False)
        self.assertEqual(value, '')
        self.assertEqual(input_box.calls, [''])

    def test_newer_lookup_cancels_an_older_one(self):
        with mock.patch.object(app, '_deepl_web_get_input_box'), \
             mock.patch.object(app, '_deepl_web_get_output_box', return_value=FakeOutput()):
            self.assertIsNone(app._deepl_web_translate_on_page(None, 'cat', lambda: True))

    def test_dispatcher_has_no_translation_cache_for_repeated_words(self):
        class WorkerQueue:
            count = 0
            def put(self, value):
                text, result = value
                self.count += 1
                result.put(f'result {self.count}')
        worker = WorkerQueue()
        with mock.patch.object(app, '_deepl_web_ensure_worker_started'), \
             mock.patch.object(app, '_pw_request_q', worker):
            self.assertEqual(app.translate_deepl_web('cat'), 'result 1')
            self.assertEqual(app.translate_deepl_web('cat'), 'result 2')
        self.assertEqual(worker.count, 2)

    def test_desktop_backend_also_clears_and_resubmits(self):
        output = FakeOutput()
        input_box = FakeInput(output)
        with mock.patch.object(app, '_deepl_resolve_controls', return_value=(None, input_box, output)), \
             mock.patch.object(app, '_deepl_set_text', side_effect=lambda ctrl, text: ctrl.fill(text)), \
             mock.patch.object(app, '_deepl_get_text', side_effect=lambda ctrl: ctrl.text), \
             mock.patch.object(app, 'DEEPL_STABLE_READS', 1), \
             mock.patch.object(app, 'DEEPL_POLL_INTERVAL', 0):
            self.assertEqual(app.translate_deepl_app('cat'), 'FRESH RESULT 1')
            self.assertEqual(app.translate_deepl_app('cat'), 'FRESH RESULT 2')
        self.assertEqual(input_box.calls, ['', 'cat', '', 'cat'])


class AppIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = WordDictionary()

    @classmethod
    def tearDownClass(cls):
        cls.dictionary.close()

    def test_original_oneocr_words_and_confidence_filter_remain_for_latin(self):
        line = {'text': 'hello world bad', 'bounding_rect': rect(0, 0, 200, 20),
                'words': [{'text': 'hello', 'confidence': .99, 'bounding_rect': rect(0, 0, 50, 20)},
                          {'text': 'world', 'confidence': .99, 'bounding_rect': rect(70, 0, 130, 20)},
                          {'text': 'bad', 'confidence': .01, 'bounding_rect': rect(140, 0, 180, 20)}]}
        engine = mock.Mock()
        engine.recognize_pil.return_value = {'lines': [line]}
        with mock.patch.object(app, '_get_ocr', return_value=engine), \
             mock.patch.object(app, '_word_dictionary', self.dictionary):
            tokens = app._run_ocr(np.zeros((40, 200, 3), dtype=np.uint8))
        self.assertEqual(tokens, [app.Token('hello', 0, 0, 50, 20), app.Token('world', 70, 0, 130, 20)])
        engine.recognize_pil.assert_called_once()

    def test_cjk_ocr_offsets_and_dictionary_metadata_survive_scaling(self):
        engine = mock.Mock()
        engine.recognize_pil.return_value = {'lines': [{'text': '我们今天',
            'bounding_rect': rect(0, 0, 160, 40),
            'words': [{'text': '我们今天', 'bounding_rect': rect(0, 0, 160, 40)}]}]}
        with mock.patch.object(app, '_get_ocr', return_value=engine), \
             mock.patch.object(app, '_word_dictionary', self.dictionary):
            tokens = app._ocr_tokens(np.zeros((40, 160, 3), dtype=np.uint8), -100, 500, 2)
        with mock.patch.object(app, '_word_dictionary', self.dictionary):
            hits = [app._hit_token(tokens, point) for point in [(-90,510),(-50,510)]]
        self.assertEqual([(t.word, t.x1, t.y1, t.x2, t.y2) for t in hits],
                         [('我们', -100, 500, -60, 520), ('今天', -60, 500, -20, 520)])
        self.assertTrue(all(t.entry_id and t.language == 'zh' for t in hits))

    def test_old_saved_keys_survive_new_pause_action_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'keys.json'
            path.write_text(json.dumps({'lookup': 'f9'}))
            bindings = app.load_bindings(path)
        self.assertEqual(bindings['lookup'], 0x78)
        self.assertNotEqual(bindings['toggle_pause'], 0x78)

    def test_pause_hotkey_ignores_key_repeat(self):
        app._reset_keyboard_state()
        controller = mock.Mock()
        controller.status.paused = False
        with mock.patch.object(app, '_pause_controller', controller):
            app._editing_keys.clear()
            key = app.KEY_BINDINGS['toggle_pause']
            app._on_key_press(key)
            app._on_key_press(key)
            controller.toggle.assert_called_once()
            app._on_key_release(key)
            app._on_key_press(key)
            self.assertEqual(controller.toggle.call_count, 2)
        app._reset_keyboard_state()

    def test_cjk_local_definition_is_shown_before_fresh_translation(self):
        span = self.dictionary.scan('食べました', 0, 'ja')
        token = app.Token('食べました', 0, 0, 100, 20, span.entry_id, 'ja')
        with mock.patch.object(app, '_word_dictionary', self.dictionary):
            app._request_id = 99
            app._set_lookup_result(token, 99, snapshot=[token])
            def translate(text, request_id):
                self.assertIn('食べる', app._hover.meaning)
                self.assertIn('waiting for a fresh translation', app._hover.meaning)
                return 'đã ăn'
            with mock.patch.object(app, 'translate', side_effect=translate):
                app._translate_hit(token, 99)
        self.assertIn('DeepL: đã ăn', app._hover.meaning)


if __name__ == '__main__':
    unittest.main()
