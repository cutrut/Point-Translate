"""OneOCR geometry adapter for the ORIGINAL Yomitan JavaScript Translator.

All dictionary transformations, candidate ordering and match lengths come from
vendor/dictionary_engine/js/. The hover adapter reuses non-overlapping word spans so every
glyph inside a word selects the same surface form. No Python deinflection.
"""
from __future__ import annotations
import html
import json
import queue
import re
import sqlite3
import threading
import unicodedata
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from japanese_reading import pronunciation
from dictionary_bridge import DictionaryBridge
from ui_i18n import tr
from app_paths import DATA_DIR
from dictionary_importer import CustomDictionaryStore, CUSTOM_ID_BASE
from bundled_data import ensure_dictionary

DATA = DATA_DIR
MAX_SCAN = 32
LANGUAGES = {'Auto': 'auto', 'Japanese': 'ja', 'Korean': 'ko', 'Chinese': 'zh'}

def is_kana(c):
    return '\u3040' <= c <= '\u30ff' or '\uff66' <= c <= '\uff9f'


def is_hangul(c):
    return ('\uac00' <= c <= '\ud7af' or '\u1100' <= c <= '\u11ff'
            or '\u3130' <= c <= '\u318f')


def is_han(c):
    return ('\u3400' <= c <= '\u9fff' or '\uf900' <= c <= '\ufaff'
            or '\U00020000' <= c <= '\U000323af')


def has_cjk(text):
    return any(is_han(c) or is_kana(c) or is_hangul(c) for c in text)


def detect_language(text, preference='auto', context=''):
    # Script evidence wins for a mixed-language line. A manual choice resolves
    # ambiguous Han-only text (the same glyphs are used by all three languages).
    if any(is_hangul(c) for c in text):
        return 'ko'
    if any(is_kana(c) for c in text):
        return 'ja'
    if preference in ('ja', 'ko', 'zh'):
        return preference
    if any(is_han(c) for c in text):
        if any(is_kana(c) for c in context):
            return 'ja'
        if any(is_hangul(c) for c in context):
            return 'ko'
        return 'zh'
    return ''


@dataclass(frozen=True)
class WordSpan:
    start: int
    end: int
    entry_id: int = 0
    language: str = ''


