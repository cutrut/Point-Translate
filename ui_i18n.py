"""Local UI translations, independent of OCR and DeepL language settings."""
from __future__ import annotations

import json
import os
import tempfile
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from app_paths import BUNDLE_ROOT, STATE_ROOT

ROOT = BUNDLE_ROOT
LOCALES = ROOT / 'locales'
OPTIONS_PATH = STATE_ROOT / 'ui_settings.json'
UI_LANGUAGES = {
    'en': 'English', 'vi': 'Tiếng Việt', 'ja': '日本語', 'zh-CN': '简体中文',
    'ko': '한국어', 'es': 'Español', 'fr': 'Français', 'de': 'Deutsch',
}


def load_language(path=OPTIONS_PATH):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8-sig')).get('language')
        return value if value in UI_LANGUAGES else 'en'
    except (OSError, ValueError, TypeError, AttributeError):
        return 'en'


_language = load_language()


def current_language():
    return _language


@lru_cache(maxsize=8)
def catalog(language):
    try:
        value = json.loads((LOCALES / (language + '.json')).read_text(encoding='utf8'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def tr(message_id, **values):
    template = catalog(current_language()).get(message_id) or catalog('en').get(message_id) or message_id
    return template.format(**values)


def set_language(language, path=OPTIONS_PATH):
    """Persist atomically before changing the active language; never infer the OS locale."""
    global _language
    if language not in UI_LANGUAGES:
        raise ValueError('Unsupported interface language')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent,
                                         prefix='.ui-language-', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({'language': language}, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    _language = language


class MessageVar(tk.StringVar):
    """A formatted status message that can be redrawn without losing its arguments."""
    def __init__(self, master, message_id, **values):
        self.message_key = message_id
        self.message_values = values
        super().__init__(master=master, value=tr(message_id, **values))

    def message(self, message_id, **values):
        self.message_key, self.message_values = message_id, values
        self.refresh()

    def set(self, value):
        self.message_key = None
        super().set(value)

    def refresh(self):
        if self.message_key is not None:
            values = {name: value() if callable(value) else value for name, value in self.message_values.items()}
            super().set(tr(self.message_key, **values))


class UiBindings:
    """Refresh existing Tk widgets on their own UI thread; keep drafts and jobs alive."""
    def __init__(self, owner):
        self.owner = owner
        self.language = current_language()
        self.callbacks = []
        self.timer = owner.after(150, self._poll)
        owner.bind('<Destroy>', self._destroyed, add='+')

    def add(self, callback):
        self.callbacks.append(callback)
        callback()

    def text(self, widget, message_id, **values):
        self.add(lambda: widget.configure(text=tr(message_id, **values)))
        return widget

    def variable(self, message_id, **values):
        variable = MessageVar(self.owner, message_id, **values)
        self.add(variable.refresh)
        return variable

    def refresh(self):
        self.language = current_language()
        for callback in self.callbacks:
            callback()

    def _poll(self):
        if self.language != current_language():
            self.refresh()
        self.timer = self.owner.after(150, self._poll)

    def _destroyed(self, event):
        if event.widget is self.owner:
            if self.timer is not None:
                self.owner.after_cancel(self.timer)
                self.timer = None
            self.callbacks.clear()
