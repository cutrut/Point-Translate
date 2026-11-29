"""Language preferences and message formatting without a graphical display."""
import json
import string
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import ui_i18n as ui


class LanguageTests(unittest.TestCase):
    def test_reading_help_names_only_the_current_bundled_dictionaries(self):
        for code in ui.UI_LANGUAGES:
            with self.subTest(language=code):
                text=ui.catalog(code)['reading_help']
                self.assertNotIn('KRDICT VI',text)
                self.assertNotIn('STDICT',text)
                for title in ('Jitendex','KRDICT EN','CC-CEDICT'):
                    self.assertIn(title,text)

    def setUp(self):
        self.previous = ui.current_language()
        ui._language = 'en'

    def tearDown(self):
        ui._language = self.previous

    def test_fresh_missing_invalid_and_unknown_preferences_use_english(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ui_settings.json'
            self.assertEqual(ui.load_language(path), 'en')
            for content in ('broken JSON', '[]', 'null', '{"language":"unknown"}', '{"language":null}'):
                path.write_text(content)
                self.assertEqual(ui.load_language(path), 'en')

    def test_language_survives_restart_and_other_settings_are_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ui_settings.json'
            reading = Path(directory) / 'word_settings.json'
            reading.write_text('{"language":"ja"}')
            for code in ui.UI_LANGUAGES:
                ui.set_language(code, path)
                self.assertEqual(ui.current_language(), code)
                self.assertEqual(ui.load_language(path), code)
            self.assertEqual(reading.read_text(), '{"language":"ja"}')
            self.assertEqual(list(Path(directory).glob('.ui-language-*')), [])

    def test_failed_write_keeps_active_and_saved_language(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ui_settings.json'
            ui.set_language('vi', path)
            with mock.patch.object(ui.os, 'replace', side_effect=OSError('write denied')):
                with self.assertRaises(OSError):
                    ui.set_language('ja', path)
            self.assertEqual(ui.current_language(), 'vi')
            self.assertEqual(ui.load_language(path), 'vi')
            self.assertEqual(list(Path(directory).glob('.ui-language-*')), [])
            with self.assertRaises(ValueError):
                ui.set_language('unsupported', path)

    def test_all_catalogs_have_matching_placeholders_and_can_format(self):
        reference = ui.catalog('en')
        def fields(template):
            return sorted((name, spec) for _, name, spec, _ in string.Formatter().parse(template)
                          if name is not None)
        for code in ui.UI_LANGUAGES:
            with self.subTest(language=code):
                catalog = ui.catalog(code)
                self.assertEqual(catalog.keys(), reference.keys())
                for key, template in reference.items():
                    self.assertEqual(fields(catalog[key]), fields(template), (code, key))
                    values = {name: 1234 if spec else 'VALUE' for name, spec in fields(template)}
                    ui._language = code
                    self.assertEqual(ui.tr(key, **values), catalog[key].format(**values))
                    self.assertNotEqual(ui.tr(key, **values), key)

    def test_status_changes_language_without_losing_format_arguments(self):
        interpreter = tk.Tcl()
        variable = ui.MessageVar(interpreter, 'key_duplicate', key='F9', action='test action')
        self.assertIn('already assigned', variable.get())
        ui._language = 'vi'
        variable.refresh()
        self.assertIn('đã gán', variable.get())
        self.assertIn('F9', variable.get())
        variable.set('Raw system error')
        ui._language = 'ja'
        variable.refresh()
        self.assertEqual(variable.get(), 'Raw system error')
        variable.message('progress_importing', title='User dictionary', count=1234)
        self.assertIn('1,234', variable.get())

    def test_missing_translation_falls_back_to_english(self):
        ui._language = 'vi'
        original = ui.catalog
        with mock.patch.object(ui, 'catalog', side_effect=lambda code: {} if code == 'vi' else original(code)):
            self.assertEqual(ui.tr('save'), 'Save')