@dataclass(frozen=True)
class OcrTextSource:
    text: str
    boxes: tuple
    language: str

    def scaled(self, left, top, scale):
        return OcrTextSource(self.text, tuple((left+x1//scale, top+y1//scale,
            left+x2//scale, top+y2//scale) for x1,y1,x2,y2 in self.boxes), self.language)

    def bbox(self, start, end):
        boxes = self.boxes[start:end]
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))


class WordDictionary:
    def __init__(self, data=DATA):
        self.data = Path(data)
        if self.data.resolve() == DATA_DIR.resolve():
            ensure_dictionary(destination=self.data)
        self.local = threading.local()
        self.custom = CustomDictionaryStore(self.data)
        self.bridge = DictionaryBridge(self.data)
        self._lock = threading.Lock()
        self._import_lock = threading.Lock()
        self._generation = 0
        self._dictionary_ready = threading.Event()
        self._dictionary_ready.set()
        self._results = OrderedDict()
        self._word_results = OrderedDict()
        self._pending = set()
        self._queue = queue.Queue(maxsize=1)
        self._closed = False
        self._last_error = ''
        # Warm the real engine before the UI starts.
        for text, language in (('食べました', 'ja'), ('먹었어요', 'ko'), ('中文', 'zh')):
            self.lookup(text, language)
        threading.Thread(target=self._work, daemon=True).start()

    def _db(self, entry_id=0):
        custom = entry_id >= CUSTOM_ID_BASE
        attribute = 'custom_db' if custom else 'db'
        if not hasattr(self.local, attribute):
            path = self.custom.path if custom else self.data/'cjk.sqlite3'
            setattr(self.local, attribute, sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=15))
        return getattr(self.local, attribute)

    def lookup(self, text, language):
        text = text[:MAX_SCAN]
        key = (language, text)
        while True:
            self._dictionary_ready.wait()
            with self._lock:
                if self._closed:
                    raise RuntimeError('Dictionary is closed')
                generation = self._generation
                if not self._dictionary_ready.is_set():
                    continue
                if key in self._results:
                    self._results.move_to_end(key)
                    return self._results[key]
            result = self.bridge.request('lookup', text=text, language=language)
            with self._lock:
                if generation != self._generation or not self._dictionary_ready.is_set():
                    continue
                self._results[key] = result
                self._results.move_to_end(key)
                while len(self._results) > 4096:
                    self._results.popitem(last=False)
                return result

    def resolve(self, text, language, wait=False):
        """UI polls completed matches; only worker threads wait for JavaScript."""
        text = text[:MAX_SCAN]
        key = (language, text)
        if wait:
            return self.lookup(text, language)
        with self._lock:
            if not self._dictionary_ready.is_set():
                return None
            if key in self._results:
                self._results.move_to_end(key)
                return self._results[key]
            if key in self._pending or self._closed:
                return None
            self._enqueue(key)
        return None

    def _enqueue(self, key):
        # Called with _lock held. Keep only the newest waiting hover.
        if key in self._pending or self._closed:
            return
        try:
            previous = self._queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self._pending.discard(previous)
            self._queue.task_done()
        try:
            self._queue.put_nowait(key)
        except queue.Full:
            return
        self._pending.add(key)

    def word_at(self, text, offset, language, wait=False):
        """Resolve the word containing a glyph, keeping its left boundary fixed.

        Raw lookup/scan still use original cursor-start Yomitan behavior. Hover
        walks those matches in source order instead of looking up a new suffix
        at every glyph. Only the worker waits for the dictionary.
        """
        if not 0 <= offset < len(text):
            return None
        if wait:
            self._dictionary_ready.wait()
        key = (language, text)
        with self._lock:
            if not self._dictionary_ready.is_set():
                return None
            generation = self._generation
            spans = self._word_results.get(key, ())
            if spans:
                self._word_results.move_to_end(key)
            for span, result in spans:
                if span.start <= offset < span.end:
                    return span, result
            if not wait:
                self._enqueue((language, text, offset))
                return None

        # Reuse the completed prefix when moving further along the same line.
        spans = list(spans)
        start = spans[-1][0].end if spans else 0
        while start <= offset:
            char = text[start]
            if char.isspace() or (unicodedata.category(char)[0] in 'PS' and char not in 'ー々〆ヵヶ'):
                start += 1
                continue
            if not has_cjk(char):
                start += 1
                while start < len(text) and text[start].isalnum() and not has_cjk(text[start]):
                    start += 1
                continue
            result = self.lookup(text[start:], language)
            entries = result['entries']
            length = result['originalTextLength'] if entries else 0
            end = min(len(text), start + max(1, length))
            # A short dictionary phrase must not swallow the start of a longer
            # word: と言い + 残した should remain と + 言い残した. Resolve this
            # before publishing a span, so moving the pointer cannot change it.
            while end-start > 1:
                split = None
                for inside in range(start+1, end):
                    if not has_cjk(text[inside]):
                        continue
                    other = self.lookup(text[inside:], language)
                    if other['entries'] and other['originalTextLength'] > end-start:
                        split = inside
                        break
                if split is None:
                    break
                result = self.lookup(text[start:split], language)
                entries = result['entries']
                length = result['originalTextLength'] if entries else 0
                end = min(split, start + max(1, length))
            span = WordSpan(start, end, entries[0]['id'] if entries else 0, language)
            spans.append((span, result))
            with self._lock:
                changed = generation != self._generation
                current = self._word_results.get(key, ())
                # OCR and hover workers may resolve the same line concurrently.
                # Never replace a longer completed prefix with a shorter one.
                if not changed and (not current or current[-1][0].end <= end):
                    self._word_results[key] = tuple(spans)
                    self._word_results.move_to_end(key)
                    while len(self._word_results) > 256:
                        self._word_results.popitem(last=False)
            if changed:
                return self.word_at(text, offset, language, wait=wait)
            if offset < end:
                return span, result
            start = end
        return None

    def _work(self):
        while True:
            key = self._queue.get()
            if key is None:
                return
            try:
                if len(key) == 3:
                    self.word_at(key[1], key[2], key[0], wait=True)
                else:
                    self.lookup(key[1], key[0])
            except Exception as error:
                message = str(error)
                if message != self._last_error:
                    print('Dictionary lookup failed: '+message)
                    self._last_error = message
            finally:
                with self._lock:
                    self._pending.discard(key)
                self._queue.task_done()

    def scan(self, text, start, language, wait=True):
        result = self.resolve(text[start:], language, wait=wait)
        if result is None:
            return None
        length = result['originalTextLength']
        entries = result['entries']
        if not length or not entries:
            return WordSpan(start, start+1, 0, language)
        # originalTextLength counts Unicode code points, like Python string offsets.
        return WordSpan(start, start+length, entries[0]['id'], language)

    @lru_cache(maxsize=2048)
    def pronounce(self, surface, entry_id=0):
        row = self._db(entry_id).execute('SELECT expression,reading FROM terms WHERE id=?', (entry_id,)).fetchone() if entry_id else None
        if row is None:
            row = (surface, surface)
        return pronunciation(surface, *row) if row else pronunciation(surface)

    @staticmethod
    def metadata_summary(entry, full=False):
        lines = []
        for item in entry.get('frequencies', ()):
            value = item.get('displayValue') or str(item.get('frequency', ''))
            label = item.get('dictionaryAlias') or item.get('dictionary', '')
            text = f'{label}: {value}'
            if text not in lines:
                lines.append(text)
        for item in entry.get('pronunciations', ()):
            for pitch in item.get('pronunciations', ()):
                if pitch.get('type') == 'phonetic-transcription':
                    text = tr('pronunciation', value=pitch.get('ipa', ''))
                else:
                    positions = pitch.get('positions', '')
                    text = tr('pitch', value=positions)
                if text not in lines:
                    lines.append(text)
        return ' · '.join(lines if full else lines[:5])

    @staticmethod
    def _definition_text(value):
        return value if isinstance(value, str) else zlib.decompress(value).decode('utf8')

    def _definition_rows(self, ids):
        for entry_id in dict.fromkeys(ids):
            row = self._db(entry_id).execute('SELECT expression,reading,definition,source FROM terms '
                'JOIN definitions ON definitions.id=terms.definition_id WHERE terms.id=?', (entry_id,)).fetchone()
            if row:
                yield (*row[:2], self._definition_text(row[2]), row[3])

    def describe(self, entry_id, surface=None, language='', candidate_ids=(), definition_ids=(), dictionary_info=''):
        spoken = self.pronounce(surface, entry_id) if surface and language == 'ja' else None
        reading_text = (spoken.display()+'\n\n') if spoken else ''
        if not entry_id:
            return reading_text.rstrip() or (tr('reading_unavailable') if language == 'ja' else '')
        rows = list(self._definition_rows((entry_id, *definition_ids)))
        if not rows:
            return reading_text.rstrip()
        expression, reading, definition, source = rows[0]
        heading = expression + (f' [{reading}]' if reading != expression else '')
        # Preserve every sense in the worker result. The click-through overlay
        # shows a bounded preview; Controls > Dictionaries shows the complete text.
        senses = []
        for _, _, text, dictionary in rows:
            text = '\n'.join(line.strip() for line in text.splitlines() if line.strip())
            if text and (dictionary, text) not in senses:
                senses.append((dictionary, text))
        previews = []
        budget = 650
        for dictionary, text in senses:
            length = min(budget, 650 if len(senses) == 1 else 110)
            if length < 35 or len(previews) >= 5:
                break
            preview = text[:length] + ('…' if len(text) > length else '')
            previews.append((f'{dictionary}: ' if dictionary != source else '')+preview)
            budget -= len(preview)
        snippet = '\n'.join(previews)
        if len(senses) > len(previews):
            snippet += '\n' + tr('more_senses', count=len(senses)-len(previews))
        alternatives = []
        for candidate_expression, candidate_reading, _, _ in self._definition_rows(candidate_ids):
            alternative = candidate_expression + (f' [{candidate_reading}]' if candidate_reading != candidate_expression else '')
            if alternative != heading and alternative not in alternatives:
                alternatives.append(alternative)
        if alternatives:
            snippet += '\n' + tr('other_candidates', items=' / '.join(alternatives[:4]))
        if dictionary_info:
            snippet += '\n'+dictionary_info[:160]
        return reading_text+f'{heading} · {source}\n{snippet}'

    def details(self, text, language):
        """Full offline results for the separate, scrollable dictionary window."""
        # A separate pipe keeps an explicit, potentially large full lookup from
        # queueing ahead of real-time hover work in the game's dictionary worker.
        bridge = DictionaryBridge(self.data)
        try:
            return self._details(text, language, bridge)
        finally:
            bridge.close()

    def _details(self, text, language, bridge):
        result = bridge.request('lookup', text=text[:MAX_SCAN], language=language, full=True)
        sections = []
        for entry in result['dictionaryEntries']:
            names = []
            for headword in entry['headwords']:
                term, reading = headword['term'], headword['reading']
                names.append(term+(f' [{reading}]' if reading != term else ''))
            heading = ' / '.join(dict.fromkeys(names))
            if language == 'ja' and entry['definitions']:
                spoken = self.pronounce(text[:result['originalTextLength']], entry['definitions'][0]['id'])
                heading += '\n' + (spoken.display() if spoken else tr('reading_unavailable'))
            metadata = self.metadata_summary(entry, full=True)
            if metadata:
                heading += '\n'+metadata
            parts = [heading]
            seen = set()
            for _, _, definition, source in self._definition_rows(d['id'] for d in entry['definitions']):
                if (source, definition) not in seen:
                    seen.add((source, definition))
                    parts.append(f'[{source}]\n{definition}')
            sections.append('\n\n'.join(parts))
        characters = ''.join(dict.fromkeys(c for c in text[:MAX_SCAN] if is_han(c)))
        if characters:
            for entry in bridge.request('kanji', text=characters, language=language):
                readings = ' / '.join(entry.get('onyomi', [])+entry.get('kunyomi', []))
                definitions = '\n'.join(flatten_definition(d) for d in entry.get('definitions', []))
                sections.append(f"{entry['character']} · {entry['dictionary']}\n{readings}\n{definitions}")
        return ('\n\n'+'─'*36+'\n\n').join(sections) or tr('no_entries')

    def inventory(self):
        path = self.data / 'dictionary-manifest.json'
        bundled = []
        if path.exists():
            bundled = json.loads(path.read_text(encoding='utf8'))['sources']
        return bundled + self.custom.inventory()

    def import_dictionary(self, path, language, *, priority=False, progress=None, cancel=None):
        """Import on a background thread, then apply it without restarting Tk."""
        progress = progress or (lambda percent, message: None)
        with self._import_lock:
            result = self.custom.import_zip(path, language, priority=priority, progress=progress, cancel=cancel)
            progress(98, tr('progress_applying'))
            with self._lock:
                self._dictionary_ready.clear()
                self._generation += 1
                self._results.clear()
                self._word_results.clear()
            try:
                self.bridge.restart()
            except Exception as error:
                # The import has already committed. Keep it installed and tell
                # the UI to request an app restart instead of importing again.
                result['restart_required'] = str(error)
            finally:
                with self._lock:
                    self._generation += 1
                    self._results.clear()
                    self._word_results.clear()
                    self._dictionary_ready.set()
                self.pronounce.cache_clear()
            progress(100, tr('progress_added', title=result['title']))
            return result

    def close(self):
        with self._lock:
            self._closed = True
            self._dictionary_ready.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        self.bridge.close()
        self.pronounce.cache_clear()
        for attribute in ('db', 'custom_db'):
            connection = getattr(self.local, attribute, None)
            if connection is not None:
                connection.close()
                delattr(self.local, attribute)


def quad_bbox(rect):
    if not rect:
        return None
    try:
        xs = [rect[f'x{i}'] for i in range(1, 5)]
        ys = [rect[f'y{i}'] for i in range(1, 5)]
        box = int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))
        return box if box[2] > box[0] and box[3] > box[1] else None
    except (KeyError, TypeError, ValueError):
        return None


def _character_boxes(text, box, vertical=False):
    # OneOCR exposes word boxes, not character boxes. Reuse every native word
    # anchor; interpolate *only inside* a word when a new boundary falls within it.
    weights = [0 if unicodedata.combining(c) else
               (1 if vertical or unicodedata.east_asian_width(c) in 'WF' else 0.55) for c in text]
    total = sum(weights) or 1
    x1, y1, x2, y2 = box
    result, offset = [], 0.0
    for weight in weights:
        start, end = offset/total, (offset+weight)/total
        if vertical:
            result.append((x1, round(y1+(y2-y1)*start), x2, round(y1+(y2-y1)*end)))
        else:
            result.append((round(x1+(x2-x1)*start), y1, round(x1+(x2-x1)*end), y2))
        offset += weight
    return result


def ocr_text_source(line, preference='auto', context=''):
    """Map native OneOCR boxes to a cursor text source, without segmenting it."""
    text = (line.get('text') or '').strip()
    native = line.get('words') or []
    if not text:
        text = ''.join((w.get('text') or '') for w in native)
    if not has_cjk(text):
        return None
    language = detect_language(text, preference, context)
    box = quad_bbox(line.get('bounding_rect'))
    valid = [w for w in native if w.get('text') and quad_bbox(w.get('bounding_rect'))
             and (w.get('confidence') is None or w['confidence'] >= 0.15)]
    if not box and valid:
        b = [quad_bbox(w['bounding_rect']) for w in valid]
        box = min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b)
    if not box:
        return None
    vertical = box[3]-box[1] > (box[2]-box[0])*1.6 and len(text) > 1
    char_boxes = _character_boxes(text, box, vertical)
    blocked = set()
    cursor = 0
    for word in native:
        surface = (word.get('text') or '').strip()
        start = text.find(surface, cursor) if surface else -1
        if start >= 0:
            cursor = start+len(surface)
            if word.get('confidence') is not None and word['confidence'] < 0.15:
                blocked.update(range(start, cursor))
    cursor = 0
    for word in valid:
        surface = word['text'].strip()
        start = text.find(surface, cursor)
        if start < 0:
            continue
        cursor = start+len(surface)
        char_boxes[start:cursor] = _character_boxes(surface, quad_bbox(word['bounding_rect']), vertical)

    # OCR can insert spaces between adjacent Japanese/Chinese glyph boxes. Join
    # only those with a small physical gap; preserve real menu-column spacing.
    kept = []
    for i, c in enumerate(text):
        if c.isspace() and language in ('ja', 'zh'):
            left, right = i-1, i+1
            while right < len(text) and text[right].isspace():
                right += 1
            while left >= 0 and text[left].isspace():
                left -= 1
            if left >= 0 and right < len(text) and has_cjk(text[left]) and has_cjk(text[right]):
                a, b = char_boxes[left], char_boxes[right]
                gap = b[1]-a[3] if vertical else b[0]-a[2]
                glyph = max(a[2]-a[0], b[2]-b[0]) if vertical else max(a[3]-a[1], b[3]-b[1])
                if -glyph*0.3 <= gap <= glyph*0.65:
                    continue
        kept.append(i)
    logical = ''.join(' ' if i in blocked else text[i] for i in kept)
    return OcrTextSource(logical, tuple(char_boxes[i] for i in kept), language)



def flatten_definition(value):
    """Turn Yomitan structured content into readable text, never execute HTML."""
    if isinstance(value, str):
        return html.unescape(re.sub('<[^>]+>', '', value))
    if isinstance(value, list):
        return ''.join(flatten_definition(v) for v in value)
    if isinstance(value, dict):
        if value.get('type') == 'image' or value.get('tag') in ('img', 'rt', 'rp'):
            return ''
        text = flatten_definition(value.get('content', value.get('text', '')))
        return text+'\n' if value.get('tag') in ('div', 'li', 'p', 'br') else text
    return ''
